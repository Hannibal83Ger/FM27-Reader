"""Saved FM27 tactical training history. Source format research (live layout):
https://github.com/tozmoz/FMLibreEditor/blob/main/crates/fmlibre-core/src/familiarity.rs
Save framing, independently observed: counted selectors, marker 5, per-player
count, 13-byte entries with the additional marker after day-of-year.
No current tactical-familiarity percentage or attendance is inferred.
"""
from pathlib import Path
import argparse,collections,struct,sys,json
BUILD='27.2.1+2536568'
VERSION='0.26.3'
ENTRY=struct.Struct('<HBH8B')
MAX_SECTION=32*1024*1024
MAX_PEOPLE=4096
MAX_PER_PERSON=20_000
MAX_TOTAL=2_000_000
PREVIOUS_SESSION_CODE_LABELS={0:'Passing Style',1:'Build Up',2:'Chance Creation',3:'In Possession Shape',4:'Line of Engagement',5:'Pressing Intensity',6:'Pressing Trap',7:'Out Of Possession Shape'}
AREAS={0:'Line of Engagement',1:'Pressing Intensity',2:'Pressing Trap',3:'Passing Style',4:'Build Up',5:'Chance Creation',6:'In Possession Shape',7:'Out Of Possession Shape'}
AREA_REFERENCE_SOURCE='FMLibreEditor tactical_areas.rs / familiarity.rs + MatchLens team-bit catalogue; not direct UI witness'
def decode_entry(raw):
 if len(raw)!=ENTRY.size:raise ValueError('TRAINING_HISTORY_ENTRY_SIZE')
 day,marker,tag,area,kind,option,age,shape,session,player,weeks=ENTRY.unpack(raw)
 if marker!=5 or day>365 or area>7:raise ValueError('TRAINING_HISTORY_ENTRY_MARKER')
 return dict(dayOfYearRaw=day,tagRaw=tag,areaRaw=area,areaReferenceLabel=AREAS[area],priorSessionCodeReferenceLabel=PREVIOUS_SESSION_CODE_LABELS[area],areaReferenceSource=AREA_REFERENCE_SOURCE,kindRaw=kind,optionRaw=option,ageFlagRaw=age,shapeFlagRaw=shape,sessionFactorRaw=session,playerFactorRaw=player,weeksFactorRaw=weeks)
def decode_table(data,start,count):
 if not 8<=count<=MAX_PEOPLE or start<4 or start>len(data)-9:raise ValueError('TRAINING_HISTORY_COUNT')
 rows={};pos=start;previous=0;total=0
 for _ in range(count):
  if pos+9>len(data):raise ValueError('TRAINING_HISTORY_HEADER')
  selector,marker,n=struct.unpack_from('<IBI',data,pos)
  finish=pos+9+ENTRY.size*n
  if not previous<selector<=2_000_000 or marker!=5 or n>MAX_PER_PERSON or finish>len(data) or total+n>MAX_TOTAL:raise ValueError('TRAINING_HISTORY_ROW')
  raw=data[pos+9:finish]
  if any(e[1]!=5 or e[0]>365 or e[3]>7 for e in ENTRY.iter_unpack(raw)):raise ValueError('TRAINING_HISTORY_ENTRY')
  rows[selector]=raw;previous=selector;pos=finish;total+=n
 if total<count:raise ValueError('TRAINING_HISTORY_EMPTY')
 return rows,pos,total
def discover(data):
 if not 0<len(data)<=MAX_SECTION:raise ValueError('TRAINING_HISTORY_SECTION')
 at=-1;results=[]
 while (at:=data.find(b'\x05',at+1))>=0:
  start=at-4
  if start<4 or start+22>len(data):continue
  count=struct.unpack_from('<I',data,start-4)[0]
  n=struct.unpack_from('<I',data,at+1)[0]
  if not 8<=count<=MAX_PEOPLE or not 1<=n<=MAX_PER_PERSON or data[start+11]!=5:continue
  try:r=decode_table(data,start,count)
  except (ValueError,struct.error):continue
  results.append(r)
  if len(results)>1:raise ValueError('TRAINING_HISTORY_AMBIGUOUS')
 if len(results)!=1:raise ValueError('TRAINING_HISTORY_UNAVAILABLE')
 return results[0]
