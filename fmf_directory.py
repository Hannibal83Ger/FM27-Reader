"""Bounded FMF directory metadata reader. Never examines stored member payloads."""
from compression import zstd
from pathlib import Path
import hashlib,os,struct

LIMIT=1024*1024
FILE_LIMIT=16*LIMIT
HEADER=b"\x02\x01afe.\x08\x00\x00"
FRAME=b"\x28\xb5\x2f\xfd"

class DirectoryError(ValueError): pass

def require(test):
    if not test:raise DirectoryError("Directory not recognized or inconsistent")

def parse_directory(data):
    require(35<len(data)<=FILE_LIMIT and data.startswith(HEADER))
    offset=struct.unpack_from("<Q",data,9)[0]+18
    require(35<=offset<=len(data)-4 and data[offset:offset+4]==FRAME)
    frame=zstd.ZstdDecompressor(options={zstd.DecompressionParameter.window_log_max:20})
    try: raw=frame.decompress(data[offset:],LIMIT+1)
    except zstd.ZstdError as e:raise DirectoryError("Directory compression invalid") from e
    require(len(raw)<=LIMIT and frame.eof and not frame.unused_data)
    pos=0
    members={}
    def take(n):
        nonlocal pos
        require(0<=n<=len(raw)-pos)
        out=raw[pos:pos+n]
        pos+=n
        return out
    def number():
        n=int.from_bytes(take(4),"little")
        require(n<=4096)
        return n
    def label(allow_empty=False):
        try:s=take(number()).decode("utf-8")
        except UnicodeError as e:raise DirectoryError("Directory label invalid") from e
        require((allow_empty and not s) or (s not in ("",".","..") and s.isprintable()
                and not any(v in s for v in "/\\\0:")))
        return s
    title=label()
    def directory(prefix,level):
        require(level<=8)
        for _ in range(number()):
            stem,ext=label(),label(allow_empty=True)
            name=prefix+stem+ext
            start,n,declared=struct.unpack("<QQQ",take(24))
            take(16)   # Opaque metadata; intentionally not interpreted.
            require(name not in members and 0<n and start+n<=offset-35 and len(members)<4096)
            members[name]={"relative_offset":start,"stored_bytes":n,"declared_bytes":declared}
        for _ in range(number()):directory(prefix+label()+"/",level+1)
    directory("",0)
    require(pos==len(raw) and bool(members))
    end=0
    for v in sorted(members.values(),key=lambda x:x["relative_offset"]):
        require(v["relative_offset"]==end)
        end+=v["stored_bytes"]
    require(end+35==offset)
    return {"extension":".fmf","sha256":hashlib.sha256(data).hexdigest(),
            "evidence":"directory_only","archive_title":title,"members":members,
            "tactic_members":[x for x in members if x.casefold().endswith(".tac")],
            "payload_decoded":False,"active_tactic":None}

def inspect_file(path):
    path=Path(path)
    require(path.suffix.casefold()==".fmf")
    with path.open("rb") as f:
        before=os.fstat(f.fileno())
        require(before.st_size<=FILE_LIMIT)
        data=f.read(FILE_LIMIT+1)
        after=os.fstat(f.fileno())
    now=path.stat()
    key=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
    require(len(data)==before.st_size and key(before)==key(after)==key(now))
    return parse_directory(data)
