"""Read the optional Lab snapshot, never change the game or run a second sampler."""
import json, math, os, stat, time
from pathlib import Path

def read_live(runtime_dir, appid):
    try:
        if not str(appid).isdigit(): return None
        folder=Path(runtime_dir).parent/'DeckBild Lab'
        if folder.is_symlink() or folder.stat().st_uid!=os.geteuid():return None
        fd=os.open(folder/'live-metrics.json',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,'rb') as f:
            s=os.fstat(f.fileno())
            if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.geteuid() or s.st_size>32768:return None
            raw=f.read(32769)
        if len(raw)>32768:return None
        d=json.loads(raw)
        if not isinstance(d,dict) or d.get('schema')!=1 or d.get('app_id')!=int(appid):return None
        if type(d.get('unix')) is not int or not -1<=time.time()-d['unix']<=6:return None
        def number(v,lo,hi):
            return v if type(v) in (int,float) and math.isfinite(v) and lo<=v<=hi else None
        fps=number(d.get('presentation_fps'),0.1,10000)
        ms=number(d.get('frametime_ms'),0.1,10000)
        history=d.get('history_ms')
        if not isinstance(history,list) or len(history)>48 or any(number(v,0.001,10000) is None for v in history):history=[]
        a=d.get('adapter')
        adapter={}
        if isinstance(a,dict):
            for k in ('render_width','render_height','upscale_width','upscale_height'):
                if type(a.get(k)) is int and 1<=a[k]<=16384:adapter[k]=a[k]
            if a.get('api') in ('d3d12','d3d11','vulkan'):adapter['api']=a['api']
        return {'presentation_fps':fps,'frametime_ms':ms,'history_ms':history,'adapter':adapter}
    except (OSError,ValueError,TypeError,OverflowError):return None
