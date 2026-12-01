"""Read-only inventory of the exact signed NR 310.9.16.0 reference.
Validate model resource names/hashes against published converter metadata.
Never export resource payloads, execute code, or redistribute model data.
"""
import argparse,hashlib,json,runpy
from pathlib import Path
import pefile
BASE=runpy.run_path(str(Path(__file__).with_name('inspect-nr-pe.py')))
EXPECTED={
    'WEIGHTS_HT':'836f445d06ecd2e59bb9f17b84b91c143396fd76ccda1c9dc7fe81d5edd548f4',
    'WEIGHTS_CC_SMALL_FP8':'f743e8eb320f42bc9bdc992ee2bf51f7bb7c8688ced4ecf5ce6807ec4eef7962',
}
def inventory(path):
    meta=BASE['inspect'](path)
    pe=pefile.PE(str(path),fast_load=True)
    records=[]
    try:
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_RESOURCE']])
        def walk(directory,trail=()):
            if len(trail)>4:raise ValueError('resource depth')
            for e in directory.entries:
                key=str(e.name) if e.name is not None else int(e.id)
                keys=trail+(key,)
                if hasattr(e,'directory'):walk(e.directory,keys)
                elif hasattr(e,'data'):
                    size=int(e.data.struct.Size);rva=int(e.data.struct.OffsetToData)
                    offset=pe.get_offset_from_rva(rva)
                    if offset<0 or size<0 or offset+size>meta['file_bytes']:raise ValueError('resource outside file')
                    sha=hashlib.sha256()
                    with path.open('rb') as f:
                        f.seek(offset);left=size
                        while left:
                            data=f.read(min(left,1024*1024))
                            if not data:raise ValueError('short resource')
                            sha.update(data);left-=len(data)
                    records.append({'type':keys[0],'name':keys[1] if len(keys)>1 else None,'language':keys[2] if len(keys)>2 else None,'bytes':size,'sha256':sha.hexdigest()})
        walk(pe.DIRECTORY_ENTRY_RESOURCE)
        models={}
        for name,digest in EXPECTED.items():
            hits=[r for r in records if r['name']==name]
            assert len(hits)==1,(name,len(hits))
            assert hits[0]['sha256']==digest,(name,'resource identity mismatch')
            models[name]={'bytes':hits[0]['bytes'],'sha256':digest}
        report={'dll_sha256':meta['sha256'],'resource_count':len(records),'resources':records,'model_resource_identities':models,
                'resource_reference':'https://github.com/shakhbazian/OptiScaler-RDNA2NR/blob/6f12bd873f684c97d3a799c79148de16e40326f2/tools/model_converter/model_profiles.py',
                'executed':False,'payloads_exported':False,'model_conversion_performed':False,'runtime_approved':False}
        return report
    finally:pe.close()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('dll',type=Path);p.add_argument('report',type=Path);a=p.parse_args()
    r=inventory(a.dll);a.report.write_text(json.dumps(r,indent=2,allow_nan=False));print('nr_resource_inventory_json='+json.dumps(r,allow_nan=False))
