from __future__ import annotations
import contextlib, argparse, ctypes as C, datetime as dt, hashlib, json, os, pathlib, sqlite3, struct, sys, tomllib, unicodedata
from ctypes import wintypes as W
BASE=pathlib.Path(__file__).resolve().parent
PIN="eaa444bee864abdc74d91353fead6805162dad33"
PROFILE=tomllib.loads((BASE/"profiles/gamepass-0.9.2701.0.toml").read_text(encoding="utf-8"))
LAYOUT=tomllib.loads((BASE/"profiles/layout.toml").read_text(encoding="utf-8"))
TEST="TEST / COMMUNITY"; BELEGT="BELEGT"; MISSING="NICHT VERFÜGBAR"
class ReaderError(Exception): pass
def u(b,o=0,fmt="I"): return struct.unpack_from("<"+fmt,b,o)[0]
def pointer(p): return isinstance(p,int) and 0x10000<=p<0x800000000000 and p%8==0
def fmdate(b):
    days,year=struct.unpack_from("<HH",b); days&=511
    if not 1900<year<9999 or not 1<=days<=366:return None
    d=dt.date(year,1,1)+dt.timedelta(days=days-1)
    return d.isoformat() if d.year==year else None
def norm(s):return unicodedata.normalize("NFC",s or "").casefold().strip()
def field(value, status=TEST, source="FMLibreEditor profile/layout "+PIN[:12], **kwargs):
    return {"value":value,"status":status if value is not None else MISSING,"source":source,**kwargs}
class Module(C.Structure):
    _fields_=[("dwSize",W.DWORD),("th32ModuleID",W.DWORD),("th32ProcessID",W.DWORD),("GlblcntUsage",W.DWORD),("ProccntUsage",W.DWORD),("modBaseAddr",C.c_void_p),("modBaseSize",W.DWORD),("hModule",C.c_void_p),("szModule",W.WCHAR*256),("szExePath",W.WCHAR*260)]
class WindowsReader:
    # Deliberately only PROCESS_VM_READ | PROCESS_QUERY_INFORMATION; no write, inject, suspend or remote execution.
    def __init__(self,pid):
        if os.name!="nt" or C.sizeof(C.c_void_p)!=8:raise ReaderError("WINDOWS_X64_REQUIRED")
        self.k=C.WinDLL("kernel32",use_last_error=True)
        for f,args,res in [
            ("OpenProcess",[W.DWORD,W.BOOL,W.DWORD],W.HANDLE),
            ("ReadProcessMemory",[W.HANDLE,C.c_void_p,C.c_void_p,C.c_size_t,C.POINTER(C.c_size_t)],W.BOOL),
            ("CloseHandle",[W.HANDLE],W.BOOL),
            ("CreateToolhelp32Snapshot",[W.DWORD,W.DWORD],W.HANDLE),
            ("Module32FirstW",[W.HANDLE,C.POINTER(Module)],W.BOOL),
            ("Module32NextW",[W.HANDLE,C.POINTER(Module)],W.BOOL)]:
            fn=getattr(self.k,f);fn.argtypes=args;fn.restype=res
        self.h=None
        snap=self.k.CreateToolhelp32Snapshot(8|16,pid)
        if not snap or snap==C.c_void_p(-1).value:raise ReaderError("MODULE_ENUMERATION_DENIED")
        try:
            m=Module();m.dwSize=C.sizeof(m);ok=self.k.Module32FirstW(snap,C.byref(m));mods={}
            while ok:
                mods[m.szModule.lower()]=(int(m.modBaseAddr or 0),int(m.modBaseSize),m.szExePath)
                ok=self.k.Module32NextW(snap,C.byref(m))
        finally:self.k.CloseHandle(snap)
        if "fm.exe" not in mods or "game_plugin.dll" not in mods:raise ReaderError("NOT_FM27_PROCESS")
        self.base,size,self.path=mods["game_plugin.dll"]
        self.h=self.k.OpenProcess(0x0010|0x0400,False,pid)
        if not self.h:raise ReaderError("READ_ACCESS_DENIED")
        try:
            disk=pe_meta(pathlib.Path(self.path).open("rb"))
            live_head=self.read(self.base,4096);mem=pe_meta_bytes(live_head)
            expect=(PROFILE["plugin"]["link_timestamp"],PROFILE["plugin"]["size_of_image"])
            if disk!=expect or mem!=expect or size!=expect[1]:raise ReaderError("UNSUPPORTED_BUILD")
        except Exception:
            self.close();raise
        self.read_count=0
    def close(self):
        if self.h:self.k.CloseHandle(self.h);self.h=None
    def __enter__(self):return self
    def __exit__(self,*_):self.close()
    def read(self,p,n):
        if not isinstance(p,int) or p<0x10000 or p+n>=0x800000000000 or not 0<n<=8_000_000:raise ReaderError("INVALID_READ_BOUND")
        b=C.create_string_buffer(n);got=C.c_size_t()
        if not self.k.ReadProcessMemory(self.h,C.c_void_p(p),b,n,C.byref(got)) or got.value!=n:raise ReaderError("UNREADABLE")
        return b.raw
