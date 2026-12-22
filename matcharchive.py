"""Read-only, lossless FMMatchLens archive collector. No live polling, no FM writes."""
from __future__ import annotations
import argparse, contextlib, ctypes, hashlib, json, os, pathlib, sqlite3, tempfile, threading, time
from collections import Counter
import sys; sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
import fmlens_archive as wire

HERE=pathlib.Path(__file__).resolve().parent
SOURCE=None  # explicit source required; no guessed installation path
LIMIT=33554432
SCHEMA=1
_SCAN_LOCK=threading.Lock()
def utc():return time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())
def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()
def fail(reason):raise ValueError(reason)
def guard(path,root):
    root=root.resolve(strict=True);p=path.resolve(strict=True)
    if path.is_symlink() or not p.is_relative_to(root):fail("Quelle ausserhalb Archivwurzel")
    for item in [p,*p.parents]:
        if item==root:break
        if item.name.startswith(".") or getattr(item.lstat(),"st_file_attributes",0)&0x400 or item.is_symlink():fail("Pending/versteckt/Reparse")
    if p.suffix.lower()!=".fmlens" or not p.is_file():fail("Keine Archivdatei")
    return p
@contextlib.contextmanager
def locked_reader(path):
    # Win32 sharing denies any concurrent write/delete handle; read-only access.
    if os.name!="nt":
        with path.open("rb") as f:yield f
        return
    import msvcrt
    from ctypes import wintypes
    k=ctypes.WinDLL("kernel32",use_last_error=True)
    create=k.CreateFileW
    create.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,wintypes.LPVOID,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
    create.restype=wintypes.HANDLE
    close=k.CloseHandle
    close.argtypes=[wintypes.HANDLE];close.restype=wintypes.BOOL
    handle=create(str(path),0x80000000,1,None,3,0x80,None)
    if handle==ctypes.c_void_p(-1).value:raise OSError(ctypes.get_last_error(),"Quelle nicht exklusiv lesbar (Schreib-/Loeschhandle?)")
    try:
        fd=msvcrt.open_osfhandle(handle,os.O_RDONLY|os.O_BINARY)
    except BaseException:close(handle);raise
    with os.fdopen(fd,"rb") as f:yield f
def stat_token(s):return (s.st_size,s.st_mtime_ns,s.st_ctime_ns,s.st_ino)
def stable_bytes(path,root,min_age):
    p=guard(path,root);before=p.stat()
    if not 60<before.st_size<=LIMIT:fail("Zu klein, zu gross oder nur Header")
    if time.time()-before.st_mtime<min_age:fail("Noch zu jung; naechsten Scan abwarten")
    with locked_reader(p) as f:
        raw=f.read(LIMIT+1)
        if len(raw)!=before.st_size or stat_token(before)!=stat_token(p.stat()):fail("Quelle waehrend Lesen veraendert")
    if len(raw)>LIMIT:fail("Archivlimit")
    return raw,before
def framing(path):
    # Reuse original wire reader: magic/version, record CRC, block CRC, zlib size,
    # summary record presence and final footer / no trailing bytes.
    count=0;first=last=None;chunks=0;summary=None;summary_extra=0;footer=False;ident=None;record_counts=Counter()
    for kind,data in wire.records(path):
        record_counts[kind]+=1
        if kind==0:ident=data
        elif kind==2:
            if summary is not None:fail("Block nach Summary")
            a,b,n,r=data
            if n<=0 or b-a+1!=n or (last is not None and a!=last+1):fail("Blockgrenzen inkonsistent")
            if first is None:first=a
            last=b;chunks+=1;count+=n
        elif kind==3:
            if summary is not None:fail("Mehrere Summary-Records")
            summary=[data.u()]+[data.v() for _ in range(4)]+[data.u()]
            summary_extra=len(data.data)-data.i # extra wire fields preserved losslessly
        elif kind==4:footer=True
    if not (ident and footer and count and summary==[count,first,last,summary[3] if summary else None,summary[4] if summary else None,chunks]):
        fail("Summary/Footer/Framezahlen nicht konsistent")
    return dict(match_id=ident,declared_frames=count,first_tick=first,last_tick=last,declared_goals_home=summary[3],declared_goals_away=summary[4],chunks=chunks,summary_extra_bytes=summary_extra,record_codes=dict(record_counts),wire_version="FMLENS2 2.13",framing="CRC+block+summary+footer")
