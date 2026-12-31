"""Read NXGN youth rankings from FM27 saves, without installing a game mod.

Independently decoded on FM27 Game Pass 27.2.1+2536568:
news counted 50-person selectors, award_year_hist_dt 82-byte records.
FM2FC documentation inspired looking in the inbox; no FM2FC code is used.
The reader is fail-closed for unsupported builds, absent messages, ambiguous
ranks and unresolved person identities. No save or game memory is written.
"""
from __future__ import annotations
import argparse
from collections import defaultdict
from datetime import date
import hashlib
import json
from pathlib import Path
import sqlite3
import struct
import sys

BUILD = "27.2.1+2536568"
HIST_HEADER = bytes.fromhex("0301746d632e0100")
NEWS_PREFIX = bytes.fromhex("0100010000000000010000000000000001000132000000")
HIST_SIZE = 82
RANK_COUNT = 50
RANK_BLOCK = struct.Struct("<50I")

def candidates(news: bytes, history: bytes) -> list[dict]:
    """Cross-match independently stored award winners with counted news lists."""
    if not history.startswith(HIST_HEADER) or (len(history)-8) % HIST_SIZE:
        raise ValueError("Unsupported award history layout")
    if not news.startswith(b"\x03\x01tad."):
        raise ValueError("Unsupported news layout")
    index = defaultdict(set)
    for offset in range(8, len(history), HIST_SIZE):
        year = struct.unpack_from("<H", history, offset)[0]
        if not 1990 <= year <= 2200:
            continue
        top3 = tuple(struct.unpack_from("<I", history, offset+k)[0] for k in (4,30,56))
        if min(top3)>0 and max(top3)<0xffffffff and len(set(top3))==3:
            index[top3].add(year)
    matched = defaultdict(set)
    start = 0
    while (offset := news.find(NEWS_PREFIX, start)) >= 0:
        start = offset + 1
        data_at = offset + len(NEWS_PREFIX)
        if data_at + RANK_BLOCK.size > len(news):
            continue
        refs = RANK_BLOCK.unpack_from(news, data_at)
        if len(set(refs)) != RANK_COUNT or min(refs)<=0 or max(refs)>=0xffffffff:
            continue
        years = index.get(refs[:3], set())
        if len(years) != 1:
            continue
        matched[(next(iter(years)), refs)].add(offset)
    return [{"year":y,"refs":r,"copies":len(o),"offsets":sorted(o)}
            for (y,r),o in matched.items()]

def _reader():
    import fmsave
    if fmsave.__version__ != "0.26.3":
        raise RuntimeError("Unsupported fmsave version; use requirements.txt")
    return fmsave

def _age(birth, when):
    return when.year-birth.year-((when.month,when.day)<(birth.month,birth.day))

def read_rankings(save_path: str | Path) -> dict:
    fmsave = _reader()
    path = Path(save_path).resolve(strict=True)
    if path.suffix.casefold() != '.fm': raise ValueError('Expected .fm save')
    before=path.stat()
    return _read_rankings(path, before)


def _read_rankings(path, before):
    fmsave=_reader()
    from fmsave._container import read_section
    def unchanged():
        after=path.stat()
        if (before.st_size,before.st_mtime_ns,before.st_ino)!=(after.st_size,after.st_mtime_ns,after.st_ino):
            raise ValueError('Save changed during read')
    with fmsave.open(path) as save:
        info = save.info
        if info.game != "FM27" or str(info.build) != BUILD:
            raise ValueError("Unsupported FM build")
        news=read_section(save._container_index, "news")
        history=read_section(save._container_index,"award_year_hist_dt")
        found=candidates(news, history)
        result={"game_date":info.game_date.isoformat(), "build":BUILD,
                "source":"FM27 native news + award history", "rankings":[],
                "status":"NO_VERIFIED_RANKING"}
        if not found:
            unchanged()
            return result
        records=save._context.player_records()
        ids={}
        for candidate in found:
            for ref in candidate["refs"]:
                pos=records.position_by_pindex.get(ref-1)
                if pos is not None:
                    ids[ref]=records.uids[pos]
        wanted=set(ids.values())
        players={p.uid:p for p in save.players() if p.uid in wanted}
        valid=defaultdict(list)
        for candidate in found:
            year=candidate["year"]
            cutoff=date(year,3,31) # age screen for annual youth award
            if year>info.game_date.year:
                continue
            rows=[]
            for rank,ref in enumerate(candidate["refs"],1):
                player=players.get(ids.get(ref))
                if (player is None or not player.name or not player.unique_id or
                    not player.birth_date or not 14<=_age(player.birth_date, cutoff)<=20):
                    break
                rows.append(dict(rank=rank,player_uid=player.unique_id,
                    reader_opening_uid=player.uid,person_selector=ref,name=player.name,
                    club=player.club_name,club_uid=player.club_uid,
                    age_march31=_age(player.birth_date,cutoff),current_ability=player.ability.current,
                    potential_ability=player.ability.potential,
                    positions=list(player.natural_positions)))
            if len(rows)!=RANK_COUNT or len({p["player_uid"] for p in rows})!=RANK_COUNT:
                continue
            fingerprint=hashlib.sha256(struct.pack("<H50I",year,*candidate["refs"])).hexdigest()
            valid[year].append(dict(year=year, copies=candidate["copies"],
                fingerprint=fingerprint, rows=rows))
        if any(len(v)!=1 for v in valid.values()):
            raise ValueError("Conflicting youth rankings for the same year")
        result["rankings"]=[v[0] for _,v in sorted(valid.items())]
        if result["rankings"]:
            result["status"]="CROSS_MATCHED_50"
        unchanged()
        return result

