
"""LEO CareerLens proof of concept: read-only FM27 game process, exact documented build.

Original implementation based on published GPL-3.0-compatible layout facts:
https://github.com/tozmoz/FMLibreEditor/blob/main/profiles/fm27/gamepass-0.9.2701.0.toml
https://github.com/tozmoz/FMLibreEditor/blob/main/profiles/fm27/layout.toml
https://github.com/barak14/fm-editor/blob/main/docs/fm27/memory-layout.md
No copied editor code, no write methods, no scan of arbitrary address space, no injection.
Only current date, human-managed known club/team and bounded selected records.
"""
import argparse,ctypes as C,datetime as dt,json,os,struct,sys,time
from pathlib import Path
from contextlib import contextmanager
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
EXPECTED_EXE=None
PLUGIN=None
STAMP=0x6B1BD113;IMAGE=0x178F4000
DATE=0x54019E0;CLUBS=0x545EEB0;UI=0x545F8B8;TACTICS=0x5451C60;HUMAN=0x4AA8A6C
MAX_BYTES=2*1024*1024;MAX_SECONDS=10
ATTR={'crossing':0x15F,'dribbling':0x160,'finishing':0x161,'heading':0x162,'long_shots':0x163,'marking':0x164,'off_the_ball':0x165,'passing':0x166,'tackling':0x168,'vision':0x169,'anticipation':0x170,'decisions':0x171,'positioning':0x173,'first_touch':0x175,'technique':0x176,'teamwork':0x17B,'work_rate':0x17C,'acceleration':0x181,'strength':0x183,'stamina':0x184,'pace':0x185,'jumping_reach':0x186,'balance':0x189,'bravery':0x18A,'consistency':0x18B,'agility':0x18D,'important_matches':0x18E,'natural_fitness':0x191,'determination':0x192,'composure':0x193,'concentration':0x194}
class Blocked(RuntimeError):pass
CATALOG_DIR=None
# External phase-specific bit pairs, documented at https://github.com/tozmoz/FMLibreEditor/blob/main/docs/recon/fm27-tactics-and-value.md.
# Exact locally observed pairs override the candidate label; never infer unknown masks.
IP_BITS={ (1,21):'CB-IP',(2,22):'FB-IP',(3,22):'WB-IP',(4,21):'DM-IP',(5,22):'CM-IP',(6,22):'WM',(7,22):'W-IP',(9,23):'AM-IP',(10,23):'DLF',(11,23):'CFD-IP',(12,22):'BGK',(14,21):'ACB',(15,22):'DLP',(16,22):'BBM',(17,23):'AP',(18,23):'TF',(19,23):'P',(24,21):'BCB',(27,23):'IF',(29,21):'NCB',(31,23):'CHF',(32,23):'FR',(35,21):'HB',(38,23):'AWB',(40,23):'F9',(41,23):'SS',(43,22):'PW',(44,21):'IWB',(45,23):'WFD',(46,22):'BBP',(48,22):'WCM-IP',(49,22):'IW',(51,21):'WCB-IP',(52,21):'IFB',(53,21):'NGK',(54,23):'OCB',(55,22):'PWB-IP',(56,23):'CHM',(57,22):'MPM'}
OB_BITS={(1,23):'SK',(2,21):'LHK',(3,21):'CB-OOP',(4,21):'SCB',(5,21):'CCB',(6,21):'WCB-OOP',(7,21):'SWD',(8,21):'CWD',(9,21):'FB-OOP',(10,22):'PFB',(11,21):'HFB',(12,21):'WB-OOP',(13,22):'PWB-OOP',(14,21):'HWB',(15,21):'DM-OOP',(16,21):'DDM',(17,22):'PDM',(18,21):'SDM',(19,21):'WDM',(20,22):'CM-OOP',(27,23):'PCM',(28,21):'SCM',(29,22):'WCM-OOP',(30,22):'AM-OOP',(31,21):'TAM',(32,23):'OAM',(35,22):'WMF',(36,21):'TWM',(37,23):'OWM',(38,22):'W-OOP',(39,21):'TW',(40,23):'IOW',(41,23):'WOW',(42,22):'CFD-OOP',(43,21):'TCF',(44,23):'OCF',(45,23):'SCF'}
ROLE_MASKS={ph:{(1<<a)|(1<<b):key for (a,b),key in m.items()} for ph,m in [('ip',IP_BITS),('oop',OB_BITS)]}
LOCAL_ROLES={('ip',0x408000),('ip',0x200010),('oop',0x208000),('oop',0x210000)}
POS={1:('Torwart','gk'),4:('Rechtsverteidiger','dr'),8:('Linksverteidiger','dl'),16:('Innenverteidiger','dc'),32:('Flügelverteidiger (Seitenzuordnung offen)',None),64:('Flügelverteidiger (Seitenzuordnung offen)',None),128:('Defensives Mittelfeld','dm'),256:('Rechtes Mittelfeld','mr'),512:('Linkes Mittelfeld','ml'),1024:('Zentrales Mittelfeld','mc'),2048:('Rechtsaußen','amr'),4096:('Linksaußen','aml'),8192:('Offensives Mittelfeld zentral','amc'),16384:('Stürmer zentral','stc')}
def ui_projection(data):
 """UI labels are provenance-labelled, role/option drafts independent of FM writes."""
 t=data.get('tactics')
 if not isinstance(t,dict):return None
 roles=json.loads((CATALOG_DIR/'fm27-rollen.json').read_text('utf8'))['roles'];catalog=json.loads((CATALOG_DIR/'anweisungen-fm27.json').read_text('utf8'));lookup={(r['phase'],r['key']):r for r in roles}
 pair=t.get('slot_mapping_mb_to_ob');valid_pair=isinstance(pair,list) and len(pair)==11 and all(type(x)is int for x in pair) and set(pair)==set(range(11))
 ip=t.get('in_possession_raw');ob=t.get('out_of_possession_raw');lineup=data.get('lineup',[])
 if not isinstance(ip,list) or not isinstance(ob,list) or len(ip)!=11 or len(ob)!=11 or len(lineup)<11:return None
 def slot(v,phase):
  raw=int(v['role_mask'],16);mask=v['position_mask'];base=mask&0xffff;position,poskey=POS.get(base,('Unbekannte Position',None));key=ROLE_MASKS[phase].get(raw);ref=lookup.get((phase,key));
  status='LOCAL_CONTROLLED_ROLE_SAMPLE' if (phase,raw) in LOCAL_ROLES and ref else ('DOCUMENTED_REFERENCE_ONLY' if ref else 'UNKNOWN_ROLE_MASK')
  possible=[{'key':r['key'],'label':r['name_de']} for r in roles if r['phase']==phase and (poskey in r['positions'] or (poskey is None and base in (32,64) and any(x in r['positions'] for x in ('wbl','wbr'))))]
  return {'physical_slot':v['slot'],'position_mask_raw':mask,'position_de':position,'role_mask_raw':v['role_mask'],'role_key':key,'role_de':ref.get('name_de') if ref else None,'role_status':status,'role_options':possible,'individual_setting_count':v.get('instruction_vector_count'),'individual_status':'RAW_VECTOR_PRESENT_SEMANTICS_OPEN' if v.get('instruction_vector_count') is not None else 'UNAVAILABLE','individual_options':[{'group':g['group'],'title':g['title'],'choices':[{'id':c['id'],'title':c['title']} for c in g['choices']]} for g in catalog['groups'] if g['family']=='player' and g['phase']==phase]}
 slots=[]
 for i in range(11):
  ident=lineup[i];slots.append({'uid':ident.get('uid'),'name':ident.get('name_from_verified_save'),'mb_slot':i+1,'ob_slot':pair[i]+1 if valid_pair else None,'mb':slot(ip[i],'ip'),'ob':slot(ob[pair[i]],'oop') if valid_pair else None})
 # Team option catalogue is a menu, not a proof of memory bit semantics. The manually observed raw bit
 # changes are not a complete mapping to Lens's serialized instruction representation.
 team_groups=[{'group':g['group'],'phase':g['phase'],'title':g['title'],'active_label':None,'state':'RAM_LAYOUT_UNVERIFIED','choices':[{'id':c['id'],'title':c['title']} for c in g['choices']]} for g in catalog['groups'] if g['family']=='team']
 return {'schema':'leo.careerlens.ui.v1','status':'READ_ONLY_CANDIDATE','slots_by_mb_identity':slots,'unbound_ob_slots':[] if valid_pair else [slot(x,'oop') for x in ob],'team_groups':team_groups,'pairing_status':'FRESH_NATIVE_PERMUTATION' if valid_pair else 'UNKNOWN_NO_UID_ASSIGNMENT','team_instruction_status':'RAW_WORDS_ONLY; menu choices not decoded into active settings','game_date':data.get('game_date'),'no_ram_write':True,'limits':'Current prepared tactic candidate, not confirmation of screen draft; role reference labels except locally verified samples; individual instruction semantics open.'}