def verified_projection(path,expected):
    # Temporary local observation wrapper; never changes the production module,
    # preserves every byte in the original .fmlens rather than converting paths.
    base=wire.block;codes=Counter();flag_values=set();phases=set();seen=set();keys=set();all_positions=0;all_active=0
    def audit(*args):
        nonlocal all_positions,all_active
        for frame in base(*args):
            tick,display,period,owner,z,w,l,teams,players,tail,ta=frame
            phases.add(period)
            all_positions+=len(players);all_active+=sum(bool(p.get("onPitch")) for p in players)
            for p in players:keys.add((p["side"],p["playerId"],p["slot"]))
            for e in tail:
                # Match-local raw identity: no UID guess. Distinct type/flags
                # variants counted once per sequence/index, not each repeated frame.
                k=(e["side"],e["sequence"],e["index"],e["type"],e["flags"])
                if k not in seen:
                    seen.add(k);codes[e["type"]]+=1;flag_values.add(e["flags"])
                    if len(seen)>1000000:fail("Auditgrenze Ereignisvarianten")
            yield frame
    wire.block=audit
    try:d=wire.read_capture(path,expected)
    finally:wire.block=base
    teams={s:{k:d["teams"][s].get(k) for k in ("clubUid","teamUid","name","goals")} for s in ("home","away")}
    players=[{k:p.get(k) for k in ("side","playerId","slot","uid","name","samples","firstTick","lastTick","outside")} for p in d["players"]]
    return dict(date=d["date"],teams=teams,players=players,frames=d["frames"],active_position_samples=d["positions"],
                all_encoded_player_position_samples=all_positions,on_pitch_observed_samples=all_active,
                distinct_raw_player_slot_keys=len(keys),event_summary_count=len(d["events"]),
                raw_event_codes=dict(codes),raw_event_flag_values=sorted(flag_values),raw_period_codes=sorted(phases),
                event_code_scope="distinct (side,sequence,index,type,flags) over decoded snapshot tails; not count of independent football events",
                uninterpreted_codes=sorted(k for k in codes if k not in (*range(1,6),*range(12,18))),
                tactic_observations=len(d["tactics"]),parser="fmlens_archive.read_capture",
                scope="match-local side/playerId/slot, native UID only where existing reader proved unique; no career identity inferred")

def metadata_only(path):
    # Identity from the archive metadata records, not filename or guessed join.
    info={}
    try:
        for kind,data in wire.records(path):
            if kind in (1,5):wire.metadata(data,info,kind==5)
        from datetime import date
        dt=info.get("date");date.fromisoformat(dt)
        teams={s:info[s] for s in ("home","away")}
        if any(type(teams[s].get("clubUid")) is not int or teams[s]["clubUid"]<=0 for s in teams) or teams["home"]["clubUid"]==teams["away"]["clubUid"]:fail("Club-UIDs fehlen")
        persons={k:v for k,v in info.items() if isinstance(k,tuple)}
        counts=Counter(v["uid"] for v in persons.values() if v.get("uid"))
        players=[]
        for (side,pid),v in persons.items():
            raw=v.get("uid")
            players.append({"side":side,"playerId":pid,"slot":v.get("slot"),"observed_native_uid":raw,
                            "uid":raw if raw and counts[raw]==1 else None,"name":v.get("name")})
        return {"status":"ARCHIVE_METADATA_DECODED","date":dt,"teams":teams,"players":players,
                "limit":"IDs aus den Metadaten; keine validierte Positions-/Ereignisabdeckung; keine Verknuepfung zum Save"}
    except Exception as e:
        return {"status":"ARCHIVE_METADATA_UNVERIFIED","error":str(e)}
def enrich_raw_index(store):
    out=[]
    with contextlib.closing(catalog(store)) as db:
        for h,obj,m in db.execute("SELECT sha256,object,metadata_json FROM archives WHERE status='RAW_FRAMING_ONLY'").fetchall():
            path=store/obj
            if digest(path)!=h:fail("Objekt-Hash nicht korrekt")
            data=json.loads(m);md=metadata_only(path);data["header_metadata"]=md
            teams=md.get("teams",{});home=teams.get("home",{});away=teams.get("away",{})
            with db:db.execute("UPDATE archives SET date=?,home_club_uid=?,away_club_uid=?,home_team_uid=?,away_team_uid=?,metadata_json=? WHERE sha256=?",
                (md.get("date"),home.get("clubUid"),away.get("clubUid"),home.get("teamUid"),away.get("teamUid"),json.dumps(data,ensure_ascii=False,separators=(",",":")),h))
            out.append((h,md["status"]))
    return out

