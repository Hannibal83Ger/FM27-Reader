"""Synthetic tests; no running FM, network or real player data required."""
import unittest
from unittest.mock import patch,MagicMock
import analysis_live as live

def inputs():
    match="synthetic-current"
    status={"status":"live","matchId":match}
    meta={"matchId":match,"matchDate":"2032-01-02","home":{"clubUid":201,"name":"Synthetic Home","manager":{"isHumanControlled":True}},"away":{"clubUid":202,"name":"Synthetic Away","manager":{"isHumanControlled":False}},"halfPitchWidth":34,"halfPitchLength":52,"players":[{"team":"home","playerId":11,"displayName":"Synthetic Player"}]}
    frame={"matchId":match,"tick":10,"home":{"goals":1,"shots":2,"shotsOnTarget":1},"away":{"goals":0},"players":[{"team":"home","playerId":11,"isOnPitch":True,"x":1,"y":2}],"possessionTeam":"home"}
    events={"matchId":match,"events":[{"sequenceIndex":3,"event":{"tick":8,"team":"home","eventType":999,"playerId":11,"unknownRawField":123}}]}
    return status,meta,frame,events

class TestLive(unittest.TestCase):
    def fetch(self,*args,**kwargs):
        status,meta,frame,events=inputs()
        return {"/api/match/status":status,"/api/match/meta":meta,"/api/match/current":frame,"/api/match/momentum/events":events}[args[0]]
    def test_raw_and_projection(self):
        data=live.capture_raw(201,self.fetch)
        p=data["projection"];self.assertEqual(p["own"],"home");self.assertEqual(p["team"]["home"]["goals"],1)
        self.assertEqual(p["events"][0]["type"],999);self.assertEqual(p["events"][0]["event"],"FM-Code 999")
        self.assertEqual(data["raw"]["events"]["events"][0]["event"]["unknownRawField"],123)
        self.assertIn("not full match archive",data["coverage"]);self.assertEqual(live.capture(201,self.fetch)["tick"],10)
    def test_bad_match_and_wrong_club(self):
        status,meta,frame,events=inputs()
        frame["matchId"]="different";self.assertRaises(ValueError,live.verified,meta,frame,201,status,events)
        self.assertRaises(ValueError,live.capture,202,self.fetch)
    def test_rollover(self):
        status,meta,frame,events=inputs();counter=0
        def reader(route):
            nonlocal counter
            if route=="/api/match/status":
                counter+=1
                return status if counter==1 else {"status":"live","matchId":"new"}
            return self.fetch(route)
        with self.assertRaisesRegex(ValueError,"Match changed"):live.capture_raw(201,reader)
    def test_missing_event_source(self):
        def reader(route):
            if route.endswith("/events"):raise ValueError("not supported")
            return self.fetch(route)
        p=live.capture_raw(201,reader)
        self.assertFalse(p["projection"]["events_available"]);self.assertIsNone(p["raw"]["events"])
    def test_loopback_allowlist_and_http_status(self):
        with patch.object(live.http.client,"HTTPConnection") as connector:
            with self.assertRaises(ValueError):live.read("https://example.invalid/")
            connector.assert_not_called()
            conn=connector.return_value;ans=conn.getresponse.return_value
            ans.status=200;ans.read.return_value=b'{"ok":true}'
            self.assertEqual(live.read("/api/match/status"),{"ok":True})
            connector.assert_called_once_with("127.0.0.1",16726,timeout=1.35)
            conn.request.assert_called_once_with("GET","/api/match/status",headers={"Accept":"application/json","Connection":"close"})
            ans.status=302
            with self.assertRaises(ValueError):live.read("/api/match/status")
    def test_samples_are_not_full_archive(self):
        s=live.Samples();p=live.capture(201,self.fetch);s.feed(p);s.feed(p);self.assertEqual(sum(s.grids.values()),1)
        p["match"]="another-synthetic-match";s.feed(p);self.assertEqual(sum(s.grids.values()),1)
if __name__=="__main__":unittest.main(verbosity=2)
