"""FM27 saved player-club/nation cohesion, with an optional read-only live witness.

The saved list is anchored immediately after the validated person relation
records: 0xff, little-endian u32 count, then 7-byte records (no live padding).
Live layout reference: FMLibreEditor docs/recon/fm27-steam-macos.md (Team cohesion).
A mean of observed player values is NOT the game's cached Dynamics UI rating.
"""
from pathlib import Path
from collections import Counter
from threading import RLock
import argparse,json,struct,sys
BUILD='27.2.1+2536568'
VERSION='0.26.3'
MAX_ENTRIES=128
LOCK=RLock()
SAVE_ENTRY=struct.Struct('<IBbB')
LIVE_ENTRY=struct.Struct('<iBbBB')

def decode_entries(raw,live=False):
 st=LIVE_ENTRY if live else SAVE_ENTRY
 if len(raw)%st.size or len(raw)//st.size>MAX_ENTRIES:raise ValueError('COHESION_ENTRY_SIZE')
 rows=[];keys=set()
 for v in st.iter_unpack(raw):
  i,k,score,flag=v[:4]
  if not 0<=i<2_000_000 or k not in (1,2) or not (1 if k==1 else 0)<=score<=100 or (flag!=0 if k==1 else flag not in (0,1)):
   raise ValueError('COHESION_ENTRY_VALUE')
  if (k,i) in keys:raise ValueError('COHESION_DUPLICATE_TARGET')
  keys.add((k,i))
  row=dict(indexRaw=i,kindRaw=k,targetKind='club' if k==1 else 'nation',valueRaw=score,flagRaw=flag)
  if live:row['paddingRaw']=v[4]
  rows.append(row)
 return rows

def decode_saved(data,at,end):
 if not 0<=at<=end-5 or end>len(data) or data[at]!=255:raise ValueError('COHESION_MARKER')
 n=struct.unpack_from('<I',data,at+1)[0];stop=at+5+7*n
 if n>MAX_ENTRIES or stop>end:raise ValueError('COHESION_COUNT')
 return decode_entries(data[at+5:stop])

def parse_person(data,end,p,pd):
 start=pd.last_block_start
 if not isinstance(start,int) or start<0:return None
 birth=start+pd.legal_name_offset_from_block_start+len((p.legal_name or '').encode('utf8'))
 if birth+4>end or birth<start:return None
 from fmsave._scan import decode_date
 if decode_date(data,birth)!=p.birth_date:return None
 present_at=birth+pd.relation_present_offset;count_at=birth+pd.relation_count_offset
 if not birth<=present_at<end or not birth<=count_at<end:return None
 # Nonempty preceding relation table is the independently verified anchor.
 if data[present_at]!=1 or data[count_at]==0:return None
 at=birth+pd.relation_entries_offset+pd.relation_entry_bytes*data[count_at]-1
 return decode_saved(data,at,end)

def current_value(entries,index):
 if entries is None or index is None:return None
 return next((e['valueRaw'] for e in entries if e['kindRaw']==1 and e['indexRaw']==index),None)

def pack_summary(rows,club_uid,club_index,saved_date,source):
 present=[r['requestedClubCohesionRaw'] for r in rows if r['requestedClubCohesionRaw'] is not None]
 seniors=[r['requestedClubCohesionRaw'] for r in rows if r['isRequestedClubSenior'] and r['requestedClubCohesionRaw'] is not None]
 return dict(build=BUILD,observedGameDate=saved_date,scopeClubUid=club_uid,scopeClubIndexRaw=club_index,scopePeople=len(rows),availableRecords=sum(r['entries'] is not None for r in rows),statusCounts=dict(Counter(r['status'] for r in rows)),entryCount=sum(len(r['entries'] or []) for r in rows),requestedClubValues=len(present),requestedClubObservedMean=round(sum(present)/len(present),2) if present else None,seniorPeople=sum(r['isRequestedClubSenior'] for r in rows),seniorValues=len(seniors),seniorObservedMean=round(sum(seniors)/len(seniors),2) if seniors else None,dynamicsUiValueVerified=False,source=source,rows=rows)