def catalog(root):
    root.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(root/"matcharchive.sqlite",timeout=30)
    c.execute("PRAGMA foreign_keys=ON")
    c.executescript("""
      CREATE TABLE IF NOT EXISTS archives(
        sha256 TEXT PRIMARY KEY,bytes INTEGER NOT NULL,object TEXT NOT NULL UNIQUE,
        status TEXT NOT NULL,match_id TEXT,date TEXT,home_club_uid INTEGER,away_club_uid INTEGER,
        home_team_uid INTEGER,away_team_uid INTEGER,frames INTEGER,metadata_json TEXT NOT NULL,imported_utc TEXT NOT NULL
      );
      CREATE INDEX IF NOT EXISTS archive_identity ON archives(match_id,date,home_club_uid,away_club_uid);
      CREATE TABLE IF NOT EXISTS origins(
        sha256 TEXT NOT NULL REFERENCES archives(sha256),source_relative TEXT NOT NULL,
        source_size INTEGER NOT NULL,source_mtime_ns INTEGER NOT NULL,seen_utc TEXT NOT NULL,
        PRIMARY KEY(sha256,source_relative)
      );
      CREATE TABLE IF NOT EXISTS failed(
        source_relative TEXT PRIMARY KEY,source_size INTEGER,source_mtime_ns INTEGER,reason TEXT NOT NULL,checked_utc TEXT NOT NULL
      );
    """)
    return c
def relative(path,source):return str(path.resolve().relative_to(source.resolve())).replace("\\","/")
def import_one(path,source,store,db,min_age=30):
    rel=relative(path,source);raw,s=stable_bytes(path,source,min_age);h=hashlib.sha256(raw).hexdigest()
    row=db.execute("SELECT object,bytes,status FROM archives WHERE sha256=?",(h,)).fetchone()
    if row:
        obj=store/row[0]
        if not obj.is_file() or obj.stat().st_size!=row[1] or digest(obj)!=h:fail("Objekt fehlt oder Hash inkonsistent")
        with db:
            db.execute("INSERT INTO origins VALUES(?,?,?,?,?) ON CONFLICT(sha256,source_relative) DO UPDATE SET source_size=excluded.source_size,source_mtime_ns=excluded.source_mtime_ns,seen_utc=excluded.seen_utc",(h,rel,s.st_size,s.st_mtime_ns,utc()))
            db.execute("DELETE FROM failed WHERE source_relative=?",(rel,))
        return dict(state="DEDUPED",status=row[2],sha256=h,source=rel)
    obj_rel=f"objects/{h[:2]}/{h}.fmlens";obj=store/obj_rel
    obj.parent.mkdir(parents=True,exist_ok=True)
    # stage inside destination, validate first, then atomic commit; original untouched.
    fd,tmp=tempfile.mkstemp(prefix=".incoming-",suffix=".part",dir=obj.parent)
    stage=pathlib.Path(tmp)
    try:
        with os.fdopen(fd,"wb") as w:w.write(raw);w.flush();os.fsync(w.fileno())
        if digest(stage)!=h:fail("Hash nach Kopieren falsch")
        try:f=framing(stage)
        except Exception as e:raise ValueError("Framing abgelehnt: "+str(e)) from e
        try:d=verified_projection(stage,f["match_id"]);status="VERIFIED"
        except (ValueError,IndexError,KeyError,OverflowError,TypeError) as e:
            d=dict(error=str(e),scope="Decoder konnte Inhalt nicht pruefen; keine UID/Datumsbindung; Originalbytes verlustfrei");status="RAW_FRAMING_ONLY"
        if stat_token(s)!=stat_token(path.stat()):fail("Quelle nach Validierung veraendert")
        if obj.exists():
            if digest(obj)!=h:fail("Objekt kollidiert")
        else:
            # hard-link is atomic, cannot clobber concurrently created object.
            try:os.link(stage,obj)
            except FileExistsError:
                if digest(obj)!=h:fail("Objekt kollidiert")
        md=metadata_only(obj) if status=="RAW_FRAMING_ONLY" else None
        identity=d if status=="VERIFIED" else md
        teams=identity.get("teams",{});home=teams.get("home",{});away=teams.get("away",{})
        meta={"schema":SCHEMA,"sha256":h,"bytes":len(raw),"status":status,"exact_source_bytes":True,
              "archive_scope":"capture content hash; duplicate dates or match IDs do not merge; career mapping unverified",
              "source":f,"semantic":d,"header_metadata":md}
        with db:
            db.execute("INSERT OR IGNORE INTO archives VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (h,len(raw),obj_rel,status,f["match_id"],identity.get("date"),home.get("clubUid"),away.get("clubUid"),home.get("teamUid"),away.get("teamUid"),
                 d.get("frames"),json.dumps(meta,ensure_ascii=False,separators=(",",":")),utc()))
            db.execute("INSERT INTO origins VALUES(?,?,?,?,?) ON CONFLICT(sha256,source_relative) DO UPDATE SET source_size=excluded.source_size,source_mtime_ns=excluded.source_mtime_ns,seen_utc=excluded.seen_utc",(h,rel,s.st_size,s.st_mtime_ns,utc()))
            db.execute("DELETE FROM failed WHERE source_relative=?",(rel,))
        return dict(state="IMPORTED",status=status,sha256=h,source=rel,frames=d.get("frames"),codes=d.get("raw_event_codes"))
    finally:stage.unlink(missing_ok=True)
