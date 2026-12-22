"""Live-first match adapter. Loopback GET only; does not launch or write to FM."""
import argparse
import pathlib
import http.client
import json
from collections import Counter
from math import isfinite
import time

TEAM_FIELDS={"goals":"Tore","xg":"xG","shots":"Schüsse","shotsOnTarget":"Aufs Tor","blockedShots":"Geblockt",
             "passes":"Pässe","passesCompleted":"Pässe angekommen","crosses":"Flanken","crossesCompleted":"Flanken angekommen",
             "progressivePasses":"Progressive Pässe","finalThirdPasses":"Pässe letztes Drittel","openPlayXa":"xA aus dem Spiel",
             "tacklesAttempted":"Tacklings","tacklesWon":"Tacklings gewonnen","aerials":"Luftduelle","aerialsWon":"Luftduelle gewonnen",
             "interceptions":"Pässe abgefangen","pressesAttempted":"Druckaktionen","pressesWon":"Druckaktionen gewonnen",
             "clearances":"Klärungen","fouls":"Fouls","corners":"Ecken","yellowCards":"Gelb","redCards":"Rot",
             "shortPassesAttempted":"Kurze Pässe","shortPassesCompleted":"Kurze Pässe angekommen",
             "mediumPassesAttempted":"Mittlere Pässe","mediumPassesCompleted":"Mittlere Pässe angekommen",
             "longPassesAttempted":"Lange Pässe","longPassesCompleted":"Lange Pässe angekommen",
             "switchesAttempted":"Verlagerungen","switchesCompleted":"Verlagerungen angekommen"}
PLAYER_FIELDS={**{k:v for k,v in TEAM_FIELDS.items() if k not in ("openPlayXa","finalThirdPasses","pressesAttempted","pressesWon")},
               "assists":"Vorlagen","xa":"xA","rating":"Note","distanceM":"Laufdistanz (m)","keyPasses":"Schlüsselpässe",
               "dribbles":"Dribblings","savesHeld":"Paraden festgehalten","savesParried":"Paraden abgewehrt",
               "savesTipped":"Paraden zur Seite","overallPhysicalCondition":"Kondition (Rohwert)",
               "matchSharpness":"Spielpraxis (Rohwert)","npxg":"xG ohne Elfmeter"}
EVENT_NAMES={1:"Tor",2:"Fehlschuss",3:"Aluminium",4:"Gehalten",5:"Geblockter Schuss",
             7:"Pass angekommen",8:"Pass abgefangen",9:"Pass geblockt",10:"Pass nicht angekommen",11:"Pass im Aus",
             12:"Flanke angekommen",13:"Flanke abgefangen",14:"Flanke geblockt",15:"Flanke nicht angekommen",
             16:"Flanke im Aus",26:"Tackling gewonnen",27:"Tackling verloren",28:"Luftduell gewonnen",
             29:"Luftduell verloren",34:"Dribbling",52:"Ballgewinn",53:"Ballverlust"}
ROUTES={"/api/match/current","/api/match/meta","/api/match/status","/api/match/momentum/events"}


def read(route):
    if route not in ROUTES:raise ValueError("Unzulässige Live-Abfrage.")
    conn=http.client.HTTPConnection("127.0.0.1",16726,timeout=1.35)
    try:
        conn.request("GET",route,headers={"Accept":"application/json","Connection":"close"})
        ans=conn.getresponse()
        if ans.status!=200:raise ValueError("Die lokale Matchquelle beantwortet die Abfrage nicht.")
        data=ans.read(6_000_001)
        if len(data)>6_000_000:raise ValueError("Live-Antwort zu groß.")
        return json.loads(data)
    except (OSError,http.client.HTTPException):
        raise ValueError("Live-Leser nicht erreichbar. Starte FM mit installiertem Plugin.") from None
    finally:
        conn.close()


def value(v):
    return type(v) in (int,float) and isfinite(v) and 0<=v<=10**7


def fields(row,catalog):
    return {k:row[k] for k in catalog if value(row.get(k))}


