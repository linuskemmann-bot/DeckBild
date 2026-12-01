"""Read-only PE metadata inspection of the already verified NVIDIA reference.
No LoadLibrary, disassembly, extraction of tensors, code or proprietary payloads.
Report only metadata; a section's size/entropy cannot establish tensor layout.
"""
import argparse, collections, hashlib, json, math
from pathlib import Path
import pefile

EXPECTED="2bc19bc09a7b89dd44f73e2ac0108fcc586e2154bdd0830f242f4f040e28789f"
SIZE=266424944

def inspect(path):
    if path.stat().st_size != SIZE: raise ValueError("unexpected file size")
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    if h.hexdigest()!=EXPECTED:raise ValueError("unverified input")
    pe=pefile.PE(str(path),fast_load=True)
    try:
        sections=[]
        for s in pe.sections:
            offset=int(s.PointerToRawData);size=int(s.SizeOfRawData)
            if offset+size>SIZE:raise ValueError("section exceeds file")
            # Sample beginning, center, end; never interpret entropy as model data.
            positions=sorted(set([0,max(0,size//2-32768),max(0,size-65536)]))
            with path.open("rb") as f:
                counts=collections.Counter()
                for pos in positions:
                    f.seek(offset+pos);counts.update(f.read(min(65536,size-pos)))
            total=sum(counts.values())
            entropy=-sum((n/total)*math.log2(n/total) for n in counts.values()) if total else 0
            flags=int(s.Characteristics)
            sections.append(dict(name=s.Name.rstrip(b"\0").decode("ascii","replace"),raw_bytes=size,
                virtual_bytes=int(s.Misc_VirtualSize),readable=bool(flags&0x40000000),
                writable=bool(flags&0x80000000),executable=bool(flags&0x20000000),
                sampled_entropy_bits=round(entropy,4),sample_bytes=total))
        dirs=["IMAGE_DIRECTORY_ENTRY_IMPORT","IMAGE_DIRECTORY_ENTRY_EXPORT","IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT","IMAGE_DIRECTORY_ENTRY_RESOURCE"]
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY[n] for n in dirs])
        decode=lambda v:v.decode("ascii","replace") if isinstance(v,bytes) else str(v)
        imports=sorted({decode(x.dll) for x in getattr(pe,"DIRECTORY_ENTRY_IMPORT",[])})
        delay=sorted({decode(x.dll) for x in getattr(pe,"DIRECTORY_ENTRY_DELAY_IMPORT",[])})
        exports=[decode(s.name) for s in getattr(getattr(pe,"DIRECTORY_ENTRY_EXPORT",None),"symbols",[]) if s.name]
        resources=getattr(pe,"DIRECTORY_ENTRY_RESOURCE",None)
        resource_types=[decode(e.name) if e.name is not None else int(e.id) for e in resources.entries] if resources else []
        cert=pe.OPTIONAL_HEADER.DATA_DIRECTORY[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_SECURITY"]]
        result=dict(sha256=EXPECTED,file_bytes=SIZE,machine=hex(pe.FILE_HEADER.Machine),pe_magic=hex(pe.OPTIONAL_HEADER.Magic),
            dll=bool(pe.FILE_HEADER.Characteristics&0x2000),section_count=len(sections),sections=sections,
            executable_section_bytes=sum(s["raw_bytes"] for s in sections if s["executable"]),
            non_executable_section_bytes=sum(s["raw_bytes"] for s in sections if not s["executable"]),
            imports=imports,delay_imports=delay,export_count=len(exports),export_names=exports[:128],
            resource_types=resource_types,certificate_table_bytes=int(cert.Size),
            executed=False,weights_extracted=False,architecture_inferred_from_entropy=False)
        if result["machine"]!="0x8664" or not result["dll"]:raise ValueError("unexpected PE architecture")
        return result
    finally:pe.close()

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("dll",type=Path);a=p.parse_args()
    print("nr_static_pe_json="+json.dumps(inspect(a.dll),sort_keys=True,allow_nan=False))
