import runpy,sys
from pathlib import Path
R=runpy.run_path(str(Path(__file__).with_name('render-rgb-environment.py')))
root=Path(sys.argv[1]).resolve();mode=sys.argv[2]
cases=[(7101,'train','bridge'),(7102,'train','bridge'),(7201,'validation','bridge')] if mode=='development' else [(8101,'test','pond'),(8102,'test','pond')]
for seed,split,family in cases:R['build'](root/split if mode=='development' else root,seed,split,family)