def vector_count(mem,address):
 try:
  a,b,c=struct.unpack('<QQQ',mem.read(address,24))
  if a==b==c==0:return 0
  if not validptr(a) or not validptr(b) or not validptr(c) or not a<=b<=c or (b-a)%24 or (c-a)%24 or c-a>24*80:return None
  return (b-a)//24
 except Blocked:return None

def u16(b,i=0):return struct.unpack_from('<H',b,i)[0]
def u32(b,i=0):return struct.unpack_from('<I',b,i)[0]
def u64(b,i=0):return struct.unpack_from('<Q',b,i)[0]
def s16(b,i=0):return struct.unpack_from('<h',b,i)[0]
def validptr(x):return type(x) is int and 0x10000<=x<0x0000800000000000
def date(raw):
 y=raw>>16;d=raw&0x1ff
 if not 1900<=y<=2200 or not 1<=d<=366:raise Blocked('Invalid date encoding')
 v=dt.date(y,1,1)+dt.timedelta(days=d-1)
 if v.year!=y:raise Blocked('Invalid leap day')
 return v.isoformat()
def pe(buf):
 if len(buf)<64 or buf[:2]!=b'MZ':raise Blocked('PE signature missing')
 i=u32(buf,0x3c)
 if i+88>len(buf) or buf[i:i+4]!=b'PE\0\0' or u16(buf,i+4)!=0x8664 or u16(buf,i+24)!=0x20b:raise Blocked('Unexpected PE format')
 return u32(buf,i+8),u32(buf,i+24+56)
