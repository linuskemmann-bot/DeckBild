"""Change only the exact pinned Release|x64 linker options; verify PE layout."""
import sys,re,struct
from pathlib import Path
if sys.argv[1]=="patch":
    p=Path(sys.argv[2])/"OptiScaler/OptiScaler.vcxproj"
    raw=p.read_bytes()
    start=b'<ItemDefinitionGroup Condition="\'$(Configuration)|$(Platform)\'==\'Release|x64\'">'
    assert raw.count(start)==1
    i=raw.index(start);j=raw.index(b"</ItemDefinitionGroup>",i)
    group=raw[i:j]
    a=group.index(b"<Link>");b=group.index(b"</Link>",a)
    link=group[a:b]
    old=b"<AdditionalOptions>/ignore:4099</AdditionalOptions>"
    assert link.count(old)==1 and b"FILEALIGN" not in link and b"<FileAlignment>" not in link
    changed=link.replace(old,b"<AdditionalOptions>/ignore:4099 /FILEALIGN:4096</AdditionalOptions>")
    p.write_bytes(raw[:i]+group[:a]+changed+group[b:]+raw[j:])
    print("PASS exact Release|x64 linker alignment patch")
elif sys.argv[1]=="verify":
    raw=Path(sys.argv[2]).read_bytes()
    off=struct.unpack_from("<I",raw,60)[0]
    assert raw[:2]==b"MZ" and raw[off:off+4]==b"PE\0\0"
    machine,n=struct.unpack_from("<HH",raw,off+4)
    opt_size=struct.unpack_from("<H",raw,off+20)[0]
    opt=off+24
    assert machine==0x8664 and struct.unpack_from("<H",raw,opt)[0]==0x20b and 1<=n<=96
    sa,fa=struct.unpack_from("<II",raw,opt+32)
    print("PE_SECTION_ALIGNMENT",sa,"PE_FILE_ALIGNMENT",fa)
    assert sa==fa==4096
    base=opt+opt_size;assert base+40*n<=len(raw)
    executable=0
    for i in range(n):
        pos=base+40*i;size,ptr=struct.unpack_from("<II",raw,pos+16)
        flags=struct.unpack_from("<I",raw,pos+36)[0]
        if size:
            assert ptr%4096==0 and size%4096==0 and ptr+size<=len(raw)
            if flags&0x20000000:executable+=1
    assert executable>0
    print("PASS all raw PE section offsets aligned, executable sections",executable)
else:raise ValueError("mode")