def verified(meta,frame,club,status,events=None):
    if not all(isinstance(s,dict) for s in (meta,frame,status)):
        raise ValueError("Kein laufender Spieltag verfügbar.")
    key=meta.get("matchId")
    if not isinstance(key,str) or not key or key!=frame.get("matchId") or status.get("matchId")!=key or status.get("status")!="live":
        raise ValueError("Kein aktiver, eindeutig zugeordneter Spieltag.")
    if club is not None and (type(club) is not int or club<=0):raise ValueError("Live-Quelle ohne geprüfte Vereinsidentität.")
    own=[]
    for i in ("home","away"):
        meta_team=meta.get(i) or {};uid=meta_team.get("clubUid")
        if type(uid) is int and uid>0 and (club is None or uid==club) and (
            meta_team.get("manager") or {}).get("isHumanControlled") is True:own.append(i)
    if len(own)!=1:raise ValueError("Live-Partie gehört nicht eindeutig zu deinem Verein.")
    if type(frame.get("tick")) is not int or frame["tick"]<0:raise ValueError("Keine prüfbare Match-Uhr.")
    tick=frame["tick"]
    team={k:fields(frame.get(k) or {},TEAM_FIELDS) for k in ("home","away")}
    for row in team.values():
        for actual,total in (("shotsOnTarget","shots"),("passesCompleted","passes"),("crossesCompleted","crosses")):
            if row.get(actual,0)>row.get(total,float("inf")):
                raise ValueError("Live-Zähler dieses Builds sind widersprüchlich.")
    w,h=meta.get("halfPitchWidth"),meta.get("halfPitchLength")
    geometry=value(w) and value(h) and 10<w<100 and 20<h<120
    names={(p.get("team"),p.get("playerId")):p.get("displayName") for p in (meta.get("players") or [])[:160]
           if isinstance(p,dict) and type(p.get("playerId")) is int and isinstance(p.get("displayName"),str)}
    people={}
    for p in (frame.get("players") or [])[:160]:
        if not isinstance(p,dict) or not isinstance(p.get("team"),str) or p["team"] not in ("home","away"):continue
        pl=p.get("playerId")
        if type(pl) is not int or pl<=0:continue
        pair=p["team"],pl
        if pair in people:raise ValueError("Live-Spieler doppelt oder nicht eindeutig.")
        x,y=p.get("x"),p.get("y")
        xy=None
        if geometry and p.get("isOnPitch") is True and type(x) in (int,float) and type(y) in (int,float) and abs(x)<=w and abs(y)<=h:
            xy=(x/w,y/h)
        people[pair]={"id":pl,"side":p["team"],"name":names.get(pair) or f"Spieler-ID {pl}","xy":xy,
                      "stats":fields(p,PLAYER_FIELDS)}
    ledger=[]
    seen=set()
    event_source=isinstance(events,dict) and events.get("matchId")==key and isinstance(events.get("events"),list)
    if event_source:
        for record in events["events"][-10000:]:
            if not isinstance(record,dict):continue
            r=record.get("event") or {};at=r.get("tick");i=record.get("sequenceIndex")
            if type(at) is not int or not 0<=at<=tick or type(i) is not int or i in seen:continue
            y=r.get("team");typ=r.get("eventType")
            if y not in ("home","away") or type(typ) is not int:continue
            seen.add(i)
            def position(x,y):
                return (x/w,y/h) if geometry and type(x) in (int,float) and type(y) in (int,float) and abs(x)<=w and abs(y)<=h else None
            ledger.append({"tick":at,"type":typ,"event":EVENT_NAMES.get(typ,f"FM-Code {typ}"),"event_label_status":"TEST / COMMUNITY" if typ in EVENT_NAMES else "NICHT VERFÜGBAR","sequence_index":i,"side":y,
                           "actor":r.get("playerId"),"recipient":r.get("receiverPlayerId") if typ in (7,12) else None,
                           "xy":position(r.get("lateralPosition"),r.get("longitudinalPosition")),
                           "end":position(r.get("trajectoryEndLateralPosition"),r.get("trajectoryEndLongitudinalPosition"))})
    return {"source":"FMMatchLens · laufendes Spiel","match":key,"date":meta.get("matchDate"),"own":own[0],
            "names":{k:str((meta.get(k) or {}).get("name") or k)[:120] for k in ("home","away")},
            "tick":tick,"display_tick":frame.get("displayTick"),"period":frame.get("period"),
            "possession":frame.get("possessionTeam") if frame.get("possessionTeam") in ("home","away") else None,
            "team":team,"players":list(people.values()),"events":ledger,"events_available":event_source,"at":time.monotonic()}


