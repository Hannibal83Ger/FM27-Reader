"""Read an independently observed four-float sequence in FM27 training_man.
These are rating-like candidates, not a verified current UI training grade.
No process memory, game changes or save writes.
"""
import argparse,json,math,struct,sys
from pathlib import Path
BUILD='27.2.1+2536568'
FMSAVE_VERSION='0.26.3'
MARKER=b'\x01\x04\x00\x00\x00'
ROW_BYTES=25
MAX_SECTION=32*1024*1024
MAX_ROWS=4096
def discover(data):
 if not 0<len(data)<=MAX_SECTION:raise ValueError('TRAINING_SECTION_BOUNDS')
 candidates=[];p=-1
 while (p:=data.find(MARKER,p+1))>=0:
  start=p-4
  if start<5 or data[start-5]!=1:continue
  count=struct.unpack_from('<I',data,start-4)[0]
  if not 8<=count<=MAX_ROWS or start+ROW_BYTES*count>len(data):continue
  rows={}
  for i in range(count):
   at=start+i*ROW_BYTES
   if data[at+4:at+9]!=MARKER:break
   selector=struct.unpack_from('<I',data,at)[0]
   values=struct.unpack_from('<4f',data,at+9)
   if not 0<selector<=2_000_000 or selector in rows or any(not math.isfinite(x) or not 0<=x<=10.01 for x in values):break
   rows[selector]=values
  if len(rows)==count:candidates.append(rows)
  if len(candidates)>1:raise ValueError('TRAINING_RATING_TABLE_AMBIGUOUS')
 if len(candidates)!=1:raise ValueError('TRAINING_RATING_TABLE_UNAVAILABLE')
 return candidates[0]
def link(rows,records,players,club_uid,include_loans=False):
 by_uid={}
 for p in players:
  if p.uid in by_uid:raise ValueError('DUPLICATE_PLAYER_UID')
  by_uid[p.uid]=p
 seen=set();linked=[];scoped=[];unresolved=0
 for selector,values in rows.items():
  pos=records.position_by_pindex.get(selector-1)
  if pos is None or pos in records.ambiguous_positions:unresolved+=1;continue
  uid=records.uids[pos];p=by_uid.get(uid)
  if p is None or not p.unique_id:unresolved+=1;continue
  if p.unique_id in seen:raise ValueError('DUPLICATE_NATIVE_UID')
  seen.add(p.unique_id);linked.append(p)
  if p.club_uid!=club_uid and not (include_loans and p.loan_parent_club_uid==club_uid):continue
  scoped.append(dict(nativeUniqueId=p.unique_id,name=p.name,teamSlot=p.team_slot,selector=selector,rawRatingSequence=list(values),uiCurrentRating=None,uiCurrentRatingVerified=False,saveRawCondition=getattr(p,"raw_condition",None),saveRawFatigue=getattr(p,"raw_fatigue",None),saveRawMatchSharpness=getattr(p,"raw_match_sharpness",None),individualTrainingIntensity=getattr(p,"individual_training_intensity",None)))
 if not scoped:raise ValueError('TRAINING_SCOPE_EMPTY')
 return dict(tableRows=len(rows),linkedRows=len(linked),unresolvedSelectors=unresolved,scopeRows=len(scoped),rows=scoped)
def read(path,club_uid,include_loans=False):
 sys.path.insert(0,str(Path(__file__).resolve().parent/'vendor'));import fmsave
 if fmsave.__version__!=FMSAVE_VERSION:raise ValueError('UNTESTED_FMSAVE_VERSION')
 if type(club_uid)is not int or club_uid<=0:raise ValueError('EXPLICIT_CLUB_UID_REQUIRED')
 p=Path(path).resolve(strict=True)
 if p.suffix.casefold()!='.fm':raise ValueError('EXPECTED_SAVE')
 a=p.stat()
 with fmsave.open(p) as fm:
  if fm.info.game!='FM27' or fm.info.build!=BUILD:raise ValueError('UNTESTED_TRAINING_RATING_BUILD')
  with fm._context.section('training_man') as data:rows=discover(data)
  players=fm.players();records=fm._context.player_records()
  result=link(rows,records,players,club_uid,include_loans)
  result.update(build=BUILD,savedDate=str(fm.info.game_date),source='training_man counted selector table',quality='RATING_LIKE_HISTORY_CANDIDATE_NOT_CURRENT_UI_GRADE',datesOfSamplesVerified=False,workloadVerified=False)
 z=p.stat()
 if (a.st_size,a.st_mtime_ns,a.st_ino)!=(z.st_size,z.st_mtime_ns,z.st_ino):raise ValueError('SAVE_CHANGED')
 return result
def summary(r):return {k:v for k,v in r.items() if k!='rows'}
def main(argv=None):
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('save',type=Path);p.add_argument('--club-uid',type=int,required=True);p.add_argument('--include-loans',action='store_true');p.add_argument('--details',action='store_true');a=p.parse_args(argv);r=read(a.save,a.club_uid,a.include_loans);print(json.dumps(r if a.details else summary(r),ensure_ascii=True));return 0
if __name__=='__main__':raise SystemExit(main())
