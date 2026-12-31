"""Read-only Save / MatchLens identity evidence. No automatic career merge."""
from collections import defaultdict, Counter
from pathlib import Path
from datetime import date
import argparse, json, unicodedata


def positive(value):
    return type(value) is int and value > 0


def norm(value):
    return unicodedata.normalize("NFC",value or "").casefold().strip()


def unique_index(rows, attr):
    index=defaultdict(list)
    for row in rows:
        value=getattr(row,attr,None)
        if positive(value):
            index[value].append(row)
    return {k:v[0] for k,v in index.items() if len(v)==1}


def compare(archive, players, clubs, fixtures, career_id, save_date):
    day=date.fromisoformat(str(archive['date']))
    if not positive(career_id) or day > date.fromisoformat(str(save_date)):
        raise ValueError('CAREER_METADATA_OR_DATE_UNVERIFIED')
    live=archive['players']; native=unique_index(players,'unique_id'); joins=unique_index(players,'uid')
    counts=Counter(x.get('uid') for x in live); matches=[]; unresolved=[]
    for row in live:
        uid=row.get('uid'); player=native.get(uid) if positive(uid) and counts[uid]==1 else None
        if player is None or joins.get(getattr(player,'uid',None)) is not player:
            unresolved.append({'match_uid':uid,'reason':'MISSING_OR_AMBIGUOUS_NATIVE_ID'});continue
        names={norm(getattr(player,k,None)) for k in ('name','full_name','common_name')}
        if not norm(row.get('name')) or norm(row['name']) not in names:
            unresolved.append({'match_uid':uid,'reason':'NAME_MISMATCH'});continue
        observed=row.get('date_of_birth'); dob_status='UNAVAILABLE'
        if observed:
            try: archive_dob=date.fromisoformat(observed)
            except (TypeError,ValueError):
                unresolved.append({'match_uid':uid,'reason':'UNRECOGNIZED_MATCH_BIRTH_DATE'});continue
            saved_dob=getattr(player,'birth_date',None)
            if saved_dob is not None and archive_dob!=saved_dob:
                unresolved.append({'match_uid':uid,'reason':'BIRTH_DATE_MISMATCH'});continue
            if saved_dob is not None:dob_status='EXACT'
        matches.append({'match_uid':uid,'save_join_uid':player.uid,'native_unique_id':player.unique_id,'side':row['side'],'slot':row['slot'],'birth_date_evidence':dob_status})
    club_index=unique_index(clubs,'unique_id'); club_joins=unique_index(clubs,'uid')
    h,a=(archive['teams'][s] for s in ('home','away'))
    hc,ac=(club_index.get(x.get('clubUid')) for x in (h,a))
    fixture_status='CLUB_IDENTITY_UNVERIFIED'; fixture=None
    if hc is not None and ac is not None and hc is not ac and club_joins.get(hc.uid) is hc and club_joins.get(ac.uid) is ac:
        candidates=[f for f in fixtures if str(f.date)==str(day) and f.home_club_uid==hc.uid and f.away_club_uid==ac.uid]
        if len(candidates)==1:
            f=candidates[0]
            fixture={'home_club_uid':hc.uid,'away_club_uid':ac.uid,'home_team_id':f.home_team_id,'away_team_id':f.away_team_id,'competition_id':f.competition_id}
            if not f.played:fixture_status='FIXTURE_NOT_PLAYED_IN_SAVE'
            elif (f.home_goals,f.away_goals)!=(h.get('goals'),a.get('goals')):fixture_status='SCORE_MISMATCH'
            else:fixture_status='FIXTURE_AND_SCORE_MATCH'
        else:fixture_status='MISSING_OR_AMBIGUOUS_FIXTURE'
    return {'schema':'leo.fusion.match-identity.v1','career_id_from_save':career_id,'career_binding':'NOT_INDEPENDENTLY_PROVEN','date':str(day),
            'fixture_status':fixture_status,'fixture':fixture,'matched':matches,'unresolved':unresolved,
            'identity_evidence':'native unique ID and normalized exact name; birth date cross-checked whenever present',
            'ready_for_automatic_career_merge':False}


def read(save, paths):
    import fmsave
    from fmlens_archive import read_capture
    save=Path(save).resolve(strict=True)
    def sig(p):
        st=p.stat();return (st.st_size,st.st_mtime_ns,st.st_dev,st.st_ino)
    before=sig(save); archives=[]
    for path in paths:
        p=Path(path).resolve(strict=True);s=sig(p);a=read_capture(p)
        if sig(p)!=s:raise ValueError('ARCHIVE_CHANGED_DURING_READ')
        archives.append(a)
    if fmsave.__version__!='0.26.3':raise ValueError('UNTESTED_FMSAVE_VERSION')
    with fmsave.open(save) as fm:
        if str(fm.info.build)!='27.2.1+2536568':raise ValueError('UNTESTED_CROSS_SOURCE_BUILD')
        players=fm.players();clubs=fm.clubs();fixtures=fm.fixtures()
        out=[compare(a,players,clubs,fixtures,fm.info.career_id,fm.info.game_date) for a in archives]
    if sig(save)!=before:raise ValueError('SAVE_CHANGED_DURING_READ')
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--save',required=True,type=Path);p.add_argument('--archive',required=True,nargs='+',type=Path);a=p.parse_args()
    r=read(a.save,a.archive)
    print(json.dumps([{'date':x['date'],'fixture_status':x['fixture_status'],'matched':len(x['matched']),'unresolved':len(x['unresolved']),'automatic_career_merge':x['ready_for_automatic_career_merge']}for x in r],indent=2))

if __name__=='__main__':main()
