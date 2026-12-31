"""Read-only FM27 individual training evidence, pinned build and fmsave version.
Controlled same-build public reference: https://github.com/rhiever/fmsave/issues/151
Raw fields remain visible; only the explicitly witnessed codes receive candidate labels.
No live-memory reads, save writes, or guesses for UI ratings/workload.
"""
from pathlib import Path
from threading import RLock
from collections import Counter
import argparse,json,struct

BUILD='27.2.1+2536568'
VERSION='0.26.3'
UNSET_DATE=struct.pack('<HH',1,1900)
TRAILER=UNSET_DATE+b'\0'+UNSET_DATE*2+b'\xff'
INTENSITY={0:'half',1:'normal',2:'double',255:'automatic'}
FOCUS_LABELS={9:'Quickness',12:'Endurance',23:'Passing',255:'None'}
OOP_LABELS={4:'Centre Forward',50:'None'}
IP_LABELS={47:'Target Forward'}
LOCK=RLock()


def training_anchor(data,start,stop):
    if not isinstance(stop,int) or not 0<=start<stop<=len(data):return None
    at=start+10;found=[]
    while (t:=data.find(TRAILER,at,stop))>=0:
        at=t+len(TRAILER)
        npos=t+len(TRAILER)+1;begin=npos+4
        if begin>stop-12:continue
        n=struct.unpack_from('<I',data,npos)[0]
        if n>stop-12-begin:continue
        if n:
            try:name=data[begin:begin+n].decode('utf8')
            except UnicodeDecodeError:continue
            if not name.isprintable():continue
        found.append(t)
        if len(found)>1:return None
    return found[0] if found else None


def decode_record(data,record,start,stop):
    t=training_anchor(data,start,stop)
    empty={'status':'TRAINING_ANCHOR_UNAVAILABLE','intensity_raw':None,'weaker_foot':None,'focus':None,'oop_role':None,'ip_entries':None,'trait_training':None}
    if t is None or t-58<start:return empty
    result=dict(empty,status='STRUCTURAL_CANDIDATE',intensity_raw=data[t-15],weaker_foot=bool(data[t-10]&0x20))
    # Position-training list: counted variable-length prefix + fixed lead-in, exact entry markers.
    if record+133 <= t:
        n=struct.unpack_from('<I',data,record+129)[0]
        j=record+133+n+15
        if n<=4096 and j+3<=t-33 and data[j:j+2]==b'\x01\x02':
            count=data[j+2]
            if count<=32 and j+3+24*count<=t-33 and all(data[j+3+24*i:j+5+24*i]==b'\x04\x05' for i in range(count)):
                entries=[]
                for i in range(count):
                    off=j+3+24*i;role=struct.unpack_from('<h',data,off+8)[0];flag=data[off+18]
                    active=flag==0x3b and role>=0
                    entries.append({'index':i,'role_raw':role,'state_raw':flag,'explicit_role_candidate':active,'known_role_label':IP_LABELS.get(role) if active else None,'raw_record_hex':data[off:off+24].hex()})
                result['ip_entries']=entries
    blocks=[n for n in (45,58) if data[t-n:t-n+2]==b'\x01\x03' and data[t-32]==2 and data[t-n+12]==int(n==58) and data[t-n+13]==(1 if n==58 else 2)]
    if len(blocks)==1:
        size=blocks[0];j=t-size;raw=data[j+2]
        if raw<=32 or raw==255:
            result['focus']={'raw':raw,'known_label':FOCUS_LABELS.get(raw),'previous_raw':data[j+9],'start_date_raw_hex':data[j+5:j+9].hex()}
            if size==58 and data[j+18:j+20]==b'\x00\x00':
                oop=struct.unpack_from('<h',data,j+20)[0]
                result['oop_role']={'raw':oop,'known_label':OOP_LABELS.get(oop),'previous_raw':struct.unpack_from('<h',data,j+22)[0],'start_date_raw_hex':data[j+14:j+18].hex()}
            # Exact documented positive direction/record framing only. Do not infer absence from a trailing zero.
            if j-8>=start and data[j-8:j-6]==b'\x01\x01' and data[j-5:j-3]==b'\x00\x00' and data[j-1]==0 and data[j-6]<=63:
                trait=data[j-6]
                result['trait_training']={'raw':trait,'known_label':'Plays One-Twos' if trait==20 else None,'direction_raw':1,'coach_reference_raw':struct.unpack_from('<H',data,j-3)[0]}
    elif not blocks and data[t-33]==0 and data[t-32]==2:
        result['focus_block_state']='ABSENT_STRUCTURAL_MARKER'
    if result['focus'] is None and 'focus_block_state' not in result:result['focus_block_state']='UNRESOLVED'
    return result