def disk_gate():
 with PLUGIN.open('rb') as f:header=f.read(4096)
 ts,sz=pe(header)
 if (ts,sz)!=(STAMP,IMAGE):raise Blocked('Unsupported exact FM Game Pass build')
 return {'pe_timestamp':hex(ts),'image_size':hex(sz),'build':'27.2.1+2536568','profile':'0.9.2701.0'}
def pointers(mem,addr,maximum,minimum=1):
 a,b=struct.unpack('<QQ',mem.read(addr,16))
 if not validptr(a) or not validptr(b) or b<a or (b-a)%8 or not minimum<=(b-a)//8<=maximum:raise Blocked('Pointer vector bounds')
 n=(b-a)//8;return list(struct.unpack('<'+'Q'*n,mem.read(a,b-a))) if n else []
def ptr(mem,a):
 p=u64(mem.read(a,8))
 if not validptr(p):raise Blocked('Invalid pointer')
 return p
def find_team_tactics(mem,base,team_id):
 root=ptr(mem,base+TACTICS)
 try:managers=pointers(mem,root+0x20,16)
 except Blocked as e:raise Blocked('Tactics manager list: '+str(e))
 hits=[]
 for man in managers:
  head=ptr(mem,man);node=ptr(mem,head+8);seen=set()
  for _ in range(64):
   if node==head:break
   if node in seen:raise Blocked('Tree cycle')
   seen.add(node);buf=mem.read(node,0x30);key=u32(buf,0x20)
   if key==team_id:
    v=u64(buf,0x28)
    if not validptr(v):raise Blocked('Invalid tactics value')
    hits.append((v,node+0x28));break
   node=u64(buf,0 if team_id<key else 0x10)
   if not validptr(node):raise Blocked('Invalid tree child')
  else:raise Blocked('Tree depth bound')
 if len(hits)!=1:raise Blocked('No unique managed team tactics')
 return hits[0]

