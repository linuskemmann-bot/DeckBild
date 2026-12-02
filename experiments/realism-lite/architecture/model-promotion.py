"""Fail-closed offline promotion policy for independently frozen research models.
No executable loads, external assets, hardware claims or release actions.
"""
import json, math, hashlib, argparse
from pathlib import Path
import numpy as np
BUDGET_MS=2.0
RESERVE_MIB=2048
def digest(p):
    flat=np.asarray(p['weights'],dtype='<f4')
    if len(flat)!=p['parameters'] or not np.isfinite(flat).all():raise ValueError('bad weight data')
    return hashlib.sha256(flat.tobytes()).hexdigest()
def finite(x):
    return isinstance(x,(float,int)) and not isinstance(x,bool) and math.isfinite(x)
def assess(training,holdout,models,parity=None,hardware=None,route=None):
    """Report only, never modify model registry or release channel."""
    n=training.get('preselected');reasons=[]
    if not n:return {'candidate':None,'promote':False,'reasons':['no_validation_candidate']}
    t=training.get('models',{}).get(n,{});p=models.get(n)
    if not isinstance(p,dict) or digest(p)!=p.get('sha256') or p.get('sha256')!=t.get('sha256') or p.get('runtime_approved') is not False:
        return {'candidate':n,'promote':False,'reasons':['model_integrity']}
    sha=p['sha256']
    if t.get('validation_gate') is not True or n not in training.get('pareto',[]):reasons.append('validation_gate')
    cases=holdout.get('cases',{})
    if holdout.get('preselected')!=n or holdout.get('preselected_gate') is not True or holdout.get('gates',{}).get(n) is not True or not cases or not all(v.get(n,{}).get('gate') is True for v in cases.values()):
        reasons.append('independent_quality')
    if not isinstance(parity,dict) or parity.get('model_sha256')!=sha or parity.get('actual_gpu_readback') is not True or parity.get('bypass_exact') is not True or parity.get('alpha_exact') is not True or not finite(parity.get('output_max_error')) or not 0<=parity['output_max_error']<=.0015:
        reasons.append('gpu_parity')
    # Never promote based on standalone timings, software GPU or a claim of
    # native-vs-generated FPS. Evidence must be bound to the exact model and
    # the actual game route, collected through an approved device test.
    if not isinstance(hardware,dict) or hardware.get('model_sha256')!=sha or hardware.get('physical_deck') is not True or hardware.get('actual_game_route') is not True or hardware.get('safe_rollback') is not True or hardware.get('start_and_resume_passed') is not True or hardware.get('native_frame_identity_verified') is not True or hardware.get('output_extent')!=[1280,800] or not finite(hardware.get('p95_correction_ms')) or not 0<hardware['p95_correction_ms']<=BUDGET_MS or not finite(hardware.get('min_available_mib')) or hardware['min_available_mib']<RESERVE_MIB:
        reasons.append('physical_game_budget')
    if not isinstance(route,dict) or route.get('model_sha256')!=sha or route.get('pre_ui_verified') is not True or route.get('queue_owner_verified') is not True or route.get('resource_state_verified') is not True or route.get('lifetime_verified') is not True or route.get('color_encoding_verified') is not True:
        reasons.append('scene_route')
    return {'candidate':n,'model_sha256':sha,'promote':not reasons,'reasons':reasons,'automatic_release':False,'budget_ms':BUDGET_MS,'reserve_mib':RESERVE_MIB}
def main(root,holdout,out):
    t=json.loads((root/'training-report.json').read_text())
    m={n:json.loads((root/(n+'.json')).read_text()) for n in t['models']}
    h=json.loads(holdout.read_text());r=assess(t,h,m)
    out.write_text(json.dumps(r,indent=2,allow_nan=False)+'\n')
    print('promotion_decision_json='+json.dumps(r,allow_nan=False))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('frozen',type=Path);a.add_argument('holdout',type=Path);a.add_argument('out',type=Path);x=a.parse_args();main(x.frozen,x.holdout,x.out)
