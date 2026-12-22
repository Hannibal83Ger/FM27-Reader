"""LEO Reader 2.0 calendar candidate; MIT Sem Hiel FM27 Trainer design.
Source https://github.com/SemHiel2003/fm27-trainer/blob/9189043542202ab9f0c1eeb51a97bd6e983b448f/agent/src/game.rs
No write operations. Bounded scan of only FM's readable private committed pages, then validate the exact
team pointer, week list, date alignment and user-observed independent calendar cells; no raw dumps.
"""
import argparse,ctypes as C,datetime as dt,json,pathlib,struct,sys,time
from ctypes import wintypes as W
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
import reader20 as r
BASE=pathlib.Path(__file__).resolve().parent
TRAINER_PIN="9189043542202ab9f0c1eeb51a97bd6e983b448f"
# The source code's session categories, not guessed by color; only visible labels with corresponding documented codes.
CODES={0:"Passstil",1:"Spielaufbau",2:"Chancen kreieren",3:"Formation mit Ball",4:"Pressinglinie",5:"Pressingintensität",6:"Pressingfalle",7:"Formation ohne Ball",100:"Pressing vermeiden",101:"Ballvortrag",102:"Letztes Drittel",103:"Defensivblock",104:"Defensive Positionierung",105:"Aktives Verteidigen",106:"Ecken",107:"Freistöße",108:"Elfmeter",200:"Individuelle Entwicklung",300:"Pause",301:"Erholung",302:"Leichtes Konditionstraining",402:"Reisen",500:"Spiel",600:"Nicht verfügbar/gesperrt"}
class MBI(C.Structure):
    _fields_=[("BaseAddress",C.c_void_p),("AllocationBase",C.c_void_p),("AllocationProtect",W.DWORD),("PartitionId",W.WORD),("RegionSize",C.c_size_t),("State",W.DWORD),("Protect",W.DWORD),("Type",W.DWORD)]
def known(c):return 0<=c<=7 or 100<=c<=108 or 200<=c<=228 or 300<=c<=307 or 400<=c<=402 or c in (500,600)
def week(mem,p):
    if not r.pointer(p):return None
    try:
        dat=mem.read(p,0x48);d=r.fmdate(dat[0xc:0x10])
        if not d or dt.date.fromisoformat(d).weekday()!=0:return None
        a=[list(struct.unpack_from("<HHH",dat,0x12+i*8)) for i in range(7)]
        cs=[c for row in a for c in row]
        if sum(known(c) for c in cs)<14 or sum(known(c) and c!=0 for c in cs)<5:return None
        return d,a
    except (r.ReaderError,ValueError,struct.error):return None
def candidate(mem,h,witness):
    try:
        ptrs=r.vector(mem,h,2000)
        if len(ptrs)<3:return None
        # first and last may be vacation periods; strict independent validation of matching observed weeks.
        target={};all_weeks={};unresolved=0
        previous=None
        for p in ptrs:
            w=week(mem,p)
            if w is None:unresolved+=1;continue
            d,a=w
            if previous is not None and d<=previous:return None
            previous=d
            all_weeks[d]=a
            if d in witness:target[d]=a
        if set(target)!=set(witness):return None
        matched=sum(a==b for d in witness for day,ar in enumerate(witness[d]) for i,a in enumerate(ar) if a is not None for b in [target[d][day][i]])
        total=sum(c is not None for q in witness.values() for day in q for c in day)
        if matched<total-8:return None
        return {"week_count":len(ptrs),"screen_matched":matched,"screen_known":total,"weeks":target,"all_valid_calendar_weeks_RAW_TEST":all_weeks,"week_records_unresolved":unresolved}
    except (r.ReaderError,ValueError):return None