def read(save_path,club_uid,include_loans=False):
    import fmsave
    from fmsave.readers import players as impl
    if fmsave.__version__!=VERSION:raise ValueError('UNTESTED_FMSAVE_VERSION')
    if type(club_uid)is not int or club_uid<=0:raise ValueError('EXPLICIT_CLUB_UID_REQUIRED')
    path=Path(save_path).resolve(strict=True)
    if path.suffix.casefold()!='.fm':raise ValueError('EXPECTED_SAVE')
    def sig():
        x=path.stat();return (x.st_size,x.st_mtime_ns,x.st_dev,x.st_ino)
    before=sig();rows=[]
    with LOCK, fmsave.open(path) as fm:
        if str(fm.info.build)!=BUILD or fm.info.game!='FM27':raise ValueError('UNTESTED_TRAINING_BUILD')
        original=impl.PlayerDecoder.decode
        def observe(self,data,offset,end,**kw):
            p,c=original(self,data,offset,end,**kw)
            if p.club_uid==club_uid or (include_loans and p.loan_parent_club_uid==club_uid):
                if p.unique_id and p.name:
                    raw=decode_record(data,offset,offset+self.layout.decode_extent,self.person_decoder.last_block_start)
                    if raw['status']=='STRUCTURAL_CANDIDATE' and (INTENSITY.get(raw['intensity_raw'])!=p.individual_training_intensity or raw['weaker_foot']!=p.weaker_foot_training):
                        raw={'status':'UPSTREAM_CROSSCHECK_MISMATCH'}
                    rows.append({'save_join_uid':p.uid,'native_unique_id':p.unique_id,'name':p.name,'team_slot':p.team_slot,'club_uid':p.club_uid,'loan_parent_club_uid':p.loan_parent_club_uid,'intensity':p.individual_training_intensity,'upstream_weaker_foot':p.weaker_foot_training,'training':raw})
            return p,c
        impl.PlayerDecoder.decode=observe
        try:fm.players()
        finally:impl.PlayerDecoder.decode=original
        career=fm.info.career_id;day=str(fm.info.game_date)
    if sig()!=before:raise ValueError('SAVE_CHANGED_DURING_READ')
    if not rows or len(rows)!=len({p['native_unique_id']for p in rows}):raise ValueError('CLUB_SCOPE_EMPTY_OR_AMBIGUOUS')
    return {'reader':'LEO Fusion individual training v1','source_build':BUILD,'career_id_from_save':career,'game_date':day,'scope_club_uid':club_uid,'quality':'STRUCTURAL_CANDIDATE / public same-build controlled reference; not UI verified in this save','rows':rows}


def summary(result):
    rows=result['rows'];return {'scope_players':len(rows),'intensity_available':sum(x['intensity'] is not None for x in rows),'weaker_foot_available':sum(x['upstream_weaker_foot'] is not None for x in rows),'training_anchor_status':dict(Counter(x['training']['status']for x in rows)),'ip_entries_available':sum(x['training'].get('ip_entries') is not None for x in rows),'focus_raw_available':sum(x['training'].get('focus') is not None for x in rows),'oop_raw_available':sum(x['training'].get('oop_role') is not None for x in rows),'trait_candidate_available':sum(x['training'].get('trait_training') is not None for x in rows),'quality':result['quality']}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('save',type=Path);p.add_argument('--club-uid',type=int,required=True);p.add_argument('--include-loans',action='store_true');p.add_argument('--details',action='store_true');a=p.parse_args();d=read(a.save,a.club_uid,a.include_loans);print(json.dumps(d if a.details else summary(d),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
