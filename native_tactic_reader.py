"""Read native user-owned FM tactic exports (cat. schema 0x42/0x44) and
compare captured configurations. No game/save writes; no inferred active filename.
"""
import argparse,hashlib,json,struct,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from native_attribute_template import crypt,inflate,WRAPPER
from fmf_directory import parse_directory

def check(ok):
 if not ok:raise ValueError("Unsupported or inconsistent native tactic")

def ud(b,p):return struct.unpack_from('<I',b,p)[0]
def uq(b,p):return struct.unpack_from('<Q',b,p)[0]

def decode_tactic(b):
 check(64<len(b)<=262144 and b[2:6]==b'cat.' and b[9] in (0x42,0x44));schema=b[9];extra=1 if schema==0x42 else 0;tag=bytes((schema,0,2));marker=bytes((1 if extra else 2,2,2))
 n=ud(b,16);check(0<n<=512 and 20+n+35<len(b));name=b[20:20+n].decode('utf8');a=20+n+12;setup=b[a:a+6];check(len(setup)==6 and 1<=setup[2]<=7);team=b[a+6:a+18];style_n=ud(b,a+19);check(style_n<=8192 and a+23+style_n+4<len(b));style=b[a+23:a+23+style_n].decode('utf8');pos=a+23+style_n+4;phases=[[],[]];mapping=[]
 for i in range(22):
  check(pos+26+extra<=len(b) and b[pos:pos+3]==tag);mask=ud(b,pos+3);check(mask>0);n=ud(b,pos+10+extra);check(0<=n<=64);end=pos+26+extra+24*n;check(end<=len(b));seg=b[pos:end];role=uq(seg,len(seg)-8);check(role>0);rows=[];keys=set()
  for j in range(n):
   t=14+extra+j*24;key=uq(seg,t);check(key not in keys and seg[t+8:t+11]==marker);keys.add(key);bits=uq(seg,t+11);m=seg[t+19:t+24];check(len(m)==5);rows.append(dict(roleKey=hex(key),bits=hex(bits),markingRawHex=m.hex(),markPlayerCandidate=int.from_bytes(m[:1],'little',signed=True),markPositionCandidate=int.from_bytes(m[1:],'little')))
  phases[i%2].append(dict(positionMask=mask,roleDuty=hex(role),roleInstructions=rows,headerRawHex=seg[:14+extra].hex(),trailerRawHex=seg[-12:-8].hex()));pos=end
  if i%2:check(pos<len(b));mapping.append(b[pos]);pos+=1
 check(sorted(mapping)==list(range(11)) and all(len({r['positionMask'] for r in p})==11 for p in phases));tail=b[pos:];check(len(tail)>0)
 return dict(schema=hex(schema),name=name,style=style,mentality=setup[2],setupHex=setup.hex(),instructionsHex=team.hex(),phaseMappingHex=bytes(mapping).hex(),inPossession=phases[0],outOfPossession=phases[1],trailerBytes=len(tail),trailerSha256=hashlib.sha256(tail).hexdigest(),trailerDecoded=False,markingSemantics='candidate unless match archive corroborates; raw bytes retained')

def read_tactic(path,details=False):
 path=Path(path);check(path.suffix.casefold()=='.fmf');before=path.stat();check(before.st_size<=16*1024*1024);data=path.read_bytes();after=path.stat();check((before.st_size,before.st_mtime_ns)==(after.st_size,after.st_mtime_ns));d=parse_directory(data,allow_leading_unreferenced=True);rows=[v for k,v in d['members'].items() if k.endswith('.tac')];check(len(rows)==1);r=rows[0];start=26+r['relative_offset'];value=data[start:start+r['stored_bytes']];check(40<len(value)<=262144 and value[:8]==WRAPPER and 0<r['declared_bytes']<=262144);body=inflate(crypt([value])[0],r['declared_bytes']);f=decode_tactic(body)
 out=dict(name=f['name'],archiveTitle=d['archive_title'],sha256=d['sha256'],schema=f['schema'],mentality=f['mentality'],slotCount=22,instructionRows=sum(len(s['roleInstructions']) for phase in ('inPossession','outOfPossession') for s in f[phase]),phaseMapping=f['phaseMappingHex'],trailerDecoded=False,leadingUnreferencedBytes=d['leading_unreferenced_bytes'])
 if details:out.update(f)
 return out

