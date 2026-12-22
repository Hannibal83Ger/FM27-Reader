"""Full-frame aggregates for one validated archive, with no interpolation or team mixing."""
from collections import Counter, defaultdict
from math import hypot

class Shape:
    def __init__(self):
        self.bands=defaultdict(lambda:[0,0.,0.,0.,0])
        self.occupancy=defaultdict(Counter)
        self.cover=Counter()
    def step(self,period,owner,width,length,players):
        if type(period) is not int or not 1<=period<=4 or not width or not length:return
        grouped={"home":[],"away":[]}
        for p in players:
            if not p.get("onPitch"):continue
            if abs(p["x"])<=100*width and abs(p["y"])<=100*length:
                grouped[p["side"]].append((p["x"]/100,p["y"]/100))
        for side,pts in grouped.items():
            phase="unknown" if not owner else "MB" if owner==side else "OB"
            key=side,period,phase
            self.cover[key]+=1
            if len(pts)<8:continue
            xs,ys=zip(*pts)
            avgx,avgy=sum(xs)/len(xs),sum(ys)/len(ys)
            row=self.bands[key];row[0]+=1
            row[1]+=max(xs)-min(xs);row[2]+=max(ys)-min(ys)
            row[3]+=sum(hypot(x-avgx,y-avgy) for x,y in pts)/len(pts)
            row[4]+=len(pts)
            for x,y in pts:
                self.occupancy[key][min(5,int((x/width+1)*3)),min(8,int((y/length+1)*4.5))]+=1
    def report(self):
        return [{"side":s,"period":p,"phase":ph,"frames":n,"total_frames":self.cover[s,p,ph],
                 "width_m":round(w/n,2),"depth_m":round(d/n,2),"dispersion_m":round(a/n,2),
                 "points":c,"occupancy":[[x,y,count] for (x,y),count in sorted(self.occupancy[s,p,ph].items())]}
                for (s,p,ph),(n,w,d,a,c) in sorted(self.bands.items()) if n]

def compare(summary, side, period=None, phase=None):
    rows=[r for r in summary if r["side"]==side and (period is None or r["period"]==period)
          and (phase is None or r["phase"]==phase)]
    n=sum(r["frames"] for r in rows)
    if not n:return None
    cover=sum(r["total_frames"] for r in rows)
    result={k:round(sum(r[k]*r["frames"] for r in rows)/n,2) for k in ("width_m","depth_m","dispersion_m")}
    hist=Counter()
    for r in rows:
        for x,y,v in r["occupancy"]:hist[x,y]+=v
    return dict(result,frames=n,total_frames=cover,occupancy=hist)

def clip(path, expected_id, start, end, *, file_sig=None):
    """Exact raw ticks, deliberately not labelled in seconds. No ball X/Y decoded."""
    from pathlib import Path
    from fmlens_archive import records,block
    p=Path(path)
    def signature():
        st=p.stat();return st.st_size,st.st_mtime_ns
    if type(start) is not int or type(end) is not int or not 0<=start<=end<60_000 or end-start>480:
        raise ValueError("Szenenbereich ungültig.")
    before=signature()
    if file_sig and before!=file_sig:raise ValueError("Die Aufnahme wurde verändert. Bitte erneut öffnen.")
    output=[]
    checked=False
    for kind,data in records(p):
        if kind==0:
            if data!=expected_id:raise ValueError("Die Szene gehört zu einer anderen Aufnahme.")
            checked=True
        elif kind==2:
            a,b,_,_=data
            if a>end:break
            if b<start:continue
            for tick,display,period,owner,z,w,l,teams,players,tail,ta in block(*data):
                if start<=tick<=end:
                    output.append({"tick":tick,"display_raw":display,"period":period,"owner":owner,
                          "ball_height_cm":z,
                          "players":[(p["side"],p["playerId"],p["slot"],p["x"]/(100*w),p["y"]/(100*l)) for p in players
                                     if p.get("onPitch") and abs(p["x"])<=100*w and abs(p["y"])<=100*l]})
    if not checked or before!=signature():raise ValueError("Aufnahme nicht eindeutig oder inzwischen geändert.")
    if not output or [f["tick"] for f in output]!=list(range(start,end+1)):
        raise ValueError("Nicht alle ausgewählten Ticks sind vorhanden.")
    return output
