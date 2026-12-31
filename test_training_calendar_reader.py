import unittest
from datetime import date,timedelta
from types import SimpleNamespace as S
from training_calendar_reader import session_evidence,project,BUILD
class CalendarWitness(unittest.TestCase):
 def test_controlled_change(self):
  self.assertEqual(session_evidence(300,'REST',BUILD)['observedUiLabelDe'],'Pause')
  self.assertEqual(session_evidence(301,'RECOVERY',BUILD)['observationStatus'],'CONTROLLED_CHANGE')
 def test_conflict_no_upstream_override(self):
  r=session_evidence(100,None,BUILD);self.assertEqual(r['observedUiLabelDe'],'Geheimtraining');self.assertIsNone(r['upstreamLabel'])
 def test_build_gate_and_unknown(self):
  self.assertIsNone(session_evidence(100,None,'other')['observedUiLabelDe']);self.assertIsNone(session_evidence(999,None,BUILD)['observedUiLabelDe'])
  self.assertRaises(ValueError,session_evidence,-1,None,BUILD)
 def test_complete_ordered_week(self):
  monday=date(2026,1,5);session=S(raw=300,label=S(name='REST'));days=[S(day=monday+timedelta(days=i),sessions=(session,)*3) for i in range(7)];w=S(week_start=monday,days=days);team=S(team_id=1,weeks=[w])
  out=project(team,BUILD,monday);self.assertEqual(out['slots'],21);self.assertFalse(out['attendanceVerified']);self.assertEqual(out['days'][3]['sessions'][1]['slot'],2)
  days[3].day=monday;self.assertRaises(ValueError,project,team,BUILD,monday)
if __name__=='__main__':unittest.main()
