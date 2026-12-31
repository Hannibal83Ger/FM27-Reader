"""Local FMMatchLens 2.13 reader. Wire reference: osnsyc/FMMatchLens v0.9.1 archiveParser.ts."""
import struct
import zlib
import math
from collections import Counter, defaultdict


def check(ok):
    if not ok:
        raise ValueError("FMMatchLens: Format, Grenzen oder Zuordnung ungueltig")


class Reader:
    def __init__(self, data):
        self.data = data
        self.i = 0

    def take(self, n):
        start = self.i
        self.i += n
        check(0 <= n and self.i <= len(self.data))
        return self.data[start:self.i]

    def unpack(self, fmt):
        return struct.unpack('<'+fmt, self.take(struct.calcsize('<'+fmt)))

    def b(self):
        self.i += 1
        return self.data[self.i-1]

    def u(self):
        n = 0
        for i in range(0, 70, 7):
            a = self.b()
            n |= (a & 127) << i
            if a < 128:
                return n
        raise ValueError('varint')

    def v(self):
        x = self.u()
        return (x >> 1) ^ -(x & 1)

    def string(self):
        return self.take(self.u()).decode('utf8')


def records(path):
    with open(path, 'rb') as f:
        r = Reader(f.read(33554433))
    check(len(r.data) <= 33554432 and r.take(12) == b'FMLENS2\0\2\0\r\0')
    n, = r.unpack('I')
    check(36 <= n <= 65536 and zlib.crc32(r.data[:n-4]) == struct.unpack('<I', r.data[n-4:n])[0])
    r.take(8)
    yield 0, r.string()
    r.i = n
    total = 0
    while r.i < len(r.data):
        start = r.i
        kind = r.b()
        if kind == 2:
            magic, codec, a, b, count, size, length, crc, header = r.unpack('IHiiHIIII')
            check(magic == 0x324b4c42 and codec in (0,1) and size <= 16777216)
            check(zlib.crc32(r.data[start:start+29]) == header)
            total += size
            check(total <= 268435456)
            data = r.take(length)
            if codec:
                d = zlib.decompressobj()
                data = d.decompress(data, size+1)
                check(d.eof and not d.unused_data)
            check(len(data) == size and zlib.crc32(data) == crc)
            chunk=Reader(data);chunk.record_offset=start;chunk.compressed_length=length
            yield kind, (a,b,count,chunk)
        else:
            length, crc = r.unpack('II')
            data = r.take(length)
            check(length <= 4194304 and zlib.crc32(data) == crc)
            yield kind, Reader(data)
            if kind == 4:
                check(length == 8 and r.i == len(r.data))
                return
    raise ValueError('Archiv unvollstaendig')

SIDES = ('home','away')


