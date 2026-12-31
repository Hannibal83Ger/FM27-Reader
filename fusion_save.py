"""LEO Fusion Reader: checked, read-only save projection for fmsave 0.26.3."""
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from threading import RLock
import argparse
import json

VERSION = "0.26.3"
BUILD = "27.2.1+2536568"
BASE = tuple(bytes.fromhex(x) for x in ("080502", "090502", "0a0502"))
ADDITIONAL = bytes.fromhex("0b0502")
LOCK = RLock()


def compatible_layout(base, schema, build, version):
    if (version == VERSION and str(build) == BUILD and schema == 27
            and tuple(getattr(base, "taker_markers", ())) == BASE
            and getattr(base, "taker_list_count", None) == 10):
        return replace(base, taker_markers=(*BASE, ADDITIONAL))
    return base


@contextmanager
def checked_layout(package):
    if package.__version__ != VERSION:
        raise ValueError("Unsupported fmsave version")
    from fmsave import _save
    with LOCK:
        original = _save.find_tactics_layout
        def choose(schema, build):
            return compatible_layout(original(schema, build), schema, build, package.__version__)
        _save.find_tactics_layout = choose
        try:
            yield
        finally:
            _save.find_tactics_layout = original


def projection(save, club_uid, team_id):
    import fmsave
    path = Path(save).resolve(strict=True)
    if path.suffix.lower() != ".fm":
        raise ValueError("Expected a local .fm file")
    def signature():
        st = path.stat()
        return (st.st_size, st.st_mtime_ns, st.st_dev, st.st_ino)
    before = signature()
    with checked_layout(fmsave), fmsave.open(path) as game:
        if str(game.info.build) != BUILD:
            raise ValueError("Save build not independently layout-tested")
        def scoped(rows):
            return [r for r in rows if r.club_uid == club_uid and r.team_id == team_id]
        tactics = scoped(game.tactics())
        selections = scoped(game.selections())
        standards = scoped(game.set_pieces())
        if not tactics or not selections:
            raise ValueError("Requested club/team not confirmed by stored data")
        result = {"reader": VERSION, "build": BUILD, "scope": "stored, not live/active",
                  "tactics": len(tactics), "selection_rows": len(selections),
                  "set_piece_rows": len(standards), "upstream_known_build": bool(game.info.known_build)}
    if signature() != before:
        raise ValueError("Save changed during read")
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--save", required=True, type=Path)
    p.add_argument("--club-uid", required=True, type=int)
    p.add_argument("--team-id", required=True, type=int)
    a = p.parse_args()
    print(json.dumps(projection(a.save, a.club_uid, a.team_id), indent=2))


if __name__ == "__main__":
    main()