@contextlib.contextmanager
def scan_gate(store):
    """One collector process/thread per destination. Lock released on process exit."""
    store.mkdir(parents=True,exist_ok=True)
    acquired=_SCAN_LOCK.acquire(blocking=False)
    if not acquired:yield False;return
    try:
        # Keep the file; removing a lockfile would allow two unrelated locks.
        with (store/".collector.lock").open("a+b") as f:
            if f.seek(0,2)==0:f.write(b"0");f.flush()
            f.seek(0)
            if os.name=="nt":
                import msvcrt
                try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
                except OSError:yield False;return
                try:yield True
                finally:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
            else:
                import fcntl
                try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
                except OSError:yield False;return
                try:yield True
                finally:fcntl.flock(f,fcntl.LOCK_UN)
    finally:_SCAN_LOCK.release()

def known_origin(path,source,store,db,min_age):
    p=guard(path,source);s=p.stat()
    if time.time()-s.st_mtime<min_age:return None
    rel=relative(p,source)
    rows=db.execute("""SELECT a.sha256,a.object,a.bytes,a.status
        FROM origins o JOIN archives a ON a.sha256=o.sha256
        WHERE o.source_relative=? AND o.source_size=? AND o.source_mtime_ns=?
        AND a.status IN ('VERIFIED','RAW_FRAMING_ONLY')""",
        (rel,s.st_size,s.st_mtime_ns)).fetchall()
    # Ambiguous origin metadata must be hashed again. Existence and size are only a
    # cheap cache check, not an integrity proof; use report() for full SHA-256.
    if len(rows)!=1:return None
    h,obj,n,status=rows[0];target=store/obj
    if not target.is_file() or target.stat().st_size!=n or stat_token(s)!=stat_token(p.stat()):return None
    return dict(state="UNCHANGED",status=status,sha256=h,source=rel,hash_rechecked=False)

def scan(source,store,min_age=30,limit=None,fast_known=False):
    source=pathlib.Path(source);store=pathlib.Path(store)
    if not source.is_dir():fail("Quellordner fehlt")
    if store.resolve().is_relative_to(source.resolve()) or source.resolve().is_relative_to(store.resolve()):fail("Quelle/Ziel nicht getrennt")
    source=source.resolve();store=store.resolve()
    with scan_gate(store) as acquired:
        if not acquired:yield dict(state="BUSY",reason="Collector already running");return
        with contextlib.closing(catalog(store)) as db:
            n=0
            for root,dirs,files in os.walk(source,followlinks=False):
                dirs[:]=sorted(x for x in dirs if not x.startswith(".") and not (getattr((pathlib.Path(root)/x).lstat(),"st_file_attributes",0)&0x400))
                for name in sorted(files):
                    if name.startswith(".") or not name.lower().endswith(".fmlens"):continue
                    if limit is not None and n>=limit:return
                    p=pathlib.Path(root)/name;n+=1
                    try:
                        if fast_known:
                            cached=known_origin(p,source,store,db,min_age)
                            if cached is not None:yield cached;continue
                        yield import_one(p,source,store,db,min_age)
                    except (ValueError,OSError) as e:
                        rel=str(p.relative_to(source)).replace("\\","/");s=p.stat() if p.exists() else None
                        with db:db.execute("INSERT OR REPLACE INTO failed VALUES(?,?,?,?,?)",(rel,s.st_size if s else None,s.st_mtime_ns if s else None,str(e),utc()))
                        yield dict(state="SKIPPED",source=rel,reason=str(e))

