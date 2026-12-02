"""Typed FP16 input vs FP32 storage of identical quantized scene data."""
import argparse,importlib.util,json
from pathlib import Path
spec=importlib.util.spec_from_file_location('risk_guard_d3d12',Path(__file__).with_name('risk-guard-d3d12.py'))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
EXPECTED='02037681689532012d4ccd9a0f5d1679b1bf4630834335c6243a236cffdc289e'
def main():
    a=argparse.ArgumentParser()
    for n in ('factory','exe','out'):a.add_argument(n,type=Path)
    p=a.parse_args();matches=[f for f in p.factory.rglob('*.npz') if m.sha(f)==EXPECTED];assert len(matches)==1
    for name,half in [('fp32',False),('fp16',True)]:
        m.run(matches[0],p.exe,p.out/name,'blend-0.125',(1,4),EXPECTED,True,True,quantized_color=True,fp16_color=half)
    rows=[]
    for case in ('fractional','reset'):
        for suffix in ('pack','on','off','linear','linear-off','linear-invalid','texture','texture-off','texture-invalid','original'):
            name=f'{case}-actual-{suffix}.f32'
            x=(p.out/'fp32'/name).read_bytes();y=(p.out/'fp16'/name).read_bytes()
            assert x==y,(case,suffix)
            rows.append({'case':case,'output':suffix,'bytes':len(x),'bit_exact':True})
    report={'status':'passed','model_sha256':EXPECTED,'actual_game_route':False,'actual_fsr_dispatch':False,'runtime_approved':False,'typed_input':'RGBA16F','corrected_output':'RGBA32F','compared':rows}
    (p.out/'fp16-color-report.json').write_text(json.dumps(report,indent=2)+'\n')
    print('fp16_color_json='+json.dumps(report))
if __name__=='__main__':main()
