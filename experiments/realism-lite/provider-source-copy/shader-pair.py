"""Verify every generated DX12 shader file for a paired incremental source build."""
import hashlib
import json
import sys
from pathlib import Path

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def inventory(root):
    # The official pinned CMake backend sets its shader output to
    # CMAKE_CURRENT_BINARY_DIR/../shaders/dx12.
    dirs=[p for p in root.rglob("dx12") if p.is_dir() and p.parent.name=="shaders"]
    if len(dirs)!=1:
        raise ValueError(f"expected exactly one generated DX12 shader directory, found {dirs}")
    folder=dirs[0]
    files=sorted(p for p in folder.rglob("*") if p.is_file())
    if not files or not any(p.name=="ffx_fsr3upscaler_prepare_inputs_pass_permutations.h" for p in files):
        raise ValueError("missing generated FSR shader headers")
    entries=[{"path":p.relative_to(folder).as_posix(),"bytes":p.stat().st_size,"sha256":sha(p)} for p in files]
    return {"schema":"deckbild-shader-pair-v1","files":entries,"file_count":len(entries)}

def main():
    mode,root,first,*rest=sys.argv[1:]
    now=inventory(Path(root))
    if mode=="snapshot" and not rest:
        Path(first).write_text(json.dumps(now,sort_keys=True,indent=2)+"\n")
        print("V2_PAIRED_SHADER_SNAPSHOT",now["file_count"])
    elif mode=="compare" and len(rest)==1:
        Path(rest[0]).write_text(json.dumps(now,sort_keys=True,indent=2)+"\n")
        before=json.loads(Path(first).read_bytes())
        if before!=now:
            a={x["path"]:x for x in before["files"]}
            b={x["path"]:x for x in now["files"]}
            raise ValueError(f"shader drift: {[k for k in sorted(a.keys()|b.keys()) if a.get(k)!=b.get(k)][:30]}")
        print("V2_PAIRED_SHADER_BYTES_PASS",now["file_count"])
    else:
        raise ValueError("usage: snapshot root before | compare root before after")
if __name__=="__main__":
    main()
