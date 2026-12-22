# FM27-Reader 2.0

A standalone, experimental, local read-only Football Manager 27 data reader used by LEO Coach. No game or save changes, injection, network tunnel, automatic plugin installation or telemetry. No official affiliation with Sports Interactive or SEGA. [Deutsch](README.de.md)

## Coverage and limitations

- Windows x64, Game Pass / Microsoft Store build 27.2.1+2536568 (package 0.9.2701.0): the PE timestamp and image size are checked against the pinned profile before reading. Other builds are unsupported until separately verified.
- Live roster, player attributes, contract candidates, tactics in and out of possession, selection and familiarity candidates; actual live observations and separate UI spot checks were performed in private development. Raw offsets, community mappings and tactic working-copy uncertainty remain explicitly marked TEST / COMMUNITY.
- Training calendar: requires independent three-week screen evidence entered by the operator. Matching cells are evidence; additional weeks and unmapped raw codes remain candidates. Do not equate raw rest codes with vacation or infer individual training.
- External fmsave 0.22.0: read-only save projections, distinct native unique ID versus save join UID. Identity needs exact club/team, unique UID, name, and date of birth; career binding remains unverified across live and saved sources.
- FMMatchLens v0.9.2: local file archive source. Complete FMLENS2 2.13 files are preserved byte-for-byte, SHA-256 deduplicated and indexed in a local SQLite catalog. Verified records expose sampled positions and raw events including unknown types. Framing-valid semantic failures remain RAW_FRAMING_ONLY; pending or incomplete files are not imported. This is not a guarantee of full game data or a reconstruction of missed events.
- No native player/competition-ID conversion between MatchLens and saves is assumed. No claimed automatic live training, individual instructions or set-piece assignments. An experimental read is not proof of effective in-game state.

## Quick start

Python 3.12+ (3.14 tested). Optional save integration: `python -m pip install -r requirements.txt`. Source files otherwise use the standard library. Run these from the checked-out project; choose your own private local output directory, **outside the repository**. Existing output JSON files are never overwritten.

    python reader20.py --help
    python calendar20.py --help
    python uid_bridge.py --help
    python matcharchive.py --help
    python -m unittest discover -v

Live read, explicit FM process ID and native club identity (replace placeholders):

    python reader20.py --pid <FM_PID> --club "<CLUB>" --native-club-uid <UID> --out "<PRIVATE_DIR>/live.json"

Calendar witness schema: JSON object with `club` (name), `club_uid` (native integer), `team_id` (native integer), `date` (ISO game date), and `weeks` (mapping Monday ISO date to seven day arrays of three raw session codes or null). Record three distinct observed weeks manually, not inferred from the reader. A matching candidate still has TEST status.

    python calendar20.py --pid <FM_PID> --witness "<PRIVATE_DIR>/witness.json" --out "<PRIVATE_DIR>/calendar.json"

Standalone save-to-live identity correlation:

    python uid_bridge.py --save "<PRIVATE_SAVE>.fm" --live "<PRIVATE_DIR>/live.json" --save-club-uid <UID> --save-team-id <TEAM_ID> --out "<PRIVATE_DIR>/identity.json"

Alternatively `--identity-input` accepts a local JSON object containing `saved`, `live`, and `context` for direct identity-only testing. The legacy `--snapshot-db` adapter accepts the LEO snapshots schema, not arbitrary SQLite databases.

## MatchLens and integration

Install the upstream plugin separately from its pinned [v0.9.2 release](https://github.com/osnsyc/FMMatchLens/releases/tag/v0.9.2), following its own instructions. No plugin binaries or game-native assets are included here. Set an explicit source and persistent private store. The source directory is the plugin's `data/matches` folder, not the save or installation root.

    python matcharchive.py --source "<PLUGIN_MATCHES>" --store "<PRIVATE_ARCHIVE>" --fast-known
    python matcharchive.py --store "<PRIVATE_ARCHIVE>" --summary
    python matcharchive.py --store "<PRIVATE_ARCHIVE>" --report

For an application worker: `matcharchive.poll_new(source, store, min_age=30)`; use `summary_status(store)` for cheap metadata and `report(store)` for full SHA-256 verification. Run the full report on startup and periodically, not per-minute; UNCHANGED is not a fresh hash proof. A collector lock blocks simultaneous writers. Use an isolated subprocess if serving decoded frame streams concurrently. `iter_frames(store, sha256, start, end)` streams only semantically validated archives; archive-native match-local IDs are not save IDs. Explicitly keep all generated data private.

## Development and licenses

Public regression tests use invented bytes and identities only. Private live development verified actual capture and individual fields, but does not prove every feature/build. See [Third-party notices](THIRD_PARTY_NOTICES.md). GPL-3.0-or-later for this project and derived profiles; separately licensed MIT references retain their notices. No private captures, credentials, actual game database, compiled plugin, or proprietary assets are distributed.


### Live MatchLens HTTP (optional)

    python analysis_live.py --help
    python analysis_live.py --club-uid <NATIVE_CLUB_UID>
    python analysis_live.py --club-uid <NATIVE_CLUB_UID> --raw --out "<PRIVATE_DIR>/live-match.json"

The actual LEO adapter uses only four GET paths on fixed loopback 127.0.0.1:16726 (status, metadata, current and momentum/events). No redirects, write endpoints or remote host option. Before/after match identity and the human-controlled club are checked. The normalized projection is available through `analysis_live.capture(club_uid)`; `capture_raw(club_uid)` also preserves the returned raw endpoint values, including unknown fields and event codes. An event-label mapping is **TEST / COMMUNITY**. These are bounded, non-atomic snapshots, not the complete archive. Use the finished FMLENS2 collector for exhaustive recorded frames, and keep the raw JSON private.
