"""Read-only FM27 career identity and Hall of Fame corroboration.
No automatic merge; a 32-bit career ID can collide. Public layout evidence:
https://github.com/rhiever/fmsave/issues/209
"""
from collections import Counter,defaultdict
from datetime import date,timedelta
from pathlib import Path
import argparse,json,struct


def hall_candidates(data,career_id,game_year):
    if type(career_id)is not int or not 0<career_id<0xffffffff:return []
    needle=struct.pack('<I',career_id);i=0;rows=[]
    while (at:=data.find(needle,i))>=0:
        i=at+4
        if at<4 or at+8>len(data):continue
        day,year=struct.unpack_from('<HH',data,at-4);uid=struct.unpack_from('<I',data,at+4)[0]
        if not (1900<=year<=game_year-14 and 1<=day<=366 and 0<uid<0xffffffff):continue
        birthday=date(year,1,1)+timedelta(days=day-1)
        if birthday.year!=year:continue
        rows.append((uid,birthday.isoformat()))
    return rows


def corroborate(candidates,staff):
    buckets=defaultdict(list)
    for person in staff:
        uid=getattr(person,'unique_id',None)
        if type(uid)is int and uid>0:buckets[uid].append(person)
    counts=Counter(uid for uid,_ in candidates);exact=0;mismatch=0;staff_only=0;ambiguous=0
    for uid,birth in candidates:
        if counts[uid]!=1 or len(buckets[uid])>1:ambiguous+=1;continue
        if len(buckets[uid])!=1:continue
        person=buckets[uid][0];staff_only+=1
        if person.birth_date is None:continue
        if str(person.birth_date)==birth:exact+=1
        else:mismatch+=1
    status='HOF_CORROBORATION_NOT_ESTABLISHED'
    if exact>=100 and exact*100 >=95*(exact+mismatch):status='HOF_STRONG_CORROBORATION_NOT_IDENTITY_PROOF'
    return {'raw_candidate_pairs':len(candidates),'unique_candidate_ids':len(counts),'staff_uid_matches':staff_only,'exact_staff_uid_and_birth_date':exact,'birth_date_mismatches':mismatch,'ambiguous_pairs':ambiguous,'status':status}


def read(paths,hall=False):
    import fmsave
    from fmsave._container import read_section
    if fmsave.__version__!='0.26.3':raise ValueError('UNTESTED_FMSAVE_VERSION')
    groups={};rows=[]
    for raw_path in paths:
        p=Path(raw_path).resolve(strict=True)
        if p.suffix.casefold()!='.fm':raise ValueError('EXPECTED_SAVE')
        def sig():
            x=p.stat();return (x.st_size,x.st_mtime_ns,x.st_dev,x.st_ino)
        before=sig()
        with fmsave.open(p)as fm:
            info=fm.info;cid=info.career_id
            valid=type(cid)is int and 0<cid<0xffffffff
            group=groups.setdefault(cid,len(groups)+1)if valid else None
            record={'file_index':len(rows)+1,'game_date':str(info.game_date),'build':str(info.build),'career_group':group,'career_id_available':valid,'merge_approved':False}
            if hall:
                if valid and info.game=='FM27' and info.section_schemas.get('hall_of_fame')==10 and info.game_date:
                    raw=read_section(fm._container_index,'hall_of_fame');c=hall_candidates(raw,cid,info.game_date.year)
                    record['hall_evidence']=corroborate(c,fm.staff())
                else:record['hall_evidence']={'status':'UNVERIFIED_LAYOUT_OR_METADATA'}
        if sig()!=before:raise ValueError('SAVE_CHANGED_DURING_READ')
        rows.append(record)
    return {'files':len(rows),'groups_with_native_id':len(groups),'rows':rows,'qualification':'Each group shares a 32-bit career ID; collision or branches remain possible. Hall evidence corroborates, never auto-merges.'}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('saves',type=Path,nargs='+');p.add_argument('--hall',action='store_true',help='Cross-check raw Hall of Fame career/person pairs against staff birth dates');a=p.parse_args();print(json.dumps(read(a.saves,a.hall),indent=2))
if __name__=='__main__':main()
