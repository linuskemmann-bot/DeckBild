"""Optional LOCAL Model B reference preparation, never a DeckBild runtime.
Requires a lawfully obtained vendor DLL and separately reviewed pinned converter.
No downloads, vendor execution, upload or automatic installation.
"""
import argparse,hashlib,json,os,subprocess,sys,tempfile
from pathlib import Path
SOURCE_SHA='2bc19bc09a7b89dd44f73e2ac0108fcc586e2154bdd0830f242f4f040e28789f'
SOURCE_BYTES=266424944
PACKAGE_SHA='2ce6f8bb07f18399a58120f9fb2f1152dd39d6b872370da7ee61b104e4165ae7'
PACKAGE_BYTES=226720962
PIN='6f12bd873f684c97d3a799c79148de16e40326f2'
def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def verify(path,size,sha):
    if not path.is_file() or path.is_symlink() or path.stat().st_size!=size or digest(path)!=sha:
        raise ValueError('input or output identity mismatch')
def git(root,*args):
    return subprocess.check_output(['git','-C',str(root),*args],text=True,timeout=15).strip()
def validate_converter(root):
    root=root.resolve(strict=True)
    if git(root,'rev-parse','HEAD')!=PIN:raise ValueError('converter revision mismatch')
    if git(root,'status','--porcelain','--untracked-files=all'):raise ValueError('converter checkout not clean')
    p=root/'tools/model_converter/write_runtime_package.py'
    if not p.is_file() or not p.resolve().is_relative_to(root):raise ValueError('converter unavailable')
    return p
def private_output(root,project,converter):
    root=root.resolve()
    if root.is_relative_to(project.resolve()) or root.is_relative_to(converter.resolve()):
        raise ValueError('vendor reference must remain outside source repositories')
    # Also refuse a different Git working tree.
    for p in (root,*root.parents):
        if (p/'.git').exists():raise ValueError('output inside Git checkout')
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    if (root/'nr-model-b-gfx1030.nrwgt').exists() or (root/'reference-report.json').exists():
        raise FileExistsError('refusing overwrite')
    return root
def convert(source,converter,out,authorized=False):
    if authorized is not True:raise PermissionError('confirm lawful source and applicable conversion permission explicitly')
    source=source.absolute();verify(source,SOURCE_BYTES,SOURCE_SHA)
    script=validate_converter(converter)
    project=Path(__file__).resolve().parents[3]
    out=private_output(out,project,converter)
    # Converter executes as a separate user process; it receives a data file,
    # never calls LoadLibrary through this wrapper. No network activity is needed.
    with tempfile.TemporaryDirectory(prefix='.nr-private-',dir=out) as d:
        p=Path(d)/'candidate.nrwgt'
        subprocess.run([sys.executable,'-E','-s',str(script),'--source',str(source),'--model','optimized','--output',str(p)],cwd=script.parent,timeout=600,check=True)
        verify(p,PACKAGE_BYTES,PACKAGE_SHA)
        target=out/'nr-model-b-gfx1030.nrwgt'
        # No overwrite even under a competing process. Keep bytes private.
        os.chmod(p,0o600);os.link(p,target)
    report={'source_sha256':SOURCE_SHA,'model':'optimized B','converter_commit':PIN,'package_sha256':PACKAGE_SHA,'package_bytes':PACKAGE_BYTES,'local_only':True,'runtime_approved':False,'benchmark_performed':False}
    fd=os.open(out/'reference-report.json',os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,'w') as f:json.dump(report,f,indent=2)
    return report
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',required=True,type=Path)
    p.add_argument('--converter',required=True,type=Path)
    p.add_argument('--output',required=True,type=Path)
    p.add_argument('--confirm-authorized',action='store_true')
    a=p.parse_args()
    print(json.dumps(convert(a.source,a.converter,a.output,a.confirm_authorized),indent=2))
if __name__=='__main__':main()