def metadata(r, info, delta):
    r.u()
    r.v()
    strings = [None]+[r.string() for _ in range(r.u())]

    def nullable():
        return r.u() if r.b() else None

    def skip(n):
        for _ in range(n):
            nullable()

    def assignment():
        if r.b():
            for _ in range(6):
                r.u()

    flags = r.b() if delta else 3
    for i, side in enumerate(SIDES):
        if flags & (1 << i):
            team = dict(teamUid=nullable(), clubUid=nullable(), name=strings[r.u()])
            skip(3)
            r.u()
            skip(14)
            if team['clubUid']:
                check(side not in info or info[side]['clubUid'] == team['clubUid'])
                info[side] = team
    count = r.u()
    check(count <= 64)
    for _ in range(count):
        change = r.b() if delta else 1
        if change != 1:
            r.v()
            for bit in (2,4):
                if change & bit:
                    assignment()
            continue
        slot, pid, uid, side = r.u(), r.v(), nullable(), SIDES[r.b()]
        shirt = r.v() if r.b() else None
        squad_no = r.v() if r.b() else None
        position_label = strings[r.u()]
        if r.b():
            r.take(15)
        assignment()
        assignment()
        names = [strings[r.u()] for _ in range(6)]
        # Public MatchLens v0.9.2 ArchiveMetadataCodec; preserve typed fields formerly skipped.
        def signed_nullable():return r.v() if r.b() else None
        profile = None
        if r.b():
            profile = {k:signed_nullable() for k in ('weeklyWage','heightCm','condition','morale','currentAbility','potentialAbility','currentReputation')}
            profile['dateOfBirth'] = r.string() or None
            profile['nationUid'] = nullable()
            profile['bodyType'] = signed_nullable()
            profile['guideValueGbp'] = nullable()
            for k in ('internationalApps','internationalGoals','youthApps','youthGoals','matchSharpness'):
                profile[k]=signed_nullable()
            season = None
            if r.b():
                season = {}
                for k in ('Friendly','League','Cup','OtherCompetition','International','ClubTotal','Unknown','InternationalTotal'):
                    stats=None
                    if r.b():
                        stats={n:signed_nullable() for n in "RatingSumTimes10 Minutes Starts SubstituteAppearances Appearances Goals Assists GoalsConceded PenaltyAttempts PenaltiesScored PlayerOfMatchAwards RedCards YellowCards CleanSheets".split()}
                        stats['Detailed']={n:signed_nullable() for n in "TeamGoals TeamGoalsConceded Wins Losses PassesAttempted PassesCompleted TacklesAttempted TacklesWon HeadersAttempted HeadersWon Dribbles Fouls Fouled Shots ShotsOnTarget ErrorsLeadingToGoal DistanceKmTimes10 Offsides OpenPlayCrossesCompleted KeyPasses KeyTackles Interceptions ChancesCreated Blocks PossessionLost PossessionWon ExpectedGoalsTimes100 ExpectedAssistsTimes100 Clearances GoalsOutsideBox OpenPlayCrossesAttempted ShotsOutsideBox GoalsPreventedTimes100 Sprints ProgressivePasses PressesAttempted PressesWon OpenPlayKeyPasses NonPenaltyExpectedGoalsTimes100 CrossesAttempted CrossesCompleted HeadersLost".split()} if r.b() else None
                    season[k]=stats
            profile['seasonStats']=season
        attributes = None
        if r.b():
            attributes={}
            for group in ('technical','mental','physical','goalkeeping'):
                entries={};n=r.u();check(n<=1024)
                for _ in range(n):
                    label=strings[r.u()];check(label is not None and label not in entries)
                    entries[label]=r.v()
                attributes[group]=entries
            attributes['traitBitsHex']=hex(r.unpack('Q')[0])
        key = (side,pid)
        check(key not in info or info[key]['uid'] == uid)
        info[key] = dict(slot=slot,uid=uid,name=names[3],profile=profile,attributes=attributes,firstName=names[0],secondName=names[1],commonName=names[2],shirtName=names[4],
                         shirtNumber=shirt if type(shirt) is int and 1<=shirt<=999 else None,
                         squadNumber=squad_no if type(squad_no) is int and 1<=squad_no<=999 else None,
                         position=position_label)
    if not delta and r.i < len(r.data) and r.b() & 1:
        info['date'] = r.string()

TEAM = 'goals xg possessionTime shots shotsOnTarget shotsOffTarget blockedShots clearCutChances passes passesCompleted crosses crossesCompleted aerials aerialsWon progressivePasses finalThirdPasses tacklesAttempted tacklesWon fouls corners offsides yellowCards redCards firstHalfShots secondHalfShots'.split()
PLAYER = 'rating substitute onPitch subbedOnMinute subbedOffMinute penalties ownGoals goals assists xg xa shots shotsOnTarget blockedShots clearCutChances hitWoodwork dribbles fouls fouled crosses crossesCompleted passes passesCompleted keyPasses tacklesAttempted tacklesWon keyTackles aerials aerialsWon interceptions throwIns corners defensiveFreeKicks attackingFreeKicks clearances shotsFaced unused overallPhysicalCondition matchSharpness savesHeld savesParried savesTipped progressivePasses morale'.split()


