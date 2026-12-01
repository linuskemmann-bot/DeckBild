"""Feed exact CI producer lines into the installed Lab receiver, not fabricated GPU data."""
import re,sys,tempfile
from pathlib import Path
from realism_evidence import NativeLog,PREFIX
for route,path in zip(("native","managed"),sys.argv[1:]):
    raw=Path(path).read_bytes()
    text=raw.decode("utf-8-sig",errors="replace")
    if "\x00" in text[:512]:text=raw.decode("utf-16",errors="replace")
    # The source CI log is untrusted text; strip terminal styling, never execute it.
    text=re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]','',text)
    lines=[]
    for line in text.splitlines():
        m=re.search(r'\[\d\d:\d\d:\d\d\.\d+\] \[I\] DeckBild Realism '+route+r': .+$',line.rstrip("\r"))
        if m and PREFIX.fullmatch(m[0]):lines.append(m[0])
    assert lines,route
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/"DeckBildRealism.log";path.write_text("")
        log=NativeLog();assert log.poll(path)["state"]=="waiting"
        states=set()
        for line in lines:
            with path.open("a") as f:f.write(line+"\n")
            value=log.poll(path)
            states.add(value["state"])
            if value["state"]=="gpu_confirmed":
                assert value["route"]==route and value["mean_ms"]>0
        assert {"submitted","gpu_confirmed"}<=states,(route,states)
    print("actual_producer_to_installed_lab=passed",route)