def link(rows,records,players,club_uid,include_loans=False,details=False):
 by_uid={}
 for p in players:
  if p.uid in by_uid:raise ValueError('DUPLICATE_PLAYER_UID')
  by_uid[p.uid]=p
 seen=set();linked=0;unresolved=0;scope=[]
 for selector,raw in rows.items():
  pos=records.position_by_pindex.get(selector-1)
  if pos is None or pos in records.ambiguous_positions:unresolved+=1;continue
  p=by_uid.get(records.uids[pos])
  if p is None or not p.unique_id:unresolved+=1;continue
  if p.unique_id in seen:raise ValueError('DUPLICATE_NATIVE_UID')
  seen.add(p.unique_id);linked+=1
  if p.club_uid!=club_uid and not (include_loans and p.loan_parent_club_uid==club_uid):continue
  counts=collections.Counter();kinds=collections.Counter();days=set();options=collections.defaultdict(collections.Counter)
  for day,marker,tag,area,kind,option,age,shape,session,player,weeks in ENTRY.iter_unpack(raw):
   counts[area]+=1;kinds[kind]+=1;days.add(day);options[area][option]+=1
  row=dict(nativeUniqueId=p.unique_id,name=p.name,teamSlot=p.team_slot,selector=selector,entryCount=len(raw)//ENTRY.size,areaCounts=dict(sorted(counts.items())),kindCounts=dict(sorted(kinds.items())),distinctRawDayCount=len(days),optionCounts={k:dict(sorted(v.items())) for k,v in sorted(options.items())})
  if details:row['entries']=[decode_entry(raw[i:i+ENTRY.size]) for i in range(0,len(raw),ENTRY.size)]
  scope.append(row)
 if not scope:raise ValueError('TRAINING_HISTORY_SCOPE_EMPTY')
 return dict(tablePeople=len(rows),linkedPeople=linked,unresolvedSelectors=unresolved,scopePeople=len(scope),scopeEntries=sum(r['entryCount'] for r in scope),rows=scope)
def read(path,club_uid,include_loans=False,details=False):
 sys.path.insert(0,str(Path(__file__).resolve().parent/'vendor'));import fmsave
 if fmsave.__version__!=VERSION:raise ValueError('UNTESTED_FMSAVE_VERSION')
 if type(club_uid)is not int or club_uid<=0:raise ValueError('EXPLICIT_CLUB_UID_REQUIRED')
 p=Path(path).resolve(strict=True)
 if p.suffix.casefold()!='.fm':raise ValueError('EXPECTED_SAVE')
 a=p.stat()
 with fmsave.open(p) as fm:
  if fm.info.game!='FM27' or fm.info.build!=BUILD:raise ValueError('UNTESTED_TACTICAL_HISTORY_BUILD')
  with fm._context.section('training_man') as data:rows,_,total=discover(data)
  players=fm.players();records=fm._context.player_records();result=link(rows,records,players,club_uid,include_loans,details)
  result.update(build=BUILD,savedDate=str(fm.info.game_date),tableEntries=total,source='training_man counted history table',quality='VERIFIED_SAVE_FRAMING_REFERENCE_LABELS',currentFamiliarityVerified=False,attendanceVerified=False,yearOfEntryVerified=False)
 z=p.stat()
 if (a.st_size,a.st_mtime_ns,a.st_ino)!=(z.st_size,z.st_mtime_ns,z.st_ino):raise ValueError('SAVE_CHANGED')
 return result
def summary(r):return {k:v for k,v in r.items() if k!='rows'}
def main(argv=None):
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('save',type=Path);p.add_argument('--club-uid',type=int,required=True);p.add_argument('--include-loans',action='store_true');p.add_argument('--details',action='store_true');a=p.parse_args(argv);r=read(a.save,a.club_uid,a.include_loans,a.details);print(json.dumps(r if a.details else summary(r),ensure_ascii=True));return 0
if __name__=='__main__':raise SystemExit(main())
