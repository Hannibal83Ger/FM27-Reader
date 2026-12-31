"""Opt-in MatchLens v0.9.2 / FMLENS 2.13 rating-research decoder.
Source: osnsyc/FMMatchLens v0.9.2 ArchiveFrameCodec, RealtimeTickFrame.PackStats,
frontend/archiveParser.ts. These are captured internal model inputs, NOT a proof of
rating weights, true game mechanics, or meanings of fields named Candidate.
"""
from __future__ import annotations
import argparse,math,struct,json,sys
from pathlib import Path
from collections import Counter

STAT_FIELDS=tuple('OpenPlayXa PenaltyAttempts DefensiveBlocksCandidate PenaltiesFaced PenaltiesSaved ChancesCreated YellowCards RedCards OpenPlayKeyPasses ErrorsLeadingToShotOrGoalCandidate TeamGoalsWhileOnPitchCandidate TeamConcededWhileOnPitchCandidate PossessionWonCandidate CrossAttemptsTypeOne CrossAttemptsTypeTwo CrossCompletionsTypeOne CrossCompletionsTypeTwo GoalsConceded Offsides HeadersLost PossessionLost PressesAttempted PressesWon ShortPassesAttemptedCandidate LongPassesAttemptedCandidate ShortPassesCompletedCandidate LongPassesCompletedCandidate ShotsOutsideBox Sprints'.split())
STAT_FIELDS=tuple(n[0].lower()+n[1:] for n in STAT_FIELDS)
PLAYER_MASK=((1<<23)-1)&~((1<<10)|(1<<12)|(1<<17))
INT_FIELDS={1:'internalW25',2:'internalW24',9:'rawInternalRating',16:'totalEligibleDuration'}
SIGNED_FIELDS={3:'specialW2C',4:'specialW2D',5:'specialW2E',14:'specialConditionA',15:'specialConditionB'}
BYTE_FIELDS={6:'specialW2F',7:'specialW30',8:'specialW31',19:'teamAEventCounterCandidate',20:'teamBEventCounterCandidate',21:'teamAEventAdjustmentCandidate',22:'teamBEventAdjustmentCandidate'}
XOR_FIELDS={11:'inPossessionRoleDuty',13:'outOfPossessionRoleDuty'}

def check(test):
    if not test:raise ValueError('MatchLens rating research: invalid or incomplete wire data')

def uint(r,bits):
    val=r.u();check(0<=val<1<<bits);return val

def decode_stats(raw):
    check(len(raw)==36);values=struct.unpack('<f22B4h2B',raw);check(math.isfinite(values[0]));return dict(zip(STAT_FIELDS,values,strict=True))

def read_model(r):
    baseline=r.v();h,a=r.unpack('ff');check(0<=baseline<=10000 and math.isfinite(h) and math.isfinite(a) and r.i==len(r.data));return dict(activeBaseline=baseline,homeBackgroundInput=h,awayBackgroundInput=a)

class RatingResearch:
    """One instance per independent chunk, previous player matched by index AND slot."""
    def __init__(self,model):self.model=model;self.prev_match=None;self.prev_players=[]
    def read(self,r,players):
        flag=r.b();check(flag in (0,1))
        if not flag:
            self.prev_match=None;self.prev_players=[]
            for p in players:p.pop('ratingResearch',None)
            return None
        check(self.model is not None)
        mask=uint(r,3);prior=self.prev_match;check(prior is not None or mask==7)
        old=prior or dict(ratingBaseCondition=0,matchPhase=0,eventRewardBranch=0)
        match=dict(ratingBaseCondition=old['ratingBaseCondition']^uint(r,32) if mask&1 else old['ratingBaseCondition'],matchPhase=r.b() if mask&2 else old['matchPhase'],eventRewardBranch=r.b() if mask&4 else old['eventRewardBranch'])
        updated=[]
        for i,p in enumerate(players):
            prior=self.prev_players[i][1] if i<len(self.prev_players) and self.prev_players[i][0]==p['slot'] else None
            mask=uint(r,23);check(mask&~PLAYER_MASK==0 and (prior is not None or mask==PLAYER_MASK))
            if not mask and prior is not None:
                val=prior
            else:
                val=prior.copy() if prior else {};packed=bytes.fromhex(prior['statsPackedHex']) if prior else bytes(36)
                if mask&1:
                    changed=uint(r,36);new=bytearray(packed)
                    while changed:
                        j=(changed&-changed).bit_length()-1;changed&=changed-1;new[j]^=r.b()
                    packed=bytes(new);val['statsPackedHex']=packed.hex();val['stats']=decode_stats(packed)
                for bit in (1,2,3,4,5,6,7,8,9,11,13,14,15,16,18,19,20,21,22):
                    if not mask&(1<<bit):continue
                    if bit in INT_FIELDS:
                        k=INT_FIELDS[bit];v=val.get(k,0)+r.v();check(-2147483648<=v<=2147483647);val[k]=v
                    elif bit in SIGNED_FIELDS:
                        v=r.b();val[SIGNED_FIELDS[bit]]=v-256 if v>=128 else v
                    elif bit in BYTE_FIELDS:val[BYTE_FIELDS[bit]]=r.b()
                    elif bit in XOR_FIELDS:
                        k=XOR_FIELDS[bit];val[k]=hex(int(val.get(k,'0x0'),16)^uint(r,64))
                    elif bit==18:
                        records=val.get('ratingEventsRawHex',());common,tail=uint(r,14),uint(r,14);check(common<=len(records) and common+tail<=4096)
                        val['ratingEventsRawHex']=tuple(records[:common])+tuple(r.take(16).hex() for _ in range(tail))
            updated.append((p['slot'],val));p['ratingResearch']=val
        self.prev_players=updated;self.prev_match=match
        return match

