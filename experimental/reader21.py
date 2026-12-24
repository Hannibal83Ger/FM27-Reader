"""QA-only reader extensions. A pinned fmsave 0.24 process prepares a separate snapshot.
The current 0.20 vendor remains untouched: 0.24 fails the current tactics adapter.
Do not treat raw fields or external reader layout checks as game/UI validation.
No FM writes, no memory access, no implicit career-key migration, no background refresh.
"""
from pathlib import Path
from collections import Counter
from hashlib import sha256
import json,sys,os

SCHEMA='leo.reader-extensions.21.v1'
WHEEL_SHA='16889c428524e3d8e2321662f1d2052d0c3d5def967f30d32e48aa1b227461b8'

def stamp(path):
    p=Path(path).resolve(strict=True);s=p.stat();return [s.st_size,s.st_mtime_ns]

def hash_file(path):
    with Path(path).open('rb') as f:return sha256(f.read()).hexdigest()

def report_sha(x):
    return sha256(json.dumps({k:v for k,v in x.items() if k!='integrity_sha256'},sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()).hexdigest()

def read_extension(source, ident, baseline, comparison, wheel):
    """Both comparison packets are locally produced evidence, not supplied by this repository."""
    wheel=Path(wheel).resolve(strict=True)
    if wheel.suffix!='.whl' or hash_file(wheel)!=WHEEL_SHA or 'fmsave' in sys.modules:raise ValueError('WHEEL_OR_PROCESS_GATE')
    sys.path.insert(0,str(wheel))
    import fmsave
    if not Path(fmsave.__file__).is_relative_to(wheel):raise ValueError('UNEXPECTED_VENDOR')
    if fmsave.__version__!='0.24.0':raise ValueError('REQUIRES_FMSAVE_0.24.0_SEPARATE_ENVIRONMENT')
    source=Path(source).resolve(strict=True);before=stamp(source);a,b=baseline,comparison
    if a['version']!='0.20.0' or b['version']!='0.24.0' or a['scope']!=ident or b['scope']!=ident:raise ValueError('COMPARISON_SCOPE_MISMATCH')
    if not a['source_unchanged'] or not b['source_unchanged'] or a['source_before']!=before or b['source_before']!=before:raise ValueError('SOURCE_SIGNATURE_MISMATCH')
    if a['players']['roster']!=b['players']['roster'] or a['fixtures']!=b['fixtures'] or a['history']['identity_fields']!=b['history']['identity_fields']:raise ValueError('CORE_CONCORDANCE_FAILED')
    if 'snapshot_adapter' not in a or b['errors'].get('snapshot_adapter',{}).get('type')!='ReaderCheckError':raise ValueError('EXPECTED_GATE_EVIDENCE_MISSING')
    ci,ti=ident['club_uid'],ident['team_id']; errors={}
    result={'schema':SCHEMA,'scope':ident,'source_signature':before,'reader':fmsave.__version__,'wheel_sha256':WHEEL_SHA,'tactics_gate':'FAILED_KEEP_0.20','quality':'TEST / COMMUNITY: structural decoding only; separate pinned source','comparison':{'baseline_players':a['players']['all_rows'],'new_players':b['players']['all_rows'],'baseline_named':a['players']['all_named'],'new_named':b['players']['all_named'],'roster_concordant':len(b['players']['roster']),'fixtures_concordant':b['fixtures']['scoped_rows'],'managed_history_concordant':b['history']['managed_rows']},'errors':errors}
    def opt(key,fn):
        try:result[key]=fn()
        except Exception as e:errors[key]=type(e).__name__;result[key]=None
    with fmsave.open(source) as fm:
        if str(fm.info.build)!=ident['build'] or str(fm.info.game_date)!=ident['date']:raise ValueError('SOURCE_SCOPE_MISMATCH')
        cid=getattr(fm.info,'career_id',None)
        result['native_career_id']=cid if type(cid) is int and cid>0 else None
        result['known_build']=bool(fm.info.known_build)
        players=fm.players();managed=[p for p in players if p.club_uid==ci and p.team_slot==0 and p.team_id==ti and p.name and type(p.uid) is int and p.uid>0]
        if len(managed)!=len({p.uid for p in managed}) or set(str(p.uid) for p in managed)!=set(b['players']['roster']):raise ValueError('ROSTER_IDENTITY_MISMATCH')
        uidmap={p.uid:p for p in managed}
        result['raw_fatigue']=[{'player_uid':p.uid,'native_uid':p.unique_id,'player_name':p.name,'raw':p.raw_fatigue if type(p.raw_fatigue) is int else None} for p in managed]
        def gk_stats():
            rows=[]
            for s in fm.player_season_stats():
                p=uidmap.get(s.player_uid)
                if p is None or s.player_name!=p.name or s.club_uid!=ci or s.team_id!=ti or s.team_slot!=0:continue
                if s.penalties_faced is None and s.penalties_saved is None:continue
                rows.append({'player_uid':s.player_uid,'native_uid':p.unique_id,'name':p.name,'kind':s.kind.value,'penalties_faced':s.penalties_faced,'penalties_saved':s.penalties_saved,'clearances':s.clearances,'tackles_attempted':s.tackles_attempted,'tackles_completed':s.tackles_completed})
            keys=Counter((x['player_uid'],x['kind']) for x in rows)
            if any(n!=1 for n in keys.values()):raise ValueError('AMBIGUOUS_GK_SCOPE')
            return rows
        opt('gk_penalties',gk_stats)
        def training():
            teams=[]
            for t in fm.training():
                if t.club_uid!=ci:continue
                weeks=[]
                for w in t.weeks:
                    days=[{'date':str(d.day) if d.day is not None else None,'sessions':[{'raw':s.raw,'label':None if s.label.name=='UNKNOWN' else s.label.name} for s in d.sessions]} for d in w.days]
                    weeks.append({'start':str(w.week_start) if w.week_start is not None else None,'schedule_name':w.schedule_name,'days':days})
                teams.append({'team_id':t.team_id,'team_slot':t.team_slot,'weeks':weeks})
            if len(teams)!=len({t['team_id'] for t in teams}):raise ValueError('AMBIGUOUS_TRAINING_TEAMS')
            return teams
        opt('training',training)
        opt('mentoring',lambda:[{'team_id':g.team_id,'team_slot':g.team_slot,'group_number':g.group_number,'label':g.label,'member_uids':list(g.member_uids),'member_names':list(g.member_names)} for g in fm.mentoring() if g.club_uid==ci])
        opt('reader_availability',lambda:{k:(v if isinstance(v,str) else v.value) for k,v in fm.reader_availability().items()})
    if stamp(source)!=before:raise ValueError('SOURCE_CHANGED_WHILE_READING')
    result['integrity_sha256']=report_sha(result)
    return result

def validate_report(report, source, scope):
    return report.get('schema')==SCHEMA and report.get('reader')=='0.24.0' and report.get('wheel_sha256')==WHEEL_SHA and report.get('integrity_sha256')==report_sha(report) and report.get('scope')==scope and report.get('source_signature')==stamp(source)

def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wheel',required=True,type=Path);parser.add_argument('--save',required=True,type=Path);parser.add_argument('--baseline',required=True,type=Path);parser.add_argument('--comparison',required=True,type=Path)
    a=parser.parse_args();b=json.loads(a.baseline.read_text('utf8'));c=json.loads(a.comparison.read_text('utf8'))
    print(json.dumps(read_extension(a.save,b['scope'],b,c,a.wheel),ensure_ascii=False,allow_nan=False))
if __name__=='__main__':main()
