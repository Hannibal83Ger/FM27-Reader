"""Join saved tactical shape records with training history by native player and raw tag.
The 16-bit history tag is NOT a full 13-byte formation key. Multiple full keys
can share it. No FMF-to-shape mapping or current tactical-effectiveness UI is inferred.
"""
from pathlib import Path
from collections import Counter,defaultdict
import argparse,json

PHASE={6:'In possession',7:'Out of possession'}

def group_player(person,history):
 record=person.get('record')
 if record is None:return None
 by_tag=defaultdict(list)
 for s in record['shapes']:
  key=bytes.fromhex(s['formationRawHex'])
  tag=s['tagRaw']
  if len(key)!=13 or int.from_bytes(key[:2],'little')!=tag:
   raise ValueError('SHAPE_KEY_TAG_CONFLICT')
  by_tag[tag].append(s)
 events=defaultdict(list)
 if history is not None:
  for e in history['entries']:
   a=e['areaRaw']
   if a not in PHASE:continue
   tag=e['tagRaw']
   if bool(tag&0x2000)!=(a==7) or e['shapeFlagRaw']!=1 or e['optionRaw']!=255:
    raise ValueError('SHAPE_HISTORY_DISCRIMINATOR_CONFLICT')
   events[tag].append(e)
 result=[]
 for tag in sorted(set(by_tag)|set(events)):
  shapes=by_tag.get(tag,[])
  keys={s['formationRawHex'] for s in shapes}
  es=events.get(tag,[])
  status='NO_PERSONAL_KEY' if not keys else ('ONE_PERSONAL_KEY' if len(keys)==1 else 'AMBIGUOUS_PERSONAL_KEYS')
  a=7 if tag&0x2000 else 6
  result.append(dict(tagRaw=tag,areaRaw=a,phaseReference=PHASE[a],personalRows=shapes,distinctPersonalKeys=len(keys),linkStatus=status,historyEntries=len(es) if history is not None else None,distinctRawDays=len({e['dayOfYearRaw'] for e in es}) if history is not None else None,kindCounts=dict(Counter(e['kindRaw'] for e in es)) if history is not None else None))
 return dict(nativeUniqueId=person['nativeUniqueId'],name=person['name'],teamSlot=person['teamSlot'],historyAvailable=history is not None,groups=result)

def join(personal,history,club):
 if any(personal[k]!=history[k] for k in ('savedDate','build')):raise ValueError('SOURCE_SCOPE_MISMATCH')
 by_uid={x['nativeUniqueId']:x for x in history['rows']}
 if len(by_uid)!=len(history['rows']) or len({x['nativeUniqueId'] for x in personal['rows']})!=len(personal['rows']):
  raise ValueError('DUPLICATE_PLAYER_IDENTITY')
 rows=[];counts=Counter();groups=Counter();phase_counts=Counter();unavailable=0
 for p in personal['rows']:
  h=by_uid.get(p['nativeUniqueId'])
  if h and (h['name']!=p['name'] or h['teamSlot']!=p['teamSlot']):raise ValueError('SAME_SAVE_PLAYER_CONFLICT')
  r=group_player(p,h)
  if r is None:unavailable+=1;continue
  rows.append(r)
  for g in r['groups']:
   if g['historyEntries'] is None or g['historyEntries']==0:continue
   counts[g['linkStatus']]+=g['historyEntries'];groups[g['linkStatus']]+=1
   phase_counts[g['areaRaw']]+=g['historyEntries']
 if not rows:raise ValueError('EMPTY_SHAPE_EVIDENCE')
 return dict(build=personal['build'],savedDate=personal['savedDate'],scopeSaveClubUid=club,availablePersonal=len(rows),unavailablePersonal=unavailable,peopleWithHistory=sum(r['historyAvailable'] for r in rows),historyShapeEvents=sum(counts.values()),historyEventsByLinkStatus=dict(counts),historyTagGroupsByLinkStatus=dict(groups),historyEventsByArea=dict(phase_counts),fullFormationKeyFromHistoryVerified=False,explicitTacticShapeMappingVerified=False,currentUiPercentVerified=False,quality='RAW_TAG_LINKAGE_NOT_FORMATION_EQUIVALENCE',rows=rows)

def read(save,club,include_loans=False):
 from saved_player_familiarity import read as personal_read
 from tactical_training_history import read as history_read
 p=Path(save);before=p.stat()
 f=personal_read(p,club,include_loans);h=history_read(p,club,include_loans,True)
 after=p.stat()
 if (before.st_size,before.st_mtime_ns,before.st_ino)!=(after.st_size,after.st_mtime_ns,after.st_ino):raise ValueError('SAVE_CHANGED')
 return join(f,h,club)

def summary(r):return {k:v for k,v in r.items() if k!='rows'}
def main(argv=None):
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('save',type=Path);p.add_argument('--club-uid',type=int,required=True);p.add_argument('--include-loans',action='store_true');p.add_argument('--details',action='store_true');a=p.parse_args(argv);r=read(a.save,a.club_uid,a.include_loans);print(json.dumps(r if a.details else summary(r),ensure_ascii=True));return 0
if __name__=='__main__':raise SystemExit(main())
