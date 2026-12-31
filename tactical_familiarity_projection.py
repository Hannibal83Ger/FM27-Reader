"""Reference-model projection for six option-based familiarity areas.
Formula/reference mapping: FMLibreEditor tactical_areas.rs and familiarity.rs;
same-save joins use independently decoded personal records and training history.
Not the game's verified current UI or active tactic; shape areas are unresolved.
"""
import argparse,json,struct,math
from pathlib import Path
from datetime import date
from collections import Counter
AREA_NAMES=('Line of Engagement','Pressing Intensity','Pressing Trap','Passing Style','Build Up','Chance Creation','In Possession Shape','Out Of Possession Shape')
# The published model uses ordered flag groups; first present bit wins.
def area_options(vector):
 if len(vector)==12:vector=vector+bytes(4)
 if len(vector)!=16:raise ValueError('TACTIC_VECTOR_LENGTH')
 w1,w2=struct.unpack('<QQ',vector)
 conflicts=[]
 def pick(w,pairs,default,label):
  candidates=[value for bit,value in pairs if w&(1<<bit)]
  if len(candidates)>1:conflicts.append(label)
  return candidates[0] if candidates else default
 line=pick(w1,[(61,17),(63,3)],10,'engagement')+pick(w1,[(56,3),(57,2),(58,-2),(59,-3)],0,'defensive line')
 intensity=pick(w2,[(1,17),(2,14),(3,6),(4,3)],10,'press intensity')+pick(w2,[(6,3),(7,-3)],0,'defensive transition')
 trap=pick(w2,[(16,20),(17,1)],10,'press trap')
 passing=pick(w1,[(1,17),(2,14),(3,6),(4,3)],10,'directness')+pick(w1,[(46,3),(47,2),(48,-2),(49,-3)],0,'tempo')
 build=pick(w1,[(7,17),(8,3)],10,'build up')+pick(w1,[(44,3),(45,-3)],0,'goal kicks')
 chance=pick(w1,[(9,13),(17,7)],10,'patience')+pick(w1,[(15,2),(16,-2)],0,'distance shots')+pick(w1,[(5,2),(6,-2)],0,'pass reception')+pick(w1,[(54,3),(55,-3)],0,'attacking transition')
 opts=[max(1,x) for x in (line,intensity,trap,passing,build,chance)]
 if any(x>20 for x in opts):raise ValueError('TACTIC_OPTION_RANGE')
 return opts,conflicts
AGE=(((6,12),(13,9),(20,7),(41,6),(83,4),(251,2)),((6,12),(13,9),(20,7),(41,5),(83,4),(193,3),(251,2)))
SESSION=((8,.75),(10,.8),(12,.85),(14,.9),(16,.95),(18,1),(20,1))
PLAYER=((8,.7),(10,.75),(12,.8),(13,.85),(14,.87),(15,.9),(16,.95),(17,.97),(18,1),(20,1))
WEEKS=((0,.6),(4,.65),(8,.7),(26,.75),(52,.8),(78,.85),(104,.9),(130,.95),(156,1))
KIND={0:1,1:.8,2:.2,3:.8,4:.1}
def ceiling(table,value,default):return next((v for threshold,v in table if value<=threshold),default)
def floor(table,value,default):return next((v for threshold,v in reversed(table) if value>=threshold),default)
def signed8(v):return v-256 if v>=128 else v
def history_points(entry,option,today):
 if entry['areaRaw']>=6 or entry['shapeFlagRaw']!=0:return 0.0
 gap=abs(signed8(entry['optionRaw'])-option)
 similarity=max(0.0,1.0-gap/10)
 age=(today-entry['dayOfYearRaw'])%365
 return similarity*ceiling(AGE[bool(entry['ageFlagRaw'])],age,0)*KIND.get(entry['kindRaw'],0)*ceiling(SESSION,entry['sessionFactorRaw'],1)*ceiling(PLAYER,signed8(entry['playerFactorRaw']),1)*floor(WEEKS,entry['weeksFactorRaw'],.75)
def record_score(options,target):
 if not options:return 0
 return max(1000,max(x['valueRaw']-1000*abs(x['optionRaw']-target) for x in options))//100
