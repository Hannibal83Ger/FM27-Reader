"""Read the installed FM27 training archive. No game assets shipped or written.
Public JSB format reference: SemHiel2003/fm27-trainer tools/jsb.py (MIT).
Static indicators are not attendance, achieved effects, or verified numeric session IDs.
"""
from compression import zstd
from pathlib import Path
import hashlib,struct,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fmf_directory import parse_directory

MAX_MEMBER=2*1024*1024

class JSB:
    def __init__(self,data):self.data=data;self.at=0
    def take(self,n):
        if n<0 or self.at+n>len(self.data):raise ValueError('JSB_BOUNDS')
        v=self.data[self.at:self.at+n];self.at+=n;return v
    def byte(self):return self.take(1)[0]
    def value(self,depth=0):
        if depth>40:raise ValueError('JSB_DEPTH')
        t=self.byte();kind=t&15;n=t>>4
        if kind in (8,9,10):
            count=struct.unpack('<I',self.take(4))[0] if n==0 else n-1
            if count>100000:raise ValueError('JSB_COUNT')
            if kind==8:return self.take(count).decode('utf8')
            if kind==9:return [self.value(depth+1) for _ in range(count)]
            result={}
            for _ in range(count):
                k=self.take(self.byte()).decode('utf8')
                if k in result:raise ValueError('JSB_DUPLICATE_KEY')
                result[k]=self.value(depth+1)
            return result
        if kind==1:return bool(n)
        if kind==2:return struct.unpack('<i',self.take(4))[0] if n==0 else n-8
        if kind==7:return struct.unpack('<d',self.take(8))[0] if n==0 else (n-1)/2
        raise ValueError('JSB_UNKNOWN_TYPE')
    def parse(self):
        result=self.value()
        if self.at!=len(self.data):raise ValueError('JSB_TRAILING_BYTES')
        return result


def read_training(path):
    path=Path(path).resolve(strict=True)
    if path.name.casefold()!='training.fmf' or path.stat().st_size>16*1024*1024:raise ValueError('EXPECTED_TRAINING_FMF')
    before=path.stat();data=path.read_bytes()
    if data[:6]!=b'\x02\x01fmf.':raise ValueError('UNSUPPORTED_TRAINING_CONTAINER')
    # The unencrypted FMF and AFE share the directory grammar. Normalize only the
    # in-memory type marker for the established metadata parser, never the source.
    directory=parse_directory(data[:2]+b'afe.'+data[6:])['members']
    def unpack(name):
        m=directory[name];start=26+m['relative_offset'];n=m['stored_bytes'];expected=m['declared_bytes']
        if not 0<expected<=MAX_MEMBER or not 26<=start<start+n<=len(data):raise ValueError('TRAINING_MEMBER_BOUNDS')
        frame=zstd.ZstdDecompressor(options={zstd.DecompressionParameter.window_log_max:24})
        raw=frame.decompress(data[start:start+n],MAX_MEMBER+1)
        if not frame.eof or frame.unused_data or len(raw)!=expected:raise ValueError('TRAINING_MEMBER_LENGTH')
        rows=JSB(raw).parse()['data_array']
        if not isinstance(rows,list):raise ValueError('TRAINING_MEMBER_SCHEMA')
        return rows
    sessions=unpack('training_sessions.jsb');categories=unpack('training_session_categories.jsb');presets=unpack('training_schedule_templates.jsb')
    names=[r.get('name') for r in sessions]
    if not sessions or not presets or not all(isinstance(n,str) and n for n in names) or len(names)!=len(set(names)):raise ValueError('TRAINING_SESSION_IDENTITY')
    if any(len(x.get('days',[]))!=7 for x in presets):raise ValueError('PRESET_WEEK_SCHEMA')
    after=path.stat()
    if (before.st_size,before.st_mtime_ns,before.st_ino)!=(after.st_size,after.st_mtime_ns,after.st_ino):raise ValueError('TRAINING_SOURCE_CHANGED')
    return {'source_sha256':hashlib.sha256(data).hexdigest(),'sessions':sessions,'categories':categories,'presets':presets,'session_id_semantics':'UNVERIFIED; names are native static data only'}


def compare_library(static,library):
    rows=static['sessions'];old={r['name']:r for r in library['sessions']};names=0;limits=0;effects=0;differences=[]
    for r in rows:
        x=old.get(r['name'])
        if not x:differences.append({'name':r['name'],'field':'missing'});continue
        names+=1
        if r['max_sessions_per_week']==x.get('max_per_week'):limits+=1
        else:differences.append({'name':r['name'],'field':'max_per_week'})
        expected={k:r[k] for k in ('condition','fatigue','happiness','sharpness')};expected['injury_risk']=r['injuries']
        if expected==x.get('effects_indicator'):effects+=1
        else:differences.append({'name':r['name'],'field':'effects'})
    return {'sessions':len(rows),'names_match':names,'limits_match':limits,'effects_match':effects,'preset_count':len(static['presets']),'differences':differences,'category_count':len(static['categories'])}


def main():
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("training_fmf",type=Path)
    p.add_argument("--details",action="store_true",help="Print the locally installed static definitions, not actual player training")
    a=p.parse_args();d=read_training(a.training_fmf)
    if not a.details:d={"sessions":len(d["sessions"]),"categories":len(d["categories"]),"presets":len(d["presets"]),"session_id_semantics":d["session_id_semantics"]}
    print(json.dumps(d,ensure_ascii=False,indent=2))

if __name__=="__main__":main()