def read(save,club_uid,include_loans=False):
 sys.path.insert(0,str(Path(__file__).resolve().parent/'vendor'));import fmsave
 from fmsave.readers import players as impl
 if fmsave.__version__!=VERSION:raise ValueError('UNTESTED_FMSAVE_VERSION')
 if type(club_uid)is not int or club_uid<=0:raise ValueError('EXPLICIT_CLUB_UID_REQUIRED')
 p=Path(save).resolve(strict=True)
 if p.suffix.casefold()!='.fm':raise ValueError('EXPECTED_SAVE')
 a=p.stat();rows=[]
 with LOCK, fmsave.open(p) as fm:
  if fm.info.game!='FM27' or fm.info.build!=BUILD:raise ValueError('UNTESTED_COHESION_BUILD')
  ci=fm._context.club_index();clubs=ci.uid_by_club_index;indices={uid:i for i,uid in clubs.items()}
  if len(indices)!=len(clubs) or club_uid not in indices:raise ValueError('CLUB_INDEX_NOT_UNIQUE')
  target=indices[club_uid];orig=impl.PlayerDecoder.decode
  def observe(self,data,offset,end,**kw):
   v,c=orig(self,data,offset,end,**kw)
   if v.club_uid==club_uid or (include_loans and v.loan_parent_club_uid==club_uid):
    if v.unique_id and v.name:
     try:
      entries=parse_person(data,end,v,self.person_decoder)
      status='VERIFIED_SAVE_FRAMING' if entries is not None else 'ANCHOR_UNAVAILABLE'
     except (ValueError,struct.error):entries=None;status='UNVERIFIED_LAYOUT'
     if entries is not None:
      for e in entries:
       e['targetClubUid']=clubs.get(e['indexRaw']) if e['kindRaw']==1 else None
     rows.append(dict(nativeUniqueId=v.unique_id,name=v.name,birthDate=str(v.birth_date) if v.birth_date else None,teamSlot=v.team_slot,currentClubUid=v.club_uid,loanParentClubUid=v.loan_parent_club_uid,isRequestedClubSenior=(v.club_uid==club_uid and v.team_slot==0),entries=entries,requestedClubCohesionRaw=current_value(entries,target),currentClubCohesionRaw=current_value(entries,indices.get(v.club_uid)),status=status))
   return v,c
  impl.PlayerDecoder.decode=observe
  try:fm.players()
  finally:impl.PlayerDecoder.decode=orig
  dt=str(fm.info.game_date)
 z=p.stat()
 if (a.st_size,a.st_mtime_ns,a.st_ino)!=(z.st_size,z.st_mtime_ns,z.st_ino):raise ValueError('SAVE_CHANGED')
 if not rows or len(rows)!=len({r['nativeUniqueId'] for r in rows}):raise ValueError('COHESION_SCOPE_EMPTY_OR_AMBIGUOUS')
 return pack_summary(rows,club_uid,target,dt,'saved player person relation suffix')

def read_live(pid,club_uid):
 # This optional entry point uses the existing build-gated Windows read-only adapter.
 from reader20 import WindowsReader,witness,club_find,LAYOUT,ptr_at,pointer,read_u,vector,player_read,u,fmdate,entries
 if type(club_uid)is not int or club_uid<=0:raise ValueError('EXPLICIT_CLUB_UID_REQUIRED')
 with WindowsReader(pid) as r:
  w=witness(r);(club,uid,_),_=club_find(r,None,club_uid);c=LAYOUT['club'];t=LAYOUT['team'];l=LAYOUT['player']
  team=ptr_at(r,ptr_at(r,club+c['teams']))
  if not pointer(team) or ptr_at(r,team+t['club'])!=club or read_u(r,team+t['kind'],'B')!=0:raise ValueError('SENIOR_CLUB_TEAM_NOT_PROVEN')
  idx=read_u(r,club+8,'I');roster=vector(r,team+t['players'],1000)
  def snap():
   result=[]
   for p in roster:
    if not pointer(p):continue
    row=player_read(r,p,team)
    if row is None:continue
    b=r.read(p,0x500);shifts=[s for s in l['person_block_shifts'] if u(b,l['uid']+s)==row['native_uid'] and fmdate(b[l['date_of_birth']+s:l['date_of_birth']+s+4])==row['date_of_birth']]
    if len(shifts)!=1:raise ValueError('AMBIGUOUS_LIVE_PERSON')
    rel=u(b,l['relations']+shifts[0],'Q')
    vals=decode_entries(b''.join(entries(r,rel+0x18,8,MAX_ENTRIES)),True) if pointer(rel) else None
    result.append(dict(nativeUniqueId=row['native_uid'],name=row['name'],birthDate=row['date_of_birth'],teamSlot=0,currentClubUid=uid,loanParentClubUid=None,isRequestedClubSenior=True,entries=vals,requestedClubCohesionRaw=current_value(vals,idx),currentClubCohesionRaw=current_value(vals,idx),status='VERIFIED_LIVE_LAYOUT' if vals is not None else 'RELATIONS_UNAVAILABLE'))
   return result
  rows=snap()
  if not rows or len(rows)!=len({v['nativeUniqueId'] for v in rows}) or rows!=snap() or w!=witness(r) or roster!=vector(r,team+t['players'],1000):raise ValueError('LIVE_STATE_CHANGED_OR_AMBIGUOUS')
  out=pack_summary(rows,uid,idx,w[0],'live player relation cohesion list')
  out['rosterSlots']=len(roster);out['readOnly']=True;return out

def summary(r):return {k:v for k,v in r.items() if k!='rows'}
def main(argv=None):
 p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group(required=True);g.add_argument('--save',type=Path);g.add_argument('--pid',type=int);p.add_argument('--club-uid',type=int,required=True);p.add_argument('--include-loans',action='store_true');p.add_argument('--details',action='store_true');a=p.parse_args(argv)
 if a.pid and a.include_loans:p.error('live scope is senior team only')
 r=read(a.save,a.club_uid,a.include_loans) if a.save else read_live(a.pid,a.club_uid)
 print(json.dumps(r if a.details else summary(r),ensure_ascii=True));return 0
if __name__=='__main__':raise SystemExit(main())