def per_player(person,history,options,today):
 record=person.get('record')
 if not record:return None
 by_area={x['areaRaw']:x['options'] for x in record['areas']}
 if set(by_area)!=set(range(6)):raise ValueError('PERSONAL_AREAS_INCOMPLETE')
 sums=[0.0]*6;seen=Counter();unknown=0
 if history is not None:
  for e in history['entries']:
   a=e['areaRaw']
   if a>=6:continue
   seen[a]+=1
   unknown+=e['kindRaw'] not in KIND or e['shapeFlagRaw']!=0
   sums[a]+=history_points(e,options[a],today)
 rows=[]
 for a,t in enumerate(options):
  p=record_score(by_area[a],t)
  h=min(100,max(0,math.floor(sums[a]+.5))) if history is not None else None
  rows.append(dict(areaRaw=a,referenceLabel=AREA_NAMES[a],targetOption=t,personalRecordCandidate=p,historyCandidate=h,combinedCandidate=(p+h)//2 if h is not None else None,historyEntries=seen[a]))
 return dict(nativeUniqueId=person['nativeUniqueId'],name=person['name'],teamSlot=person['teamSlot'],areas=rows,sixAreaMeanCandidate=round(sum(x['combinedCandidate'] for x in rows)/6,2) if history is not None else None,shapeAreasUnresolved=True,unknownHistoryEntries=unknown)
def project(personal,history,tactic,club):
 if personal['savedDate']!=history['savedDate'] or personal['build']!=history['build']:raise ValueError('SOURCE_SCOPE_MISMATCH')
 vector=bytes.fromhex(tactic['instructionsHex']);opts,conflicts=area_options(vector)
 today=date.fromisoformat(personal['savedDate']).timetuple().tm_yday-1
 by_uid={x['nativeUniqueId']:x for x in history['rows']}
 if len(by_uid)!=len(history['rows']):raise ValueError('HISTORY_IDENTITY_AMBIGUOUS')
 result=[];unavailable=0
 for p in personal['rows']:
  h=by_uid.get(p['nativeUniqueId'])
  if h and (h['name']!=p['name'] or h['teamSlot']!=p['teamSlot']):raise ValueError('SAME_SAVE_PLAYER_CONFLICT')
  r=per_player(p,h,opts,today)
  if r is None:unavailable+=1;continue
  result.append(r)
 if not result:raise ValueError('EMPTY_FAMILIARITY_PROJECTION')
 means=[v['sixAreaMeanCandidate'] for v in result if v['sixAreaMeanCandidate'] is not None]
 return dict(build=personal['build'],savedDate=personal['savedDate'],scopeSaveClubUid=club,tacticName=tactic['name'],tacticSha256=tactic['sha256'],referenceOptions=[dict(areaRaw=i,referenceLabel=AREA_NAMES[i],option=v) for i,v in enumerate(opts)],conflictingOptionBitGroups=conflicts,availablePersonal=len(result),unavailablePersonal=unavailable,combinedSixAreaPeople=len(means),meanSixAreaCandidate=round(sum(means)/len(means),2) if means else None,shapeAreasUnresolved=[6,7],currentUiPercentVerified=False,activeTacticVerified=False,quality='SOURCE_MODEL_CANDIDATE_SIX_OPTION_AREAS_ONLY',rows=result)
def read(save,tactic,club,include_loans=False):
 from saved_player_familiarity import read as personal_read
 from tactical_training_history import read as history_read
 from native_tactic_reader import read_tactic
 p=Path(save);before=p.stat()
 f=personal_read(p,club,include_loans);h=history_read(p,club,include_loans,True);t=read_tactic(tactic,True)
 after=p.stat()
 if (before.st_size,before.st_mtime_ns,before.st_ino)!=(after.st_size,after.st_mtime_ns,after.st_ino):raise ValueError('SAVE_CHANGED')
 return project(f,h,t,club)
def summary(r):return {k:v for k,v in r.items() if k!='rows'}
def main(argv=None):
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('save',type=Path);p.add_argument('tactic',type=Path);p.add_argument('--club-uid',type=int,required=True);p.add_argument('--include-loans',action='store_true');p.add_argument('--details',action='store_true');a=p.parse_args(argv);r=read(a.save,a.tactic,a.club_uid,a.include_loans);print(json.dumps(r if a.details else summary(r),ensure_ascii=True));return 0
if __name__=='__main__':raise SystemExit(main())