def fields(r, obj, mask, team=False):
    keys = TEAM if team else PLAYER
    check(mask < 1 << len(keys))
    while mask:
        bit = (mask & -mask).bit_length()-1
        mask &= mask-1
        key = keys[bit]
        if key in ('rating','xg','xa'):
            bits, = struct.unpack('<I',struct.pack('<f',obj.get(key,0)))
            value, = struct.unpack('<f',struct.pack('<I',bits ^ r.u()))
            check(math.isfinite(value))
            obj[key] = value
        elif key in ('substitute','onPitch'):
            obj[key] = bool(r.b())
        else:
            obj[key] = (obj.get(key,0) if team else 0)+r.v()


def event(r):
    e = dict(index=r.v(),tick=r.v(),xy=r.unpack('ff'),side=SIDES[r.b()])
    for key in 'slot playerId receiverSlot receiverId type flags sequence completion'.split():
        e[key] = r.v()
    n = r.u()
    check(n <= 4)
    e['trajectory'] = [r.unpack('ff') for _ in range(n)]
    check(all(math.isfinite(v) for pt in [e['xy']]+e['trajectory'] for v in pt))
    return e


def ratings(r, players):
    if not r.b():
        return
    m = r.u()
    if m & 1:
        r.u()
    r.take((m & 6).bit_count())
    for _ in players:
        m = r.u()
        if not m:
            continue
        if m & 1:
            r.take(r.u().bit_count())
        for bit in (1,2,3,4,5,6,7,8,9,11,13,14,15,16):
            if m & (1 << bit):
                if bit in (1,2,9,11,13,16):
                    r.u()
                else:
                    r.b()
        if m & (1 << 18):
            r.u()
            r.take(16*r.u())
        r.take((m >> 19).bit_count())


def block(a,b,count,r,*,include_rating=False,rating_model=None):
    teams = {s:{} for s in SIDES}
    players = []
    events = []
    tick = display = period = z = 0
    context = [[],[],{}]
    if include_rating:
        from rating_research import RatingResearch
        rating_decoder=RatingResearch(rating_model)
    for i in range(count):
        flags = r.b()
        check(flags <= 31 and (i or flags & 3 == 3))
        r.v()
        tick += r.v()
        display += r.v()
        r.v()
        period += r.v()
        possession = (None,*SIDES)[r.b()]
        r.u()
        for bit in (4,8):
            if flags & bit:
                r.u()
        if flags & 16:
            z += r.v()
        if flags & 2:
            width,length = r.unpack('ff')
            check(0 < width < 100 and 0 < length < 100)
        for side in SIDES:
            fields(r,teams[side],r.u(),True)
        if flags & 1:
            players = []
            n = r.u()
            check(1 <= n <= 64)
            for _ in range(n):
                p = dict(slot=r.u(),playerId=r.v(),side=SIDES[r.b()])
                p['x'],p['y'] = r.unpack('hh')
                # MatchLens v0.9.2 ArchiveFrameCodec: quantized native movement.
                p['speedCentimetersPerSecond'], angle = r.u(), r.u()
                check(0 <= p['speedCentimetersPerSecond'] <= 65535 and 0 <= angle <= 361)
                p['angleDegrees'] = None if angle == 361 else angle
                fields(r,p,((1 << 44)-1) ^ (1 << 36))
                p['distanceM'] = r.v()
                check(0 <= p['distanceM'] <= 16777216)
                players.append(p)
        else:
            for p in players:
                p['x'] += r.v()
                p['y'] += r.v()
                m = r.b()
                check(m <= 15)
                if m & 4:
                    p['speedCentimetersPerSecond'] += r.v()
                    check(0 <= p['speedCentimetersPerSecond'] <= 65535)
                if m & 8:
                    delta = r.v()
                    check(-181 <= delta <= 180)
                    prior = 361 if p['angleDegrees'] is None else p['angleDegrees']
                    angle = (prior + delta + 362) % 362
                    p['angleDegrees'] = None if angle == 361 else angle
                if m & 1:
                    fields(r,p,r.u())
                if m & 2:
                    p['distanceM'] += r.v()
                    check(0 <= p['distanceM'] <= 16777216)
        common,n = r.u(),r.u()
        check(common <= len(events) and common+n <= 8192)
        del events[common:]
        events.extend(event(r) for _ in range(n))
        for _ in range(2):
            r.u()
            for _ in range(r.u()):
                r.take(4)
                r.u()
                r.u()
                r.u()
        if include_rating:rating=rating_decoder.read(r,players)
        else:ratings(r,players)
        marker = r.b()
        check(marker in (0,1,3))
        tactical = tactics(Reader(r.take(r.u())),context) if marker == 3 else None
        check((i or tick == a) and (i < count-1 or tick == b))
        base=(tick,display,period,possession,z,width,length,teams,players,events,tactical)
        yield base+(rating,) if include_rating else base
    check(r.i == len(r.data))