def raw_instructions_native(slot):
 # The stored 5-byte marking payload is retained. The candidate split is checked
 # only against a captured configuration; unknown nondefault fields are not promoted.
 return {int(r['roleKey'],16):(int(r['bits'],16),r['markPositionCandidate'],r['markPlayerCandidate']) for r in slot['roleInstructions']}
def raw_instructions_capture(slot):
 if slot.get('roleInstructions') is None:return None
 rows={int(r['roleKey'],16):(int(r['bits'],16),r['markPosition'],r['markPlayer']) for r in slot['roleInstructions']};check(len(rows)==len(slot['roleInstructions']));return rows

def compare_config(t,c):
 check(c is not None and all(len(c[k])==11 for k in ('inPossession','outOfPossession')));v=bytes.fromhex(c['instructionsHex']);n=bytes.fromhex(t['instructionsHex']);team=(len(v)==16 and len(n)==12 and v[:12]==n and v[12:]==bytes(4));result=dict(mentality=t['mentality']==c['mentality'],teamInstructions=team,phaseMapping=t['phaseMappingHex']==c['phaseMappingHex'],positionMatches=0,roleMatches=0,instructionMatches=0,unavailableInstructionSlots=0,nondefaultMarkingSlots=0)
 for phase in ('inPossession','outOfPossession'):
  for a,b in zip(t[phase],c[phase],strict=True):
   if b is None:continue
   position=a['positionMask']==b['positionMask'];result['positionMatches']+=position;result['roleMatches']+=position and int(a['roleDuty'],16)==int(b['roleDuty'],16)
   ar=raw_instructions_native(a);br=raw_instructions_capture(b)
   if br is None:result['unavailableInstructionSlots']+=1
   if any(x[1:]!=(0,-1) for x in ar.values()):result['nondefaultMarkingSlots']+=1
   result['instructionMatches']+=position and br is not None and ar==br
 result['exactCapturedConfiguration']=all(result[k] for k in ('mentality','teamInstructions','phaseMapping')) and all(result[k]==22 for k in ('positionMatches','roleMatches','instructionMatches')) and not result['nondefaultMarkingSlots']
 return result

def compare_archive(archive,club_uid,templates,mode='processing'):
 from fmlens_archive import read_capture
 a=read_capture(archive);side=[k for k in ('home','away') if a['teams'][k].get('clubUid')==club_uid];check(len(side)==1);observations=a['tactics'];check(bool(observations));candidate=observations[0][side[0]].get(mode);check(candidate is not None);results=[];errors=[]
 for p in templates:
  try:
   t=read_tactic(p,True);results.append(dict(name=t['name'],sha256=t['sha256'],**compare_config(t,candidate)))
  except (ValueError,OSError,struct.error,UnicodeError,IndexError) as e:errors.append(dict(filename=Path(p).name,error=type(e).__name__))
 exact=[r for r in results if r['exactCapturedConfiguration']];return dict(status='UNIQUE_EQUAL_CAPTURED_CONFIGURATION' if len(exact)==1 else 'AMBIGUOUS_EQUAL_CONFIGURATIONS' if len(exact)>1 else 'NO_EQUAL_CAPTURED_CONFIGURATION',mode=mode,observedTick=observations[0]['observedTick'],exact=exact,results=results,unsupported=errors,limitation='Configuration equality among supplied files, not proof of filename, active save slot, or career binding. Nondefault marking remains candidate.')

def main(argv=None):
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('template',nargs='+',type=Path);p.add_argument('--details',action='store_true');p.add_argument('--archive',type=Path);p.add_argument('--club-uid',type=int);p.add_argument('--mode',choices=('processing','command'),default='processing');a=p.parse_args(argv);out=compare_archive(a.archive,a.club_uid,a.template,a.mode) if a.archive else [read_tactic(x,a.details) for x in a.template];print(json.dumps(out,ensure_ascii=False));return 0
if __name__=='__main__':raise SystemExit(main())