def pe_meta_bytes(h):
    if h[:2]!=b"MZ":raise ReaderError("INVALID_PE")
    o=u(h,60)
    if o>len(h)-88 or h[o:o+4]!=b"PE\0\0" or u(h,o+4,"H")!=0x8664:raise ReaderError("INVALID_PE")
    return u(h,o+8),u(h,o+24+56)
def pe_meta(f):
    with f:return pe_meta_bytes(f.read(4096))
def read_u(r,p,fmt="Q"):return u(r.read(p,struct.calcsize("<"+fmt)),0,fmt)
def ptr_at(r,p):return read_u(r,p)
def vector(r,p,max_count,empty=False):
    a,b=struct.unpack("<QQ",r.read(p,16))
    if empty and a==b:return []
    if not pointer(a) or b<a or (b-a)%8 or (b-a)//8>max_count or b==a:raise ReaderError("INVALID_VECTOR")
    return list(struct.unpack("<"+"Q"*((b-a)//8),r.read(a,b-a)))
def fmtext(r,p):
    if not isinstance(p,int) or not 0x10000<=p<0x800000000000:return None
    try:
        n=read_u(r,p,"I")
        if not 1<=n<=1024:return None
        text=r.read(p+4,n).decode("utf-8")
        return text if any(c.isalpha() for c in text) and not any(ord(c)<32 for c in text) else None
    except (ReaderError,UnicodeError):return None
def name_entry(r,p):
    try:return fmtext(r,ptr_at(r,p)) if pointer(p) else None
    except ReaderError:return None
def club_find(r,name,native_uid=None):
    c=LAYOUT["club"]; matches=[]; scanned=0
    for p in vector(r,r.base+PROFILE["arrays"]["clubs"],150000):
        if not pointer(p):continue
        try:
            b=r.read(p,0xd0);uid=u(b,c["uid"]);scanned+=1
            if native_uid is not None and uid!=native_uid:continue
            if b[c["women"]]!=0:continue
            names=[fmtext(r,u(b,c[k],"Q")) for k in ("name","short_name")]
            if name and norm(name) not in map(norm,names):continue
            if not uid or not names[0]:continue
            matches.append((p,uid,names[0]))
        except ReaderError:continue
    if len(matches)!=1:raise ReaderError("CLUB_NOT_UNIQUE_OR_NOT_FOUND: "+str(len(matches)))
    return matches[0],scanned
def entries(r,p,size,max_count=64):
    a,b=struct.unpack("<QQ",r.read(p,16))
    if a==b:return []
    if not pointer(a) or b<a or (b-a)%size or (b-a)//size>max_count:raise ReaderError("INVALID_ENTRY_LIST")
    raw=r.read(a,b-a)
    return [raw[i:i+size] for i in range(0,len(raw),size)]
def familiarity_read(r,p):
    l=LAYOUT["familiarity"]
    try:
        record=ptr_at(r,p+l["record"])
        if not pointer(record):return None
        areas=[]
        for i in range(6):
            header=record+i*l["area_step"]
            if read_u(r,header+l["area_index"],"B")!=i:return None
            opts=[]
            for e in entries(r,header,4):
                packed=int.from_bytes(e[:3],"little"); code=(packed>>14)&63
                val=u(e,0,"H")&0x3fff
                if not 1<=code<=20 or val>10000:return None
                opts.append({"option_raw":code,"value_percent":val/100})
            areas.append({"index":i,"options":opts})
        shapes=[]
        for e in entries(r,record+l["shapes"],16):
            val=u(e,14,"H")
            if val>10000:return None
            shapes.append({"formation_raw":list(e[:13]),"value_percent":val/100})
        return {"areas":areas,"shapes":shapes,"status":TEST,"source":"FMLibreEditor familiarity.rs, not current tactical effectiveness UI"}
    except ReaderError:return None

# Community mappings are deliberately keyed by both bits, not by approximate role.
# FMLibreEditor docs/recon/fm27-tactics-and-value.md, Steam/Mac and a partial older Game Pass witness.
ROLES={
"in_possession":{(0,21):"GK",(1,21):"CB",(2,22):"FB",(3,22):"WB",(4,21):"DM",(5,22):"CM",(7,22):"W",(9,23):"AM",(10,23):"DLF",(11,23):"CFD",(12,22):"BGK",(14,21):"ACB",(16,22):"BBM",(17,23):"AP",(19,23):"P",(24,21):"BCB",(27,23):"IF",(29,21):"NCB",(35,21):"HB",(38,23):"AWB",(43,22):"PW",(44,21):"IWB",(45,23):"WFD",(46,22):"BBP",(48,22):"WCM",(52,21):"IFB",(53,21):"NGK",(54,23):"OCB",(55,22):"PWB",(56,23):"CHM"},
"out_of_possession":{(0,22):"GK",(1,23):"SK",(2,21):"LHK",(3,21):"CB",(4,21):"SCB",(5,21):"CCB",(6,21):"WCB",(9,21):"FB",(10,22):"PFB",(11,21):"HFB",(12,21):"WB",(14,21):"HWB",(15,21):"DM",(16,21):"DDM",(17,22):"PDM",(20,22):"CM",(27,23):"PCM",(28,21):"SCM",(32,23):"OAM",(35,22):"WM",(38,22):"W",(39,21):"TW",(40,23):"IOW",(42,22):"CFD",(43,21):"TCF",(44,23):"OCF"}}
POS={0:"TW",2:"RV",3:"LV",4:"IV",7:"DM",8:"RM",9:"LM",10:"ZM",11:"RA",12:"LA",13:"OM",14:"ST"}
def candidates(phase,position,role):
    bits=[i for i in range(64) if role>>i&1]
    group=[i for i in bits if i in (21,22,23)]
    own=[i for i in bits if i not in (21,22,23)]
    role_name=ROLES[phase].get((own[0],group[0])) if len(group)==len(own)==1 else None
    pb=[i for i in range(32) if position>>i&1 and i not in (20,21)]
    pos=POS.get(pb[0]) if len(pb)==1 else None
    return {"role_code_candidate":field(role_name),"position_candidate":field(pos,source="LEO save role mapping; memory representation not yet UI verified"),"position_bits":pb,"column_bits":[i for i in (20,21) if position>>i&1]}
def player_read(r,p,team):
    l=LAYOUT["player"]; person=l["person_block"]
    try:b=r.read(p,0x500)
    except ReaderError:return None
    if team is not None and u(b,l["team"],"Q")!=team:return None  # players contracted to this team but loaned elsewhere omitted
    candidates=[]
    for shift in l["person_block_shifts"]:
        def at(k):
            off=l[k];return off+(shift if off>=person else 0)
        uid=u(b,at("uid"));rawbirth=b[at("date_of_birth"):at("date_of_birth")+4];birth=fmdate(rawbirth)
        if not uid or not birth:continue
        full=fmtext(r,u(b,at("full_name"),"Q"))
        first=name_entry(r,u(b,at("first_name"),"Q"));last=name_entry(r,u(b,at("last_name"),"Q"))
        common=name_entry(r,u(b,at("common_name"),"Q"))
        short=common or " ".join(x for x in (first,last) if x) or full
        if not short or (not full and not (first and last)):continue
        person_id=u(b,LAYOUT["selection"]["player_person"]+shift)
        ca=u(b,l["current_ability"],"H");pa=u(b,l["potential_ability"],"h")
        if not 0<ca<=200 or not -100<=pa<=200:continue
        raw={k:b[o] for k,o in l["attributes"].items()}
        if any(v>100 for v in raw.values()):continue
        attrs={k:(v+2)//5 if v else None for k,v in raw.items()}
        pos=list(b[l["positions"]:l["positions"]+15])
        if max(pos,default=0)>20:continue
        condition=u(b,l["condition"],"H");sharp=u(b,l["match_sharpness"],"H");morale=b[l["morale"]]
        contract=None
        cp=u(b,at("contract"),"Q")
        if pointer(cp):
            try:
                lc=LAYOUT["contract"];cb=r.read(cp,lc["size"])
                owner=u(cb,lc["owner"],"Q")
                if owner==p+person+shift:
                    wage=u(cb,lc["wage"],"i")
                    contract={"wage_gbp_week":wage if wage>=0 else None,"expires":fmdate(cb[lc["expires"]:lc["expires"]+4]),"listing_raw":cb[lc["listing"]]}
            except ReaderError:pass
        candidates.append({"native_uid":uid,"native_person_id":person_id,"name":short,"full_name":full,"date_of_birth":birth,"attributes":attrs,"raw_attributes":raw,"position_ratings":pos,"CA":ca,"PA":pa if pa>0 else None,"PA_raw":pa,"condition_percent":condition/100 if condition<=10000 else None,"sharpness_percent":sharp/100 if sharp<=10000 else None,"morale_raw":morale if 1<=morale<=20 else None,"newgen_candidate":bool(b[at("made_by_game")]&8),"value_gbp":u(b,l["transfer_value"],"i"),"contract":contract,"tactical_familiarity_candidate":familiarity_read(r,p),"status":TEST})
    return candidates[0] if len(candidates)==1 else None
def slot_block(data):
    l=LAYOUT["tactic"]; pairs=list(data[l["pairing"]:l["pairing"]+11])
    if len(pairs)!=11:return None
    # Pairing interpretation was checked on Steam, not Game Pass; never infer or normalize.
    slots=[]
    for phase in ("in_possession","out_of_possession"):
        arr=[]
        for i in range(11):
            o=l[phase]+i*l["slot_size"]
            position=u(data,o+l["position"]);role=u(data,o+l["role"],"Q")
            arr.append({"slot":i,"position_mask":position,"role_mask":role,"status":TEST,**candidates(phase,position,role)})
        slots.append(arr)
    return {"in_possession":slots[0],"out_of_possession":slots[1],"pairing_raw":pairs,"pairing_permutation_0_10":sorted(pairs)==list(range(11)),"team_instruction_words":[u(data,LAYOUT["tactics"]["instructions"],"Q"),u(data,LAYOUT["tactics"]["instructions"]+8,"Q")],"style_raw":u(data,l["style"]),"status":TEST}
def tactic_snap(r,team_id,roster):
    l=LAYOUT["tactics"]|PROFILE["layout"]["tactics"]; root=ptr_at(r,r.base+PROFILE["tactics_manager"])
    if not pointer(root):return None
    matches=[]
    for manager in vector(r,root+l["managers"],64,empty=True):
        if not pointer(manager):continue
        head=ptr_at(r,manager+l["teams"])
        if not pointer(head):continue
        node=ptr_at(r,head+8);seen=set()
        for _ in range(128):
            if node==head or not pointer(node) or node in seen:break
            seen.add(node);key=read_u(r,node+l["key"],"I")
            if key==team_id:
                v=node+l["value"];blocks=vector(r,v+l["tactics"],8,empty=True)
                cur=read_u(r,v+l["current"],"b")
                if not 0<=cur<len(blocks):break
                ids=struct.unpack("<26I",r.read(v+l["tactics"]-LAYOUT["selection"]["list"]+LAYOUT["selection"]["slots"],104))
                by_person={row["native_person_id"]:row["native_uid"] for row in roster if row["native_person_id"]}
                rows=[{"slot":i,"native_person_id":None if id==0xffffffff else id,"native_uid":by_person.get(id),"status":TEST if id in by_person else MISSING} for i,id in enumerate(ids)]
                decoded=[]
                for i,p in enumerate(blocks):
                    if not pointer(p):raise ReaderError("INVALID_TACTIC_POINTER")
                    d=slot_block(r.read(p,0x7d0));d["index"]=i;decoded.append(d)
                matches.append({"active_index_candidate":cur,"slots":rows,"tactics":decoded,"status":TEST})
                break
            node=ptr_at(r,node+(0x10 if key<team_id else 0))
    return matches[0] if len(matches)==1 else None
def witness(r):
    date=fmdate(r.read(r.base+PROFILE["current_date"],4))
    if not date:raise ReaderError("SAVE_NOT_LOADED")
    ui=ptr_at(r,r.base+PROFILE["game_ui"])
    if not pointer(ui):raise ReaderError("NO_GAME_UI")
    loads=read_u(r,ui+LAYOUT["game"]["loads"])
    if not 0<loads<1000000:raise ReaderError("NO_VALID_LOAD")
    heads=[r.read(r.base+PROFILE["arrays"][k],16).hex() for k in ("players","staff","clubs")]
    return date,loads,heads
def load_save(db):
    if not db:return None
    with contextlib.closing(sqlite3.connect(pathlib.Path(db).resolve().as_uri()+"?mode=ro",uri=True)) as con:
        row=con.execute("SELECT payload FROM snapshots ORDER BY id DESC LIMIT 1").fetchone()
    return json.loads(row[0]) if row else None
def crosscheck(save,live):
    if not save:return {"status":MISSING,"reason":"no saved comparison"}
    saved=save["stored_selection"]
    known={x["player_uid"]:x["player_name"] for x in saved.get("starters",[])+saved.get("substitutes",[]) if x.get("player_uid") and x.get("player_name")}
    found={x["native_uid"]:x for x in live["players"]}
    same=[];different=[]
    for uid,name in known.items():
        if uid not in found:continue
        target=found[uid]
        if norm(name) in {norm(target["name"]),norm(target.get("full_name"))}:same.append(uid)
        else:different.append(uid)
    date_agrees=save["source"].get("game_date")==live["game_date"]
    # A same-name/different-ID pair is ONLY an investigation hint, never a join.
    nm={}
    for target in live["players"]:
        for name in {norm(target["name"]),norm(target.get("full_name"))}-{""}:nm.setdefault(name,[]).append(target)
    candidates=[]
    for uid,name in known.items():
        matches=nm.get(norm(name),[])
        if len(matches)==1 and matches[0]["native_uid"]!=uid:
            candidates.append({"saved_uid":uid,"live_native_uid":matches[0]["native_uid"],"name":name,"status":TEST})
    same_club=(save["team"].get("club_uid")==live["club"]["native_uid"] and save["team"].get("team_id")==live["club"]["native_team_id"])

    # Identity matches are local evidence, not proof of any unobserved attribute, tactic, or save scope.
    return {"saved_date":save["source"].get("game_date"),"live_date":live["game_date"],"same_date":date_agrees,"saved_selection_count":len(known),"uid_and_name_matches":len(same),"uid_name_conflicts":len(different),"missing_in_live_roster":len(set(known)-set(found)),"status":TEST,"live_player_uid_witnesses":same,"save_team_id_domain":save["team"].get("team_id"),"save_club_uid_domain":save["team"].get("club_uid"),"no_automatic_join":True,"club_team_ids_equal":same_club,"same_name_different_uid_candidates":candidates}
def capture(r,name,uid,save=None):
    a=witness(r); (club,native_uid,club_name),scanned=club_find(r,name,uid)
    c=LAYOUT["club"];t=LAYOUT["team"]
    first=ptr_at(r,club+c["teams"]);team=ptr_at(r,first)
    if not pointer(team) or ptr_at(r,team+t["club"])!=club or read_u(r,team+t["kind"],"B")!=0:raise ReaderError("SENIOR_CLUB_TEAM_NOT_PROVEN")
    team_id=read_u(r,team+LAYOUT["tactics"]["team_id"],"I")
    if not team_id:raise ReaderError("TEAM_ID_MISSING")
    pvec=vector(r,team+t["players"],1000);rows=[];seen=set()
    for p in pvec:
        if not pointer(p):continue
        row=player_read(r,p,team)
        if row:
            if row["native_uid"] in seen:raise ReaderError("DUPLICATE_PLAYER_UID")
            seen.add(row["native_uid"]);rows.append(row)
    if not rows:raise ReaderError("NO_VALID_PLAYERS")
    try:tactics=tactic_snap(r,team_id,rows)
    except ReaderError:tactics=None
    if a!=witness(r) or pvec!=vector(r,team+t["players"],1000):raise ReaderError("LIVE_STATE_CHANGED")
    if tactics is not None:
        try: stable=tactics==tactic_snap(r,team_id,rows)
        except ReaderError:stable=False
        if not stable:tactics=None
    result={"schema":"leo-reader-2.0-lab-v1","source":"FMLibreEditor pinned GPL profile, independent Python adapter","profile_commit":PIN,"build":"27.2.1+2536568","game_date":a[0],"observed_utc":dt.datetime.now(dt.timezone.utc).isoformat(),"status":TEST,"read_only":True,"club":{"name":club_name,"native_uid":native_uid,"native_team_id":team_id,"status":TEST},"scanned_club_records":scanned,"roster_candidates_in_vector":len(pvec),"players":rows,"tactics":tactics,"missing":["training_calendar","individual_instructions_decoded","set_piece_assignments","live_match_events","movement_paths","fm_search_interest","career_id_binding"],"coverage":{"players":TEST,"tactics":TEST if tactics else MISSING,"training_calendar":MISSING,"match_events":MISSING},"warning":"Independent lab observation. Never import automatically; all fields except explicit crosscheck remain TEST / COMMUNITY."}
    result["save_crosscheck"]=crosscheck(save,result)
    return result
def main():
    p=argparse.ArgumentParser(description="LEO Reader 2.0 – read-only isolated experimental reader")
    p.add_argument("--pid",type=int,required=True);p.add_argument("--club",required=True);p.add_argument("--native-club-uid",type=int)
    p.add_argument("--save-db");p.add_argument("--out",type=pathlib.Path)
    args=p.parse_args()
    try:
        with WindowsReader(args.pid) as r: res=capture(r,args.club,args.native_club_uid,load_save(args.save_db))
        if args.out:
            target=args.out.resolve()
            if target.suffix.lower()!=".json" or target.exists():raise ReaderError("OUTPUT_MUST_BE_NEW_LOCAL_JSON")
            with target.open("x",encoding="utf-8") as f:json.dump(res,f,ensure_ascii=False,indent=2)
        print(json.dumps({"club":res["club"],"date":res["game_date"],"players":len(res["players"]),"tactics":len((res["tactics"] or {}).get("tactics",[])),"active_tactic":(res["tactics"] or {}).get("active_index_candidate"),"save_crosscheck":res["save_crosscheck"],"status":TEST,"read_only":True},ensure_ascii=False))
        return 0
    except (ReaderError,OSError,sqlite3.Error,ValueError) as e:
        print(json.dumps({"error":str(e),"status":MISSING,"read_only":True},ensure_ascii=False),file=sys.stderr);return 1
if __name__=="__main__":sys.exit(main())