def _capture_packet(club,reader=read):
    status=reader("/api/match/status")
    if not isinstance(status,dict):
        raise ValueError("Live-Leser meldet kein gültiges Statusformat.")
    if status.get("status")!="live":
        raise ValueError("Live-Leser verbunden. Öffne in FM eine laufende Partie.")
    meta=reader("/api/match/meta");frame=reader("/api/match/current")
    try:events=reader("/api/match/momentum/events")
    except (ValueError,TypeError):events=None
    final=reader("/api/match/status")
    # Compare before/after status keys: endpoint reads are not atomic.
    if not isinstance(final,dict) or final.get("status")!="live" or final.get("matchId")!=status.get("matchId"):
        raise ValueError("Match changed during capture; retry.")
    projection=verified(meta,frame,club,status,events)
    return {"projection":projection,"raw":{"status_before":status,"meta":meta,"frame":frame,"events":events if projection["events_available"] else None,"status_after":final},
            "source":"FMMatchLens loopback HTTP snapshot","scope":"match-local team and player IDs; no career binding or save-ID join",
            "coverage":"Sampled API response, not full match archive; endpoints read separately."}

def capture(club,reader=read):
    """Existing projection API; only current-match verified sample is returned."""
    return _capture_packet(club,reader)["projection"]

def capture_raw(club,reader=read):
    """Same checked snapshot including raw fields for local diagnostics only."""
    return _capture_packet(club,reader)


class Samples:
    def __init__(self):
        self.cursor=None;self.match=None;self.grids=Counter()
    def feed(self,snapshot):
        if snapshot["match"]!=self.match or (self.cursor is not None and snapshot["tick"]<self.cursor):
            self.match=snapshot["match"];self.cursor=None;self.grids.clear()
        if self.cursor==snapshot["tick"]:return
        self.cursor=snapshot["tick"]
        for p in snapshot["players"]:
            if p["xy"] is None:continue
            x,y=p["xy"];phase=snapshot["possession"]
            if phase:phase="MB" if phase==p["side"] else "OB"
            cell=min(12,int((1+x)*6.5)),min(19,int((1+y)*10))
            self.grids[p["side"],p["id"],phase,cell]+=1

def main():
    parser=argparse.ArgumentParser(description="FMMatchLens current match, localhost GET only")
    parser.add_argument("--club-uid",type=int,required=True,help="Explicit native club UID")
    parser.add_argument("--out",type=pathlib.Path,help="New private local JSON file (never overwritten)")
    parser.add_argument("--raw",action="store_true",help="Include raw local endpoints in private output")
    args=parser.parse_args()
    if args.raw and not args.out:parser.error("--raw requires --out")
    if args.club_uid<=0:parser.error("positive native club UID required")
    if args.out and (args.out.suffix.lower()!=".json" or args.out.exists()):parser.error("output must be a new local JSON file")
    try:
        packet=capture_raw(args.club_uid);p=packet["projection"]
        if args.out:
            with args.out.open("x",encoding="utf-8") as f:json.dump(packet if args.raw else p,f,ensure_ascii=False,indent=2,allow_nan=False)
        # Keep names, match identifiers and player rows out of default stdout.
        print(json.dumps({"state":"LIVE","tick":p["tick"],"players_observed":len(p["players"]),"event_rows":len(p["events"]),"events_available":p["events_available"],"coverage":packet["coverage"]}))
        return 0
    except (ValueError,OSError,TypeError,KeyError,AttributeError) as e:
        print(json.dumps({"state":"UNAVAILABLE","error":str(e)}));return 1
if __name__=="__main__":raise SystemExit(main())