SCHEMA="""CREATE TABLE IF NOT EXISTS leo_nxgn_awards_v1 (
 career TEXT NOT NULL, award_year INTEGER NOT NULL, rank INTEGER NOT NULL CHECK(rank BETWEEN 1 AND 50),
 player_uid INTEGER NOT NULL, name TEXT NOT NULL, club TEXT, club_uid INTEGER,
 age_march31 INTEGER, ca_at_capture INTEGER, pa_at_capture INTEGER,
 captured_game_date TEXT NOT NULL, fingerprint TEXT NOT NULL, evidence TEXT NOT NULL,
 PRIMARY KEY(career,award_year,rank), UNIQUE(career,award_year,player_uid)
)"""

def archive(db: sqlite3.Connection, career: str, data: dict) -> int:
    """Save once per career/year. Never overwrite a contradictory ranking."""
    if not career or data.get("status")!="CROSS_MATCHED_50":
        return 0
    inserted=0
    with db:
        db.execute(SCHEMA)
        for ranking in data["rankings"]:
            year=ranking["year"]; rows=ranking["rows"]; fp=ranking["fingerprint"]
            if len(rows)!=50 or [p["rank"] for p in rows]!=list(range(1,51)):
                raise ValueError("Incomplete ranking")
            existing=db.execute("SELECT rank,player_uid,fingerprint FROM leo_nxgn_awards_v1 WHERE career=? AND award_year=? ORDER BY rank",(career,year)).fetchall()
            desired=[(p["rank"],p["player_uid"],fp) for p in rows]
            if existing:
                if existing != desired: raise ValueError("Conflicting archived ranking; not overwritten")
                continue
            db.executemany("INSERT INTO leo_nxgn_awards_v1 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",[
                (career,year,p["rank"],p["player_uid"],p["name"],p["club"],p["club_uid"],
                 p["age_march31"],p["current_ability"],p["potential_ability"],
                 data["game_date"],fp,data["source"]) for p in rows])
            inserted+=len(rows)
    return inserted

def self_test():
    refs=tuple(range(1000,1050)); record=bytearray(HIST_SIZE)
    struct.pack_into("<H",record,0,2029)
    for off,ref in zip((4,30,56),refs): struct.pack_into("<I",record,off,ref)
    hist=HIST_HEADER+record; raw=b"\x03\x01tad."+NEWS_PREFIX+RANK_BLOCK.pack(*refs)
    assert candidates(raw,hist)[0]["refs"]==refs
    assert candidates(raw+raw,hist)[0]["copies"]==2
    assert candidates(raw,b"".join([HIST_HEADER,bytes(HIST_SIZE)]))==[]
    assert candidates(raw[:-1],hist)==[]
    try: candidates(raw,hist[:-1])
    except ValueError: pass
    else: raise AssertionError("Truncated award history accepted")
    d={"status":"CROSS_MATCHED_50","game_date":"2029-03-31","source":"test","rankings":[
      {"year":2029,"fingerprint":"test","rows":[dict(rank=j,player_uid=r,name=str(r),club=None,club_uid=None,
      age_march31=18,current_ability=100,potential_ability=150) for j,r in enumerate(refs,1)]}]}
    with sqlite3.connect(":memory:") as c:
        assert archive(c,"test",d)==50 and archive(c,"test",d)==0
        assert c.execute("SELECT count(*) FROM leo_nxgn_awards_v1").fetchone()[0]==50
        d["rankings"][0]["fingerprint"]="conflict"
        try: archive(c,"test",d)
        except ValueError: pass
        else: raise AssertionError("Conflicting ranking accepted")
    print("NXGN self-test: 8 checks passed")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("save",nargs="?")
    parser.add_argument("--self-test",action="store_true")
    parser.add_argument("--summary",action="store_true",help="Print only status and year/count, without names or IDs")
    parser.add_argument("--archive-db",type=Path)
    parser.add_argument("--career",help="Explicit existing career scope; required for SQL archive")
    args=parser.parse_args()
    if args.self_test: self_test()
    if not args.save: return
    data=read_rankings(args.save)
    if args.archive_db:
        if not args.career: parser.error("--archive-db requires --career")
        if not args.archive_db.is_file(): parser.error("Existing database required")
        with sqlite3.connect(args.archive_db,timeout=3) as db:
            data["archived"]=archive(db,args.career,data)
    if args.summary:
        data={"status":data["status"],"rankings":[{"year":x["year"],"count":len(x["rows"])} for x in data["rankings"]]}
    print(json.dumps(data,ensure_ascii=False,indent=2))
if __name__=="__main__":
    main()
