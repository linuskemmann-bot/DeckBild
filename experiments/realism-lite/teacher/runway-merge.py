"""Merge hash-verified independent renderer shards, no render repetition."""
import argparse,json,shutil
from pathlib import Path
from sequence_dataset import validate,sha
def merge(root,out):
    out.mkdir(parents=True,exist_ok=False);common=None;clips=[]
    for d in sorted(root.glob('shard-*')):
        m=validate(d,partial=True);common_fields={k:v for k,v in m.items() if k!='clips'}
        if common is None:common=common_fields
        else:assert common==common_fields
        for c in m['clips']:
            src=d/c['file'];dest=out/c['file'];assert not dest.exists()
            shutil.copyfile(src,dest);assert sha(dest)==c['sha256'];clips.append(c)
    assert common and len(clips)==12
    (out/'dataset.json').write_text(json.dumps({**common,'clips':sorted(clips,key=lambda c:c['clip_id'])},indent=2)+'\n')
    m=validate(out);print('runway_corpus_json='+json.dumps({'clips':len(clips),'frames':sum(c['shape'][0] for c in clips),'split_counts':{s:sum(c['split']==s for c in clips) for s in ('train','validation','test')},'manifest_sha256':sha(out/'dataset.json')}))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('root',type=Path);a.add_argument('out',type=Path);x=a.parse_args();merge(x.root,x.out)