def tactics(r,context):
    positions,configs,previous = context

    def array(fn,limit):
        n = r.u()
        check(n <= limit+1)
        return [fn() for _ in range(n-1)]

    def blob():
        return r.take(max(0,r.u()-1)).hex()

    def optional_array(fn,limit):
        n = r.u()
        check(n <= limit+1)
        return None if n == 0 else [fn() for _ in range(n-1)]

    def optional_blob(limit):
        n = r.u()
        check(n <= limit+1)
        return None if n == 0 else r.take(n-1).hex()

    def definition(pool,fn):
        t = r.u()
        if not t:
            return None
        if t == 1:
            return fn()
        index = (t-2)//2
        if t % 2:
            check(index == len(pool) < 4096)
            pool.append(fn())
        return pool[index]

    def position():
        def read():
            value = dict(positionMask=r.u(),auxiliary=r.b(),flags=r.b(),roleDuty=hex(r.unpack('Q')[0]))
            # MatchLens v0.9.2 ArchiveTacticsBinaryCodec; raw fields only.
            value['roleInstructions'] = optional_array(lambda:dict(roleKey=hex(r.unpack('Q')[0]),bits=hex(r.unpack('Q')[0]),markPosition=r.u(),markPlayer=r.v()),64)
            value['applicability'] = optional_array(lambda:dict(instructionId=r.v(),roleMask=hex(r.unpack('Q')[0])),64)
            return value
        return definition(positions,read)

    def config():
        def read():
            value = dict(instructionsHex=blob(),styleKey=r.u(),nameHex=blob(),state=r.b(),
                         mentality=r.b(),phaseMappingHex=blob(),inPossession=array(position,11),
                         outOfPossession=array(position,11))
            for key in ('inPossessionOverrides','outOfPossessionOverrides'):
                value[key] = optional_array(lambda:dict(personKey=r.u(),positions=array(position,11)),26)
            return value
        return definition(configs,read)

    result = dict(observedTick=previous.get('observedTick',0)+r.v(),
                  timestamp=previous.get('timestamp',0)+r.v(),revision=r.u())
    for side in SIDES:
        team = previous.get(side,{}).copy()
        m = r.b()
        if m & 1:
            team['status'] = ('complete','partial','unavailable')[r.b()]
        if m & 2:
            team['processing'] = config()
        if m & 4:
            team['command'] = config()
        if m & 8:
            team['personalOppositionHex'] = optional_blob(78)
        if m & 16:
            team['positionOpposition'] = optional_array(lambda:dict(positionKey=r.u(),packedInstructions=r.u()),25)
        if m & 32:
            reset = r.b()
            n = r.u() if reset else len(team['players'])
            check(n <= 64)
            players = []
            for i in range(n):
                p = dict(slot=r.u(),playerId=r.v()) if reset else team['players'][i].copy()
                mask = r.b()
                for bit,key in enumerate(('rosterSlot','tacticSlot','oppositionPositionKey')):
                    if mask & (1 << bit):
                        x = r.u()
                        p[key] = x-(1 if bit == 2 else 129) if x else None
                players.append(p)
            team['players'] = players
        result[side] = team
    check(r.i == len(r.data))
    context[2] = result
    return result

