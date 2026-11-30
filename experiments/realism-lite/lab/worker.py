"""Isolated Gamescope client. No graphics injection, no changes to game or Steam settings."""
import json, math, sys, time
from gamescope_metrics import GamescopeMetricsReader
from hardware import Hardware

def emit(**data):
    print(json.dumps(data,allow_nan=False,separators=(',',':')),flush=True)

def main():
    reader=None; app=0; check=0.; samples=[]; deadline=time.monotonic()+2; last_error=0.
    hw=Hardware();next_hw=0.;next_refresh=0.
    try:
        while True:
            now=time.monotonic()
            if now>=check:
                check=now+3
                try: focused=int(GamescopeMetricsReader.get_focused_app_id() or 0)
                except Exception: focused=0
                # Steam UI and non-game sentinel IDs are not sessions.
                if focused in (0,769) or focused<0 or focused>0xffffffff:focused=0
                if focused!=app:
                    if samples and app: emit(kind='sample',app=app,ms=samples)
                    samples=[]
                    if reader: reader.close();reader=None
                    app=focused
                    emit(kind='focus',app=app)
                if app and reader is None:
                    try:
                        reader=GamescopeMetricsReader();reader.start(app)
                    except Exception:
                        if reader: reader.close()
                        reader=None;emit(kind='error',code='gamescope_unavailable')
            if app and now>=next_hw:
                next_hw=now+5
                if now>=next_refresh:hw.refresh();next_refresh=now+60
                emit(kind='hardware',app=app,metrics=hw.sample())
            if reader:
                try:
                    for _,_,ms in reader.poll(.15):
                        if math.isfinite(ms) and 0<ms<=10000 and len(samples)<4096:samples.append(round(ms,4))
                except Exception:
                    reader.close();reader=None
                    if now-last_error>3:emit(kind='error',code='gamescope_disconnected');last_error=now
            else:time.sleep(.2)
            if time.monotonic()>=deadline:
                if app and samples:emit(kind='sample',app=app,ms=samples)
                if not samples:emit(kind='heartbeat',app=app)
                samples=[];deadline=time.monotonic()+2
    finally:
        if reader:reader.close()
if __name__=='__main__':main()