def team_snapshot(mem,base,prior):
 day=date(u32(mem.read(base+DATE,4)));ui=ptr(mem,base+UI);loads=u64(mem.read(ui+0x100,8))
 if day<prior['date']:raise Blocked('Loaded career date predates known snapshot')
 if loads>100000:raise Blocked('Invalid load count')
 club_id=prior['club_uid'];team_id=prior['team_id'];clubs=pointers(mem,base+CLUBS,50000,10)
 # Only read the UID field of club records; no names, finances, staff or personal records of other clubs.
 hit=[]
 for p in clubs:
  if not validptr(p):continue
  if u32(mem.read(p+0x0C,4))==club_id:hit.append(p)
 if len(hit)!=1:raise Blocked('Known club not unique')
 club=hit[0];team=ptr(mem,ptr(mem,club+0x18))
 if ptr(mem,team+0x30)!=club or u32(mem.read(team+0x08,4))!=team_id or mem.read(team+0x28,1)[0]!=0:raise Blocked('Club/team identity not validated')
 manager=ptr(mem,team+0x80)
 if ptr(mem,manager)!=base+HUMAN:raise Blocked('Known club not human-managed')
 known={int(k):v for k,v in prior['dossiers'].items()}
 # fmsave distinguishes stored record uid and native database UID. Bind both only when unambiguous.
 aliases={}
 for k,v in known.items():
  for alias in (k,v.get('native_uid')):
   if type(alias) is int and alias>0:aliases.setdefault(alias,set()).add(k)
 allptrs=pointers(mem,team+0x38,256,1);rows=[];person_map={};dob_hits=0;checks=0;attr_comps=0;attr_equal=0;skips=0;witness_mismatch=[];height_diff=0
 for a in allptrs:
  if not validptr(a):raise Blocked('Invalid team member pointer')
  if u64(mem.read(a+0x130,8))!=team:continue # contracted but playing elsewhere, not current roster
  baseid=mem.read(a+0x290,8);person,native_uid=u32(baseid),u32(baseid,4)
  matches=aliases.get(native_uid,set())
  if len(matches)!=1:skips+=1;continue
  uid=next(iter(matches)) # no guessed new player identity, no global player scan
  old=known[uid];b=date(u32(mem.read(a+0x310,4)));height=u16(mem.read(a+0x22e,2))
  if b!=old.get('birth_date') or not 100<=height<=230:
   witness_mismatch.append({'known_name':old['name'],'birth_match':b==old.get('birth_date'),'height_plausible':100<=height<=230});continue
  if old.get('height_cm') not in (None,0,height):height_diff+=1
  if person in person_map or not 0<person<0xffffffff:raise Blocked('Duplicate or invalid person id')
  person_map[person]=uid;dob_hits+=1
  ab=mem.read(a+0x150,0x45);raw=mem.read(a+0x258,0x15);ca=u16(raw,0x0c);pa=s16(raw,0x0e);cond=u16(raw,4);sharp=u16(raw,0);morale=raw[0x14]
  if not 1<=ca<=200 or not -100<=pa<=200 or not 0<=cond<=10000 or not 0<=sharp<=10000:raise Blocked('Player scalar bounds')
  attrs={}
  for k,o in ATTR.items():
   r=ab[o-0x150]
   if r>100:raise Blocked('Attribute raw bound')
   attrs[k]=(r+2)//5
   historic=old.get('attrs',{}).get(k)
   if type(historic) is int:attr_comps+=1;attr_equal+=attrs[k]==historic
  # Only emit derived requested fields; raw bytes never saved.
  rows.append({'uid':uid,'native_uid':native_uid,'name_from_verified_save':old['name'],'team_id':team_id,'birth_date':b,'height_cm':height,'ca':ca,'pa':pa,'condition_raw':cond,'match_sharpness_raw':sharp,'morale_raw':morale,'attributes':attrs,'positions_raw':list(ab[:15])})
 if dob_hits<5 or dob_hits<min(10,len(known)):raise Blocked('Insufficient known player witnesses: '+json.dumps({'verified':dob_hits,'unmapped':skips,'witness_mismatch':witness_mismatch[:5]}))
 tactic_status='OPEN';selection=[];tactics=None;selection_check=None
 try:
  candidates=find_team_tactics(mem,base,team_id)
  found=[]
  for candidate in candidates:
   try:
    vec=pointers(mem,candidate+0x1018,16,1);idx=struct.unpack('<b',mem.read(candidate+0x1030,1))[0]
    if 0<=idx<len(vec) and validptr(vec[idx]):found.append((candidate,vec,idx))
   except Blocked:pass
  if len(found)>1:raise Blocked('Ambiguous team tactic object')
  tt=found[0][0] if found else candidates[0]
  try:ts=pointers(mem,tt+0x1018,16,1)
  except Blocked as e:
   # Only bounded diagnostics of the two published profile layouts; never guess memory regions.
   diag={}
   for off in (0x1010,0x1018):
    a,b=struct.unpack('<QQ',mem.read(tt+off,16));diag[hex(off)]={'begin_valid':validptr(a),'end_valid':validptr(b),'count':(b-a)//8 if validptr(a) and validptr(b) and b>=a and not (b-a)%8 and b-a<100000 else None,'both_zero':a==b==0}
   raise Blocked('Team tactic list: '+json.dumps(diag))
  current=struct.unpack('<b',mem.read(tt+0x1030,1))[0]
  if not 0<=current<len(ts):raise Blocked('Active tactic index invalid')
  t=ts[current]
  if not validptr(t):raise Blocked('Tactic pointer invalid')
  slots=struct.unpack('<26I',mem.read(tt+0x1038,26*4))
  populated=[i for i in slots if i!=0xffffffff]
  if len(set(populated))!=len(populated) or not 7<=len(populated)<=26 or any(i not in person_map for i in populated):raise Blocked('Selection person list not fully mapped')
  selection=[{'slot':i+1,'uid':person_map.get(v),'name_from_verified_save':known.get(person_map.get(v),{}).get('name'),'starter':i<11} for i,v in enumerate(slots)]
  if sum(x['uid'] is not None for x in selection[:11])<7:raise Blocked('Not enough known starter identities')
  def roles(start):
   x=mem.read(t+start,0x48*11);return [{'slot':i+1,'position_mask':u32(x,i*0x48),'role_mask':hex(u64(x,i*0x48+0x40)),'instruction_vector_count':vector_count(mem,t+start+i*0x48+0x50) if i<10 else None} for i in range(11)]
  ip=roles(0x118);op=roles(0x438);words=struct.unpack('<QQ',mem.read(t+0xE0,16));pair=list(mem.read(t+0x79c,11));pair=pair if set(pair)==set(range(11)) else None
  tactics={'current_index':current,'in_possession_raw':ip,'out_of_possession_raw':op,'team_instruction_words_raw':[hex(x) for x in words],'slot_mapping_mb_to_ob':pair,'status':'CANDIDATE_RAW_ROLE_MASKS_NOT_UI_VERIFIED'}
  selection_check=(tt,tuple(slots),current,t,ip,op,words,pair)
  tactic_status='CANDIDATE_SELECTION_UID_BOUND_NEEDS_ABA'
 except Blocked as e:
  tactic_status='OPEN';selection=[];tactics=None;selection_check=None
  selection_reason=str(e)
 # Confirm loaded game, date, and selection remained stable throughout snapshot.
 if ptr(mem,base+UI)!=ui or u64(mem.read(ui+0x100,8))!=loads or date(u32(mem.read(base+DATE,4)))!=day or ptr(mem,team+0x30)!=club:raise Blocked('Career changed mid-read')
 if selection_check:
  tt,slots,current,t,ip,op,words,pair=selection_check
  if struct.unpack('<26I',mem.read(tt+0x1038,26*4))!=slots or struct.unpack('<b',mem.read(tt+0x1030,1))[0]!=current:raise Blocked('Selection changed mid-read; retry later')
  final_pair=list(mem.read(t+0x79c,11));final_pair=final_pair if set(final_pair)==set(range(11)) else None
  if roles(0x118)!=ip or roles(0x438)!=op or struct.unpack('<QQ',mem.read(t+0xE0,16))!=words or final_pair!=pair:raise Blocked('Tactic changed mid-read; retry later')
 return {'status':'READ_ONLY_CANDIDATE','source':'FM27 process, documented build profile','game_date':day,'club_uid':club_id,'team_id':team_id,'load_generation':loads,'historical_witness_date':prior['date'],'known_identity_witnesses':dob_hits,'witness_mismatches':witness_mismatch,'height_changes_or_mismatches':height_diff,'unknown_roster_pointers_skipped':skips,'attributes_vs_historical':{'compared':attr_comps,'same':attr_equal,'different_may_be_development':attr_comps-attr_equal},'players':rows,'lineup_status':tactic_status,'lineup_reason':locals().get('selection_reason'),'lineup':selection,'tactics':tactics,'unknown_queries':['fixtures','training','finances','match events outside Lens','unverified player instructions','new player names'],'limits':'Read-only candidate; role masks and menu timing not validated. Same date does not alone identify same revision.'}

# Exact Win32 target and query-only handle. These bindings are made only when explicitly running live.
MAX_PATH=260;D=C.c_uint32;P=C.c_void_p;Z=C.c_size_t;U16=C.c_wchar;I=C.c_int
class PROCESS(C.Structure):
 _fields_=[('size',D),('usage',D),('pid',D),('heap',Z),('module',D),('threads',D),('parent',D),('priority',C.c_long),('flags',D),('exe',U16*MAX_PATH)]
class MODULE(C.Structure):
 _fields_=[('size',D),('module_id',D),('pid',D),('usage',D),('processusage',D),('base',P),('image_size',D),('module',P),('name',U16*256),('path',U16*MAX_PATH)]
class Memory:
 def __init__(self,k,h):
  self.k=k;self.h=h;self.begin=time.monotonic();self.bytes=0;self.calls=0
 def read(self,a,n):
  if not validptr(a) or not 1<=n<=400000 or a+n>=0x0000800000000000 or self.bytes+n>MAX_BYTES or time.monotonic()-self.begin>MAX_SECONDS:raise Blocked('Read budget/address/STOP')
  buf=C.create_string_buffer(n);got=Z()
  if not self.k.ReadProcessMemory(self.h,P(a),buf,n,C.byref(got)) or got.value!=n:raise Blocked('Readable range verification failed')
  self.bytes+=n;self.calls+=1;return buf.raw
@contextmanager
def process():
 raise Blocked('Public source preview has no verified live host binding')
 if os.name!='nt':raise Blocked('Windows only')
 k=C.WinDLL('kernel32',use_last_error=True)
 def f(n,args,ret):
  x=getattr(k,n);x.argtypes=args;x.restype=ret;return x
 snap=f('CreateToolhelp32Snapshot',[D,D],P);close=f('CloseHandle',[P],I)
 first=f('Process32FirstW',[P,C.POINTER(PROCESS)],I);nxt=f('Process32NextW',[P,C.POINTER(PROCESS)],I)
 mfirst=f('Module32FirstW',[P,C.POINTER(MODULE)],I);mnxt=f('Module32NextW',[P,C.POINTER(MODULE)],I)
 op=f('OpenProcess',[D,I,D],P);name=f('QueryFullProcessImageNameW',[P,D,C.POINTER(U16),C.POINTER(D)],I)
 f('ReadProcessMemory',[P,P,P,Z,C.POINTER(Z)],I)
 INVALID=C.c_void_p(-1).value
 s=snap(2,0)
 if not s or s==INVALID:raise Blocked('Cannot enumerate exact FM process')
 ids=[]
 try:
  a=PROCESS();a.size=C.sizeof(a);ok=first(s,C.byref(a))
  while ok:
   if a.exe.casefold()=='fm.exe':ids.append(a.pid)
   ok=nxt(s,C.byref(a))
 finally:close(s)
 if len(ids)!=1:raise Blocked('Exactly one FM process required')
 h=op(0x0400|0x0010,False,ids[0])
 if not h:raise Blocked('Read-only FM process handle denied; no bypass')
 try:
  b=C.create_unicode_buffer(32768);n=D(len(b))
  if not name(h,0,b,C.byref(n)) or Path(b.value).resolve()!=EXPECTED_EXE.resolve():raise Blocked('FM path mismatch')
  s=snap(0x8|0x10,ids[0])
  if not s or s==INVALID:raise Blocked('Cannot find exact FM module')
  hits=[]
  try:
   a=MODULE();a.size=C.sizeof(a);ok=mfirst(s,C.byref(a))
   while ok:
    if a.name.casefold()=='game_plugin.dll' and Path(a.path).resolve()==PLUGIN.resolve():hits.append((a.base,a.image_size))
    ok=mnxt(s,C.byref(a))
  finally:close(s)
  if len(hits)!=1:raise Blocked('Exact plugin module not mapped')
  base,size=hits[0];mem=Memory(k,h)
  if size!=IMAGE or pe(mem.read(base,4096))!=(STAMP,IMAGE):raise Blocked('Live PE mismatch')
  yield mem,base
 finally:close(h)
def lens_status():
 # Use the installed read-only MatchLens endpoint, never duplicate hooks or edit that plugin.
 import http.client
 c=http.client.HTTPConnection('127.0.0.1',16726,timeout=1.3)
 try:
  c.request('GET','/api/match/status',headers={'Accept':'application/json','Connection':'close'})
  r=c.getresponse()
  if r.status!=200:raise Blocked('Lens phase unknown')
  b=r.read(65537)
  if len(b)>65536:raise Blocked('Lens response too large')
  d=json.loads(b);phase=d.get('status')
  if phase not in ('ended','idle','none','waiting','inactive','not_started'):raise Blocked('FM may be playing; no RAM probe')
  return {'status':phase,'last_match':d.get('matchId')}
 except (OSError,ValueError) as e:raise Blocked('Lens phase not verified') from None
 finally:c.close()
def selftest():
 assert date(0x07EA1AC2)=='2026-07-13'
 try:date(0x07EA01ff);raise AssertionError
 except Blocked:pass
 try:pe(b'x'*4096);raise AssertionError
 except Blocked:pass
 class Fake:
  def read(self,a,n):
   if a==0x10000:return struct.pack('<QQ',0x20000,0x20010)
   if a==0x20000:return struct.pack('<QQ',0x30000,0x40000)
   raise AssertionError
 assert pointers(Fake(),0x10000,2)==[0x30000,0x40000]
 try:pointers(Fake(),0x10000,1);raise AssertionError
 except Blocked:pass
 if PLUGIN is not None:assert disk_gate()['build']=='27.2.1+2536568'
 print(json.dumps({'status':'PASS','actual_fm_memory_touched':False,'profile':disk_gate() if PLUGIN else None}))
def main():
 a=argparse.ArgumentParser(description=__doc__);a.add_argument('--game-exe',type=Path);a.add_argument('--selftest',action='store_true');a=a.parse_args()
 global EXPECTED_EXE,PLUGIN
 if a.game_exe:
  EXPECTED_EXE=a.game_exe;PLUGIN=EXPECTED_EXE.parent/'fm_Data'/'Plugins'/'x86_64'/'game_plugin.dll'
 if a.selftest:
  selftest();return
 print(json.dumps({'status':'PREVIEW_ONLY_PUBLIC_PROTOTYPE','profile':disk_gate() if PLUGIN else None,'no_memory_access':True,'live_host_binding':'NOT_INCLUDED'}))
if __name__=='__main__':
 try:main()
 except (Blocked,OSError,ValueError) as e:print(json.dumps({'status':'OPEN','reason':str(e),'no_write_access':True}));sys.exit(2)
