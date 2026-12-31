"""Read native FM27 attribute-template AFE exports (ATP schema 1; Windows).
No process access, no save changes, no trait field in the validated 89-byte payload.
"""
import argparse,base64,json,struct,subprocess,sys,hashlib
from pathlib import Path
from compression import zstd
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fmf_directory import parse_directory
ATTR=tuple('crossing dribbling finishing heading long_shots marking off_the_ball passing penalty_taking tackling vision handling aerial_reach command_of_area communication kicking throwing anticipation decisions one_on_ones positioning reflexes first_touch technique flair corners teamwork work_rate long_throws eccentricity rushing_out punching acceleration free_kick_taking strength stamina pace jumping_reach leadership dirtiness balance bravery consistency aggression agility important_matches injury_proneness versatility natural_fitness determination composure concentration'.split())
POS=tuple('gk sw dl dc dr dm ml mc mr aml amc amr stc wbl wbr'.split())
PERSON=tuple('adaptability ambition loyalty pressure professionalism sportsmanship temperament controversy'.split())
WRAPPER=struct.pack('<II',16,16)
PS=r'''
$items=[Console]::In.ReadToEnd() | ConvertFrom-Json
foreach($item in $items){
 [byte[]]$b=[Convert]::FromBase64String($item); if($b.Length -lt 40){throw 'bad envelope'}
 $aes=[System.Security.Cryptography.Aes]::Create();$aes.Mode=[System.Security.Cryptography.CipherMode]::ECB;$aes.Padding=[System.Security.Cryptography.PaddingMode]::None;$aes.Key=[byte[]]$b[8..23];[byte[]]$counter=$b[24..39];[byte[]]$result=New-Object byte[] ($b.Length-40);$cipher=$aes.CreateEncryptor()
 try { for($off=0;$off -lt $result.Length;$off+=16){[byte[]]$mask=New-Object byte[] 16;[void]$cipher.TransformBlock($counter,0,16,$mask,0);for($k=0;$k -lt 16 -and ($off+$k) -lt $result.Length;$k++){$result[$off+$k]=$b[40+$off+$k] -bxor $mask[$k]};for($j=15;$j -ge 0;$j--){if($counter[$j] -eq 255){$counter[$j]=0}else{$counter[$j]++;break}}}
 [Console]::WriteLine([Convert]::ToBase64String($result)) } finally {$cipher.Dispose();$aes.Dispose()}
}
'''
def check(ok):
 if not ok:raise ValueError('Unsupported or inconsistent native attribute template')
def crypt(items):
 check(0<len(items)<=64 and all(40<len(x)<=262144 and x[:8]==WRAPPER for x in items))
 p=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-EncodedCommand',base64.b64encode(PS.encode('utf-16le')).decode()],input=json.dumps([base64.b64encode(x).decode('ascii') for x in items]).encode('ascii'),capture_output=True,timeout=60)
 check(p.returncode==0 and len(p.stdout.splitlines())==len(items));return [base64.b64decode(v,validate=True) for v in p.stdout.splitlines()]
def inflate(data,exact=None):
 d=zstd.ZstdDecompressor(options={zstd.DecompressionParameter.window_log_max:20});value=d.decompress(data,262145);check(len(value)<=262144 and d.eof and not d.unused_data and (exact is None or len(value)==exact));return value
def payloads(data):
 d=parse_directory(data);rows=d['members'];check(len(rows)==2 and '_data/details.aom' in rows);entries=[(k,v) for k,v in rows.items() if k.endswith('.atp')];check(len(entries)==1);name,atp=entries[0];aom=rows['_data/details.aom'];check(aom['relative_offset']==0 and atp['relative_offset']==aom['stored_bytes'] and atp['declared_bytes']==89)
 parts=[data[26+v['relative_offset']:26+v['relative_offset']+v['stored_bytes']] for v in (aom,atp)];aa,pp=[inflate(v,r['declared_bytes']) for v,r in zip(crypt(parts),(aom,atp))];return d,aa,pp

def ud(data,p):return struct.unpack_from('<I',data,p)[0]
def readlabel(data,p):n=ud(data,p);check(n<=512 and p+4+n<=len(data));return data[p+4:p+4+n],p+4+n

def decode(atp):
 check(len(atp)==89 and atp[:9]==bytes.fromhex('03017074612e010000'));arr=atp[35:];check(len(arr)==54 and max(arr)<=100 and 0<atp[9]<=200 and max(atp[11:19]+atp[20:35])<=20);display=lambda v:(v+2)//5 if v else None
 feet_raw=(arr[24],arr[25]);attrs_raw=dict(zip(ATTR,arr[:24]+arr[26:],strict=True))
 return dict(ca=atp[9],person=dict(zip(PERSON,atp[11:19],strict=True)),positions=dict(zip(POS,atp[20:35],strict=True)),feet=tuple(display(v) for v in feet_raw),feet_raw=feet_raw,attrs={k:display(v) for k,v in attrs_raw.items()},attrs_raw=attrs_raw,trait_storage=False,trait_status='ABSENT_IN_VALIDATED_ATP_SCHEMA_1',opaque_header_bytes=[atp[10],atp[19]])

def read_template(path,details=False):
 path=Path(path);check(path.suffix.casefold()=='.fmf');before=path.stat();check(before.st_size<=16*1024*1024);data=path.read_bytes();after=path.stat();check((before.st_size,before.st_mtime_ns)==(after.st_size,after.st_mtime_ns));d,aom,atp=payloads(data);check(aom[2:6]==b'moa.');handler,p=readlabel(aom,8);check(handler==b'ATTRIBUTE_TEMPLATE_HANDLER');title,_=readlabel(aom,p);result=decode(atp);check(title.decode('utf8')==d['archive_title']);out=dict(name=d['archive_title'],sha256=d['sha256'],schema='pta.1',payload_bytes=len(atp),ca=result['ca'],attribute_count=len(result['attrs']),position_count=len(result['positions']),trait_storage=False,trait_status=result['trait_status']);
 if details:out.update(result)
 return out

def main(argv=None):
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('template',type=Path);p.add_argument('--details',action='store_true');n=p.parse_args(argv);print(json.dumps(read_template(n.template,n.details),ensure_ascii=False));return 0
if __name__=='__main__':raise SystemExit(main())