def scan(mem,team,witness,seconds=25,budget=8*1024**3):
    q=mem.k.VirtualQueryEx;q.argtypes=[W.HANDLE,C.c_void_p,C.POINTER(MBI),C.c_size_t];q.restype=C.c_size_t
    info=MBI();addr=0;needle=struct.pack("<Q",team);read_total=0;hits=0;started=time.monotonic();dedup=set();best=None;candidate_count=0;exact=False
    while addr<0x800000000000 and read_total<budget and time.monotonic()-started<seconds:
        if not q(mem.h,C.c_void_p(addr),C.byref(info),C.sizeof(info)):break
        start=int(info.BaseAddress or 0);end=start+int(info.RegionSize)
        if end<=addr:break
        addr=end
        if info.State!=0x1000 or info.Type!=0x20000 or info.Protect&0x100 or (info.Protect&0xff) not in (2,4,0x20,0x40,0x80):continue
        pos=start
        while pos<end and read_total<budget and time.monotonic()-started<seconds:
            n=min(4*1024**2,end-pos,budget-read_total)
            if n<8:break
            try:b=mem.read(pos,n)
            except r.ReaderError:pos+=n;continue
            read_total+=n;off=0
            while True:
                k=b.find(needle,off)
                if k<0:break
                off=k+8
                if (pos+k)%8:continue
                hits+=1
                try:prefix=mem.read(pos+k,0x38);a,z=struct.unpack_from("<QQ",prefix,0x28)
                except (r.ReaderError,struct.error):continue
                if not r.pointer(a) or z<=a or (z-a)%8 or (z-a)//8>2000 or (a,z) in dedup:continue
                dedup.add((a,z))
                found=candidate(mem,pos+k+0x28,witness)
                if found:
                    candidate_count+=1
                    if best is None or found["screen_matched"]>best["screen_matched"]:best=found
                    if found["screen_matched"]==found["screen_known"]:
                        exact=True
                        # Stop on an exact three-week witness. Do not equate this with proof that no other cache copy exists.
                        return best,{"bytes_examined":read_total,"team_pointer_hits":hits,"candidate_count_examined":candidate_count,"exact_screen_match":exact,"scan_complete":False,"elapsed_seconds":round(time.monotonic()-started,3)}
            pos+=n
    return best,{"bytes_examined":read_total,"team_pointer_hits":hits,"candidate_count_examined":candidate_count,"exact_screen_match":exact,"scan_complete":addr>=0x800000000000,"elapsed_seconds":round(time.monotonic()-started,3)}
def main():
    p=argparse.ArgumentParser();p.add_argument("--pid",type=int,required=True);p.add_argument("--out",type=pathlib.Path,required=True);p.add_argument("--witness",type=pathlib.Path,required=True);p.add_argument("--seconds",type=int,default=30);a=p.parse_args()
    if a.out.suffix.lower()!=".json" or a.out.exists():raise ValueError("OUTPUT_MUST_BE_NEW_LOCAL_JSON")
    witness=json.loads(a.witness.read_text(encoding="utf-8-sig"))
    with r.WindowsReader(a.pid) as mem:
        before=r.witness(mem)
        (club,uid,name),_=r.club_find(mem,witness["club"],witness["club_uid"])
        team=r.ptr_at(mem,r.ptr_at(mem,club+r.LAYOUT["club"]["teams"]))
        if r.ptr_at(mem,team+r.LAYOUT["team"]["club"])!=club or r.read_u(mem,team+r.LAYOUT["team"]["kind"],"B")!=0:raise r.ReaderError("TEAM_MISMATCH")
        team_id=r.read_u(mem,team+r.LAYOUT["tactics"]["team_id"],"I")
        if team_id!=witness["team_id"]:raise r.ReaderError("TRAINING_TEAM_MISMATCH")
        found,scan_info=scan(mem,team,witness["weeks"],max(1,min(45,a.seconds)))
        after=r.witness(mem)
        if before!=after:raise r.ReaderError("GAME_CHANGED_UNDER_SCAN")
    result={"schema":"leo-reader20-calendar-lab","source":"FM27 Trainer MIT "+TRAINER_PIN,"date":before[0],"observed_ui_date":witness["date"],"same_date":before[0]==witness["date"],"club_uid":uid,"team_id":team_id,"source_status":"TEST / COMMUNITY","scan":scan_info,"match":found,"read_only":True,"note":"Only exact screen cells are direct observations; no future week or effective player role inferred. No addresses or raw dumps."}
    with a.out.open("x",encoding="utf-8") as f:json.dump(result,f,ensure_ascii=False,indent=2)
    summary={"date":result["date"],"same_date":result["same_date"],"scan":scan_info,"match":None if found is None else {k:v for k,v in found.items() if k!="all_valid_calendar_weeks_RAW_TEST"},"calendar_valid_weeks":len(found["all_valid_calendar_weeks_RAW_TEST"]) if found else 0}
    print(json.dumps(summary,ensure_ascii=False));return 0 if found else 1
if __name__=="__main__":sys.exit(main())


