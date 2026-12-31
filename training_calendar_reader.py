"""Read saved FM27 training weeks; per-build observed UI labels remain separate
from upstream enum labels. No writes, no attendance/actual workload inference.
"""
import argparse,json,sys
from datetime import date
from pathlib import Path
BUILD='27.2.1+2536568'
# Repeated 21-cell in-game observation and a one-cell before/after save
# comparison on this exact build. No private dates, clubs or saves distributed.
OBSERVED={100:('Geheimtraining','Closed Training'),102:('Letztes Drittel','Final Third'),107:('Freist\u00f6\u00dfe','Free Kicks'),108:('Elfmeter','Penalties'),200:('Individuelle Entwicklung','Individual Development'),300:('Pause','Rest'),301:('Erholung','Recovery'),402:('Reisen','Travel'),500:('Spiel','Match')}
def session_evidence(raw,upstream,build):
 if type(raw) is not int or not 0<=raw<=65535:raise ValueError('TRAINING_RAW')
 pair=OBSERVED.get(raw) if build==BUILD else None
 return dict(raw=raw,upstreamLabel=upstream,observedUiLabelDe=pair[0] if pair else None,englishGloss=pair[1] if pair else None,observationStatus=('CONTROLLED_CHANGE' if raw in (300,301) else 'EXACT_WEEK_UI_OBSERVATION') if pair else 'NOT_OBSERVED_ON_THIS_BUILD',calendarOnly=True)
def project(team,build,week):
 rows=[w for w in team.weeks if w.week_start==week]
 if len(rows)!=1:raise ValueError('TRAINING_WEEK_NOT_UNIQUE')
 w=rows[0];days=[]
 if len(w.days)!=7:raise ValueError('TRAINING_WEEK_INCOMPLETE')
 for i,d in enumerate(w.days):
  if d.day is None or (d.day-week).days!=i or len(d.sessions)!=3:raise ValueError('TRAINING_DAY_ALIGNMENT')
  days.append(dict(day=d.day.isoformat(),sessions=[dict(slot=j+1,**session_evidence(x.raw,None if x.label.name=='UNKNOWN' else x.label.name,build)) for j,x in enumerate(d.sessions)]))
 return dict(week=week.isoformat(),build=build,teamId=team.team_id,days=days,slots=21,attendanceVerified=False,workloadVerified=False)
def read_calendar(path,club_uid,week,team_slot=0):
 sys.path.insert(0,str(Path(__file__).resolve().parent/'vendor'))
 import fmsave
 p=Path(path);before=p.stat();week=date.fromisoformat(week) if isinstance(week,str) else week
 if week.weekday()!=0:raise ValueError('WEEK_MUST_START_MONDAY')
 with fmsave.open(p) as s:
  if s.info.game!='FM27':raise ValueError('FM27_REQUIRED')
  rows=[t for t in s.training() if t.club_uid==club_uid and t.team_slot==team_slot]
  if len(rows)!=1:raise ValueError('TRAINING_TEAM_NOT_UNIQUE')
  out=project(rows[0],s.info.build,week)
  out['savedDate']=str(s.info.game_date)
 after=p.stat()
 if (before.st_size,before.st_mtime_ns,before.st_ino)!=(after.st_size,after.st_mtime_ns,after.st_ino):raise ValueError('SAVE_CHANGED')
 return out
def main(argv=None):
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('save',type=Path);p.add_argument('--club-uid',type=int,required=True);p.add_argument('--week',required=True);p.add_argument('--team-slot',type=int,default=0);a=p.parse_args(argv);print(json.dumps(read_calendar(a.save,a.club_uid,a.week,a.team_slot),ensure_ascii=False));return 0
if __name__=='__main__':raise SystemExit(main())