def poll_new(source,store,min_age=30):
    """Periodic scan. Result is a concrete list so lock is released before caller returns."""
    return list(scan(source,store,min_age=min_age,fast_known=True))

def summary_status(store):
    """Cheap read-only API summary. Does not verify SHA-256 or parse archives."""
    path=pathlib.Path(store)/"matcharchive.sqlite"
    if not path.is_file():return {"state":"NOT_INITIALIZED","integrity_checked":False,"archives":0}
    with contextlib.closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True,timeout=2)) as c:
        summary=c.execute("SELECT status,count(*),coalesce(sum(bytes),0),coalesce(sum(frames),0) FROM archives GROUP BY status").fetchall()
        failures=c.execute("SELECT count(*) FROM failed").fetchone()[0]
        origins=c.execute("SELECT count(*) FROM origins").fetchone()[0]
        last=c.execute("SELECT max(imported_utc) FROM archives").fetchone()[0]
        return {"state":"READY","archives":sum(x[1] for x in summary),"bytes":sum(x[2] for x in summary),
                "semantic_frames":sum(x[3] for x in summary),"counts":{x[0]:x[1] for x in summary},
                "failed_sources":failures,"origins":origins,"last_import_utc":last,"integrity_checked":False}
def iter_frames(store,sha256,start=None,end=None):
    """Streaming decoded subset for LEO; original archive remains canonical."""
    if len(sha256)!=64 or any(c not in "0123456789abcdef" for c in sha256):fail("SHA256 ungueltig")
    with contextlib.closing(sqlite3.connect((store/"matcharchive.sqlite").resolve().as_uri()+"?mode=ro",uri=True)) as db:
        row=db.execute("SELECT object,status,match_id FROM archives WHERE sha256=?",(sha256,)).fetchone()
    if not row or row[1]!="VERIFIED":fail("Nur semantisch validierte Archive streambar")
    obj=store/row[0]
    if digest(obj)!=sha256:fail("Objekt-Hash nicht korrekt")
    for kind,data in wire.records(obj):
        if kind!=2:continue
        a,b,count,r=data
        if start is not None and b<start:continue
        if end is not None and a>end:break
        for tick,display,period,owner,z,w,l,teams,players,tail,ta in wire.block(a,b,count,r):
            if start is not None and tick<start:continue
            if end is not None and tick>end:return
            # Copy mutable delta-parser state before yielding.
            yield {"archive_sha256":sha256,"match_id":row[2],"tick":tick,"display":display,"period":period,
                   "possession":owner,"ball_z_cm":z,"pitch_width":w,"pitch_length":l,
                   "teams":{s:dict(v) for s,v in teams.items()},"players":[dict(p) for p in players],
                   "event_tail":[dict(e) for e in tail],"tactic_observation":ta,
                   "scope":"archive-native slot/playerId/side, not native career UID; full raw source in fmlens"}

def report(store):
    with contextlib.closing(catalog(store)) as c:
        summary=c.execute("SELECT status,count(*),sum(bytes),sum(frames) FROM archives GROUP BY status").fetchall()
        failures=c.execute("SELECT source_relative,reason FROM failed ORDER BY source_relative").fetchall()
        rows=c.execute("SELECT sha256,object,status,metadata_json FROM archives ORDER BY match_id,sha256").fetchall()
        items=[]
        for h,obj,status,meta in rows:
            p=store/obj
            items.append({"sha256":h,"verified_object_hash":p.is_file() and digest(p)==h,"metadata":json.loads(meta)})
        return {"summary":summary,"failed":failures,"objects":items}
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--source",type=pathlib.Path,default=None);ap.add_argument("--store",type=pathlib.Path,required=True)
    ap.add_argument("--fast-known",action="store_true");ap.add_argument("--summary",action="store_true");ap.add_argument("--min-age",type=int,default=30);ap.add_argument("--limit",type=int);ap.add_argument("--report",action="store_true");ap.add_argument("--enrich-raw-index",action="store_true");args=ap.parse_args()
    if args.summary:print(json.dumps(summary_status(args.store.resolve()),ensure_ascii=False));return
    if args.report:print(json.dumps(report(args.store.resolve()),ensure_ascii=False));return
    if args.enrich_raw_index:print(json.dumps(enrich_raw_index(args.store.resolve()),ensure_ascii=False));return
    if args.source is None:ap.error("--source is required for archive collection")
    if args.min_age<5:ap.error("Minimum 5 Sekunden")
    for row in scan(args.source,args.store,args.min_age,args.limit,args.fast_known):print(json.dumps(row,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