def read_capture(path,expected_id=None,*,cancel=None):
    try:
        stream=records(path)
        try:return summarize(stream,expected_id,cancel=cancel)
        finally:stream.close()
    except (IndexError,KeyError,struct.error,zlib.error,OverflowError) as exc:
        raise ValueError('FMMatchLens: Archiv unlesbar') from exc


def summarize(stream,expected_id=None,*,cancel=None):
    from capture_spatial import Shape
    shape=Shape()
    info,events,history,observations = {},{},{},{}
    heat = defaultdict(Counter)
    paths = defaultdict(list)
    track_open = {}
    outside = Counter()
    last = {}
    heights = {}
    increases = {}
    frames = chunks = 0
    previous = None
    summary = None
    for kind,data in stream:
        if cancel is not None and cancel.is_set():raise ValueError("Archivlesen abgebrochen.")
        if kind == 0:
            match_id = data
            check(match_id and (expected_id is None or expected_id == match_id))
        elif kind in (1,5):
            metadata(data,info,kind == 5)
        elif kind == 3:
            summary = [data.u()]+[data.v() for _ in range(4)]+[data.u()]
        elif kind == 2:
            check(summary is None)
            chunks += 1
            for tick,display,period,owner,z,w,l,teams,players,tail,ta in block(*data):
                frames += 1
                if frames%128==0 and cancel is not None and cancel.is_set():raise ValueError("Archivlesen abgebrochen.")
                check(frames <= 60000 and (tick == previous+1 if frames > 1 else tick in (0,1)))
                if frames == 1:
                    first = tick
                previous = tick
                heights[tick] = z
                shape.step(period,owner,w,l,players)
                for s in SIDES:
                    x = teams[s]['xg']
                    if s in last and x > last[s]:
                        increases[s,tick-1] = x-last[s]
                    last[s] = x
                if ta:
                    check(0 <= ta['observedTick'] <= tick and len(observations)<1000)
                    observations[ta['observedTick']] = ta
                active = set()
                check(len({p['slot'] for p in players}) == len(players))
                for p in players:
                    key = p['side'],p['playerId']
                    if not p['onPitch']:
                        continue
                    check(key not in active and len(history)<=64)
                    active.add(key)
                    row = history.setdefault(key,dict(firstTick=tick,samples=0))
                    row.update(lastTick=tick,samples=row['samples']+1)
                    x,y = p['x']/(100*w),p['y']/(100*l)
                    if abs(x)>1 or abs(y)>1:
                        outside[key] += 1
                        track_open.pop(key,None)
                        continue
                    phase = 'unknown' if not owner else ('MB' if owner == key[0] else 'OB')
                    heat[key][phase,min(11,int((x+1)*6)),min(17,int((y+1)*9))] += 1
                    # Keep sampled display segments only across contiguous, in-bounds
                    # frames of the same player, period and observed possession phase.
                    anchor,last_tick = track_open.get(key,(None,None))
                    if (anchor is None or tick!=last_tick+1 or
                            anchor[1:3]!=(period,phase) or anchor[5:]!=(w,l)):
                        anchor=(tick,period,phase,x,y,w,l)
                    elif tick-anchor[0]==4:
                        if abs(x-anchor[3])+abs(y-anchor[4])<=.45:
                            paths[key].append((anchor[0],tick,period,phase,*[round(v,5) for v in (anchor[3],anchor[4],x,y)]))
                        anchor=(tick,period,phase,x,y,w,l)
                    track_open[key]=(anchor,tick)
                for key in track_open.keys()-active:
                    track_open.pop(key,None)
                for e in tail:
                    events[e['sequence']] = e
                check(len(events)<=8192)
    check(frames and summary == [frames,first,previous,teams['home']['goals'],teams['away']['goals'],chunks])
    check(all(info[s].get('clubUid') for s in SIDES))
    check(info.get('date') and info['home']['clubUid'] != info['away']['clubUid'])
    check(all(any(p['side']==s for p in players) for s in SIDES))
    roster = []
    ids = Counter(v['uid'] for k,v in info.items() if isinstance(k,tuple))

    def identity(side,pid,slot):
        person = info.get((side,pid),{})
        uid = person.get('uid')
        return uid if uid and ids[uid]==1 and person['slot']==slot else None

    for p in players:
        key = p['side'],p['playerId']
        uid = identity(*key,p['slot'])
        source=info[key] if uid else {}
        row = dict(p,uid=uid,name=source.get("name"),shirtNumber=source.get("shirtNumber"),
                   squadNumber=source.get("squadNumber"),position=source.get("position"),
                   date_of_birth=(source.get("profile") or {}).get("dateOfBirth"),
                   profile=source.get("profile"),attributes=source.get("attributes"),
                   first_name=source.get("firstName"),second_name=source.get("secondName"),common_name=source.get("commonName"),shirt_name=source.get("shirtName"),
                   **history.get(key,{'samples':0}))
        row['outside'] = outside[key]
        row['heat'] = [[*cell,n] for cell,n in heat[key].items()] if uid else []
        row['routes'] = paths[key] if uid else []
        roster.append(row)
    base = {s:min(p['slot'] for p in players if p['side']==s) for s in SIDES}
    for ta in observations.values():
        for side in SIDES:
            for person in ta[side].get('players',[]):
                mapped = info.get((side,person['playerId']))
                person['uid'] = (identity(side,person['playerId'],mapped['slot'])
                                 if mapped and person['slot'] in (mapped['slot'],mapped['slot']-base[side])
                                 else None)
    rows = sorted(events.values(),key=lambda e:e['sequence'])
    shots = [e for e in rows if 1<=e['type']<=5]
    by_end = Counter((e['side'],e['completion']) for e in shots)
    for i,e in enumerate(rows):
        s,a,b = e['side'],e['tick'],e['completion']
        e['uid'] = identity(s,e['playerId'],base[s]+e['slot'])
        e['assistMarker'] = bool(e['flags'] & 4)
        if 1<=e['type']<=5 and by_end[s,b]==1 and first<=a<=b:
            e['xgDelta'] = increases.get((s,b))
        if 12<=e['type']<=17 and first<=a<=b<=previous and b-a<=2048:
            e['ballZMaxCm'] = max(heights[t] for t in range(a,b+1))
            nxt = rows[i+1] if i+1<len(rows) else None
            if (nxt and 1<=nxt['type']<=5 and nxt['side']==s and nxt['tick']==b
                    and e['type']==12 and e['receiverId']==nxt['playerId']
                    and e['trajectory'] and e['trajectory'][-1]==nxt['xy']
                    and identity(s,nxt['playerId'],base[s]+nxt['slot'])):
                e['directShotSequence'] = nxt['sequence']
    return dict(source='FMMatchLens 2.13',matchId=match_id,date=info['date'],frames=frames,
                firstTick=first,lastTick=previous,positions=sum(v['samples'] for v in history.values()),
                teams={s:dict(info[s],**teams[s]) for s in SIDES},players=roster,events=rows,
                tactics=list(observations.values()),heatGrid=[12,18],shape=shape.report(),
                units=dict(ballZMaxCm='max sampled ballZCentimeters [tick,completion]',
                           xgDelta='team xG(completion+1) - xG(completion)',
                           heat='phase, lateral bin, longitudinal bin, samples; outside excluded',
                           routes='start tick, end tick, period, team possession, normalized archive XY endpoints; strides of four contiguous ticks'))