def iter_rating_frames(path,*,start=None,end=None):
    """Yield isolated raw rating observations from complete 2.13 archives.
    Caller must exhaust the iterator for final-index validation. Match-local IDs
    stay distinct from native player UID and no career merge is attempted.
    """
    import fmlens_archive as wire
    model=None;info={};frames=chunks=0;first=previous=None;final=None;match_id=None;teams=None;block_index=[]
    for kind,data in wire.records(Path(path)):
        if kind==0:match_id=data;check(bool(match_id))
        elif kind in (1,5):wire.metadata(data,info,kind==5)
        elif kind==7:check(model is None);model=read_model(data)
        elif kind==2:
            check(final is None);chunks+=1; a,b,n,chunk=data; block_index.append((a,b,chunk.record_offset,chunk.compressed_length,n))
            for row in wire.block(*data,include_rating=True,rating_model=model):
                tick,display,period,owner,z,w,l,teams,players,tail,tactics,match=row;frames+=1;check(frames<=60000 and (tick==previous+1 if previous is not None else tick in (0,1)))
                if first is None:first=tick
                previous=tick
                if match is None or (start is not None and tick<start) or (end is not None and tick>end):continue
                check(model is not None)
                identities=Counter(v['uid'] for k,v in info.items() if isinstance(k,tuple));selected=[]
                for p in players:
                    source=info.get((p['side'],p['playerId']),{});uid=source.get('uid');verified=uid and identities[uid]==1 and source.get('slot')==p['slot']
                    selected.append(dict(side=p['side'],slot=p['slot'],playerId=p['playerId'],uid=uid if verified else None,name=source.get('name') if verified else None,onPitch=p.get('onPitch'),displayedRating=p.get('rating'),ratingResearch=p['ratingResearch']))
                yield dict(matchId=match_id,tick=tick,display=display,period=period,ratingModel=model,matchRatingResearch=match,players=selected)
        elif kind==3:
            check(final is None);final=[data.u()]+[data.v() for _ in range(4)]+[data.u()];check(final[-1]==len(block_index))
            for expected in block_index:
                observed=(data.v(),data.v(),data.u(),data.u(),data.u());check(observed==expected)
            check(data.i==len(data.data))
    check(frames and teams and final==[frames,first,previous,teams['home']['goals'],teams['away']['goals'],chunks])

def summarize_rating(path,details=False):
    by_player={};frames=samples=active=0;baseline=None;last=None;first=None;positive=Counter();maximum=Counter();raw_events=0;roles=0
    for row in iter_rating_frames(path):
        frames+=1;last=row['tick'];baseline=row['ratingModel'];first=row['tick'] if first is None else first;match=row['matchRatingResearch']
        for p in row['players']:
            samples+=1;active+=bool(p['onPitch']);d=p['ratingResearch'];roles+=bool(int(d['inPossessionRoleDuty'],16) or int(d['outOfPossessionRoleDuty'],16));raw_events=max(raw_events,len(d['ratingEventsRawHex'])); by_player[(p['side'],p['playerId'],p['slot'])]=p
    for p in by_player.values():
        for k,v in p['ratingResearch']['stats'].items():
            if v>0:positive[k]+=1
            maximum[k]=v if k not in maximum else max(maximum[k],v)
    result=dict(source='MatchLens 2.13 RatingResearch; raw captured inputs, Candidate names unverified, no derived formula',status='COMPLETE_RATING_OBSERVATIONS' if frames else 'NO_RATING_OBSERVATIONS',frames=frames,firstRatingTick=first,lastRatingTick=last,playerSamples=samples,activeSamples=active,roleMaskSamples=roles,finalPlayerRows=len(by_player),positiveFinalFieldCounts=dict(positive),maxFinalFields=dict(maximum),maxRatingEventTail=raw_events,ratingModel=baseline)
    if frames:result['finalMatchRatingResearch']=match
    if details:result['players']=list(by_player.values())
    return result

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--archive',type=Path,required=True);p.add_argument('--details',action='store_true');n=p.parse_args(argv);print(json.dumps(summarize_rating(n.archive,n.details),ensure_ascii=False,allow_nan=False));return 0
if __name__=='__main__':
    sys.path.insert(0,str(Path(__file__).resolve().parent));raise SystemExit(main())
