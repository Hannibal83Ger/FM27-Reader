"""LEO Reader 2.0: exact identity bridge; no match-stat merge, no writes to FM/Save.
Save uid is not native Unique ID: https://rhiever.github.io/fmsave/reference/records.html
"""
from __future__ import annotations
import argparse, contextlib, hashlib, json, pathlib, sqlite3, sys, unicodedata, warnings, datetime
from collections import Counter
BASE=pathlib.Path(__file__).resolve().parent
def canonical(s):return json.dumps(s,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
def norm(s):return unicodedata.normalize("NFC",s or "").casefold().strip()
def date(s):return datetime.date.fromisoformat(s)
def correlate(saved,live,context):
    if not (context.get("save_club_uid")==context.get("native_club_uid") and context.get("save_team_id")==context.get("native_team_id")):raise ValueError("CLUB_OR_TEAM_MISMATCH")
    if date(context["save_date"])>date(context["live_date"]):raise ValueError("LIVE_OLDER_THAN_SAVED")
    # IDs may be recycled. Never match by names or ID alone; birth date and exact name mandatory.
    def uid(x):return x.get("unique_id")
    sc=Counter(uid(x) for x in saved if type(uid(x)) is int and uid(x)>0)
    lc=Counter(x.get("native_uid") for x in live)
    saved_join=Counter(x.get("save_uid") for x in saved)
    live_person=Counter(x.get("native_person_id") for x in live)
    lookup={x["native_uid"]:x for x in live if lc[x["native_uid"]]==1}
    matches=[];unresolved=[]
    for s in saved:
        reason=None;id=uid(s);l=lookup.get(id)
        if type(id) is not int or id<=0:reason="missing_native_unique_id"
        elif type(s.get("save_uid")) is not int or s["save_uid"]<=0 or saved_join[s["save_uid"]]!=1:reason="ambiguous_save_join_uid"
        elif sc[id]!=1 or lc[id]>1:reason="ambiguous_native_uid"
        elif not l:reason="native_uid_not_in_live_roster"
        elif type(l.get("native_person_id")) is not int or l["native_person_id"]<=0 or live_person[l["native_person_id"]]!=1:reason="ambiguous_live_person_id"
        elif not s.get("birth_date") or s["birth_date"]!=l.get("date_of_birth"):reason="birth_date_mismatch"
        elif not s.get("name") or norm(s["name"]) not in {norm(l.get("name")),norm(l.get("full_name"))}:reason="name_mismatch"
        if reason:unresolved.append({"save_uid":s.get("save_uid"),"native_unique_id":id,"name":s.get("name"),"reason":reason,"status":"NICHT VERFÜGBAR"});continue
        matches.append({"save_join_uid":s["save_uid"],"native_unique_id":id,"live_person_id":l["native_person_id"],"name":s["name"],"birth_date":s["birth_date"],"status":"BELEGT","scope":"identity correlation only"})
    return {"schema":"leo-reader20-identity-bridge-v1","context":context,"matched":matches,"unresolved":unresolved,
            "coverage":{"saved_players":len(saved),"live_players":len(live),"matched":len(matches),"unresolved":len(unresolved)},
            "status":"BELEGT" if len(matches)==len(saved)==len(live) and matches else "TEST / COMMUNITY",
            "identity_only":True,"not_an_automatic_data_join":True,"dates_separate":True,"career_binding":"TEST / COMMUNITY: exact club/team/player identities witnessed; live career UUID not exposed",
            "note":"Never treat Save Join UID as native ID; no offset conversion. A matching identity is not evidence that snapshots, matches or stats are contemporaneous."}
def saved_from_db(snapshot_db,backend,live):
    with contextlib.closing(sqlite3.connect(snapshot_db.resolve().as_uri()+"?mode=ro",uri=True)) as con:
        rows=con.execute("SELECT payload,career FROM snapshots ORDER BY id DESC").fetchall()
    # Restrict to exact club, team, and saved date stated in the current live lab packet.
    wanted=live["save_crosscheck"].get("saved_date")
    matching=[]
    for raw,career in rows:
        try:d=json.loads(raw)
        except (ValueError,TypeError):continue
        if d["source"].get("game_date")!=wanted or d["team"].get("club_uid")!=live["club"]["native_uid"] or d["team"].get("team_id")!=live["club"]["native_team_id"]:continue
        matching.append((raw,career,d))
    if not matching or len({x[1] for x in matching})!=1:raise ValueError("SAVE_CAREER_AMBIGUOUS_OR_UNAVAILABLE")
    raw,career,doc=matching[0];save=pathlib.Path(doc["source"]["file"]).resolve(strict=True)
    before=save.stat()
    if backend is not None:sys.path[:0]=[str(backend/"vendor"),str(backend)]
    import fmsave
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        with fmsave.open(save) as fm:
            players=[p for p in fm.players() if p.club_uid==doc["team"]["club_uid"] and p.team_id==doc["team"]["team_id"]]
    after=save.stat()
    if (before.st_mtime_ns,before.st_size)!=(after.st_mtime_ns,after.st_size):raise ValueError("SAVE_CHANGED_WHILE_READING")
    saved=[{"save_uid":p.uid,"unique_id":p.unique_id,"name":p.name,"birth_date":p.birth_date.isoformat() if p.birth_date else None} for p in players]
    context={"save_club_uid":doc["team"]["club_uid"],"save_team_id":doc["team"]["team_id"],"native_club_uid":live["club"]["native_uid"],"native_team_id":live["club"]["native_team_id"],"save_date":doc["source"]["game_date"],"live_date":live["game_date"],"save_career_hash":hashlib.sha256(str(career).encode()).hexdigest(),"save_revision_payload_sha256":hashlib.sha256(raw.encode()).hexdigest(),"save_file_size":before.st_size,"save_mtime_ns":before.st_mtime_ns,"live_snapshot_sha256":hashlib.sha256(canonical(live)).hexdigest(),"save_reader_version":getattr(fmsave,"__version__",None),"save_reader_warning_count":len(notes)}
    return correlate(saved,live["players"],context)
def saved_from_file(save,live,club_uid,team_id):
    """Standalone, explicitly scoped save identity bridge; no career-ID claim."""
    import fmsave
    save=save.resolve(strict=True);before=save.stat()
    if (club_uid,team_id)!=(live["club"]["native_uid"],live["club"]["native_team_id"]):
        raise ValueError("CLUB_OR_TEAM_MISMATCH")
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        with fmsave.open(save) as fm:
            if fm.info.game!="FM27" or not fm.info.game_date:raise ValueError("SAVE_DATE_OR_EDITION_UNAVAILABLE")
            saved_date=fm.info.game_date.isoformat()
            players=[p for p in fm.players() if p.club_uid==club_uid and p.team_id==team_id]
    after=save.stat()
    if (before.st_mtime_ns,before.st_size)!=(after.st_mtime_ns,after.st_size):raise ValueError("SAVE_CHANGED_WHILE_READING")
    if not players:raise ValueError("SAVE_TEAM_UNAVAILABLE")
    saved=[{"save_uid":p.uid,"unique_id":p.unique_id,"name":p.name,"birth_date":p.birth_date.isoformat() if p.birth_date else None} for p in players]
    context={"save_club_uid":club_uid,"save_team_id":team_id,"native_club_uid":live["club"]["native_uid"],"native_team_id":live["club"]["native_team_id"],"save_date":saved_date,"live_date":live["game_date"],"save_file_size":before.st_size,"save_mtime_ns":before.st_mtime_ns,"live_snapshot_sha256":hashlib.sha256(canonical(live)).hexdigest(),"save_reader_version":getattr(fmsave,"__version__",None),"save_reader_warning_count":len(notes)}
    return correlate(saved,live["players"],context)

def main():
    a=argparse.ArgumentParser(description="Identity correlation only; save join IDs are not native IDs")
    mode=a.add_mutually_exclusive_group(required=True)
    mode.add_argument("--snapshot-db",type=pathlib.Path)
    mode.add_argument("--save",type=pathlib.Path)
    mode.add_argument("--identity-input",type=pathlib.Path,help="Local JSON containing saved, live and context objects")
    a.add_argument("--backend",type=pathlib.Path);a.add_argument("--live",type=pathlib.Path);a.add_argument("--save-club-uid",type=int);a.add_argument("--save-team-id",type=int);a.add_argument("--out",required=True,type=pathlib.Path);x=a.parse_args()
    if x.out.suffix.lower()!=".json" or x.out.exists():raise ValueError("Only a new local JSON report is allowed")
    if x.identity_input:
        data=json.loads(x.identity_input.read_text(encoding="utf-8-sig"))
        report=correlate(data["saved"],data["live"],data["context"])
    else:
        if not x.live:a.error("--live required")
        live=json.loads(x.live.read_text(encoding="utf-8-sig"))
        if x.save:
            if not x.save_club_uid or not x.save_team_id:a.error("--save-club-uid and --save-team-id required")
            report=saved_from_file(x.save,live,x.save_club_uid,x.save_team_id)
        else:report=saved_from_db(x.snapshot_db,x.backend,live)
    with x.out.open("x",encoding="utf-8") as f:json.dump(report,f,ensure_ascii=False,indent=2)
    print(json.dumps({"coverage":report["coverage"],"status":report["status"],"save_date":report["context"]["save_date"],"live_date":report["context"]["live_date"],"identity_only":True},ensure_ascii=False))
if __name__=="__main__":main()
