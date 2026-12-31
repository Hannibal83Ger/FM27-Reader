"""Read FM27's saved personal tactical familiarity record.
Live layout reference: https://github.com/tozmoz/FMLibreEditor/blob/main/crates/fmlibre-core/src/familiarity.rs
Save serialisation is independently observed: counted shapes then six counted
option lists and a date. Exact values are stored, not the combined current UI.
"""
import argparse,json,struct,sys,collections
from pathlib import Path
from threading import RLock
BUILD='27.2.1+2536568'
VERSION='0.26.3'
MARKER=b'\x01\x02\x04'
MAX_RECORD=2_000_000
MAX_SHAPES=256
MAX_OPTIONS=64
LOCK=RLock()
PREVIOUS_SESSION_CODE_LABELS=('Passing Style','Build Up','Chance Creation','In Possession Shape','Line of Engagement','Pressing Intensity')
AREAS=('Line of Engagement','Pressing Intensity','Pressing Trap','Passing Style','Build Up','Chance Creation')
AREA_REFERENCE_SOURCE='FMLibreEditor tactical_areas.rs + MatchLens team-bit catalogue; not direct UI witness'
def parse(data,start):
 if start<0 or data[start:start+3]!=MARKER or start+7>len(data):raise ValueError('FAMILIARITY_MARKER')
 pos=start+3;n=struct.unpack_from('<I',data,pos)[0];pos+=4
 if n>MAX_SHAPES or pos+19*n>len(data):raise ValueError('FAMILIARITY_SHAPE_COUNT')
 shapes=[]
 for i in range(n):
  row=data[pos:pos+19]
  if row[0]!=5 or row[3]!=1:raise ValueError('FAMILIARITY_SHAPE_MARKER')
  tag=struct.unpack_from('<H',row,1)[0];value=struct.unpack_from('<I',row,15)[0]
  if value>10000:raise ValueError('FAMILIARITY_SHAPE_VALUE')
  key=bytes(row[1:3]+row[4:15])
  # Duplicate shape keys really occur; preserve every row and its stored order.
  shapes.append(dict(tagRaw=tag,formationRawHex=key.hex(),valueRaw=value,valuePercent=value/100))
  pos+=19
 areas=[]
 for i in range(6):
  if pos+4>len(data):raise ValueError('FAMILIARITY_OPTION_COUNT')
  n=struct.unpack_from('<I',data,pos)[0];pos+=4
  if n>MAX_OPTIONS or pos+5*n>len(data):raise ValueError('FAMILIARITY_OPTION_COUNT')
  options=[]
  for j in range(n):
   code,val=struct.unpack_from('<BI',data,pos);pos+=5
   if not 1<=code<=20 or val>10000:raise ValueError('FAMILIARITY_OPTION_VALUE')
   options.append(dict(optionRaw=code,valueRaw=val,valuePercent=val/100))
  areas.append(dict(areaRaw=i,areaReferenceLabel=AREAS[i],priorSessionCodeReferenceLabel=PREVIOUS_SESSION_CODE_LABELS[i],areaReferenceSource=AREA_REFERENCE_SOURCE,options=options))
 if pos+5>len(data):raise ValueError('FAMILIARITY_DATE')
 day,year=struct.unpack_from('<HH',data,pos)
 if not 1900<=year<=2100 or day&511>366:raise ValueError('FAMILIARITY_DATE')
 if not shapes and not any(a['options'] for a in areas):raise ValueError('FAMILIARITY_EMPTY_UNVERIFIED')
 return dict(shapes=shapes,areas=areas,recordDateWordRaw=day,recordDayOrdinalRaw=day&511,recordYearRaw=year,recordTrailingFlagRaw=data[pos+4],recordBytes=pos+5-start)
def decode(data):
 if not 0<len(data)<=MAX_RECORD:return None
 pos=-1;results=[]
 while (pos:=data.find(MARKER,pos+1))>=0:
  try:r=parse(data,pos)
  except (ValueError,struct.error):continue
  results.append(r)
  if len(results)>1:raise ValueError('FAMILIARITY_RECORD_AMBIGUOUS')
 return results[0] if results else None
def read(path,club_uid,include_loans=False):
 sys.path.insert(0,str(Path(__file__).resolve().parent/'vendor'));import fmsave
 from fmsave.readers import players as impl
 if fmsave.__version__!=VERSION:raise ValueError('UNTESTED_FMSAVE_VERSION')
 if type(club_uid)is not int or club_uid<=0:raise ValueError('EXPLICIT_CLUB_UID_REQUIRED')
 p=Path(path).resolve(strict=True)
 if p.suffix.casefold()!='.fm':raise ValueError('EXPECTED_SAVE')
 a=p.stat();rows=[]
 with LOCK, fmsave.open(p) as fm:
  if fm.info.game!='FM27' or fm.info.build!=BUILD:raise ValueError('UNTESTED_FAMILIARITY_BUILD')
  orig=impl.PlayerDecoder.decode
  def observe(self,data,offset,end,**kw):
   player,c=orig(self,data,offset,end,**kw)
   if player.club_uid==club_uid or (include_loans and player.loan_parent_club_uid==club_uid):
    if player.unique_id and player.name:
     stop=self.person_decoder.last_block_start
     record=None;status='UNAVAILABLE'
     if isinstance(stop,int) and 0<stop-offset<=MAX_RECORD and stop<=len(data):
      try:record=decode(bytes(data[offset:stop]));status='VERIFIED_SAVE_FRAMING' if record else 'UNAVAILABLE'
      except ValueError:status='AMBIGUOUS'
     rows.append(dict(nativeUniqueId=player.unique_id,name=player.name,birthDate=str(player.birth_date) if player.birth_date else None,teamSlot=player.team_slot,record=record,status=status))
   return player,c
  impl.PlayerDecoder.decode=observe
  try:fm.players()
  finally:impl.PlayerDecoder.decode=orig
  savedDate=str(fm.info.game_date)
 z=p.stat()
 if (a.st_size,a.st_mtime_ns,a.st_ino)!=(z.st_size,z.st_mtime_ns,z.st_ino):raise ValueError('SAVE_CHANGED')
 if not rows or len(rows)!=len({r['nativeUniqueId'] for r in rows}):raise ValueError('FAMILIARITY_SCOPE_EMPTY_OR_AMBIGUOUS')
 return dict(build=BUILD,savedDate=savedDate,scopePeople=len(rows),availablePeople=sum(r['record'] is not None for r in rows),statusCounts=dict(collections.Counter(r['status'] for r in rows)),optionValues=sum(len(a['options']) for r in rows if r['record'] for a in r['record']['areas']),shapeValues=sum(len(r['record']['shapes']) for r in rows if r['record']),source='save player record',currentCombinedUiFamiliarityVerified=False,rows=rows)
def summary(r):return {k:v for k,v in r.items() if k!='rows'}
def main(argv=None):
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('save',type=Path);p.add_argument('--club-uid',type=int,required=True);p.add_argument('--include-loans',action='store_true');p.add_argument('--details',action='store_true');a=p.parse_args(argv);r=read(a.save,a.club_uid,a.include_loans);print(json.dumps(r if a.details else summary(r),ensure_ascii=True));return 0
if __name__=='__main__':raise SystemExit(main())
