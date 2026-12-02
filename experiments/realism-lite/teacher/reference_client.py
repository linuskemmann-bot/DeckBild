"""Explicit local runner for the audited unofficial NVIDIA PNG CLI.
Dry-run by default; no third-party code or weight download, no automatic
GPU installation. Actual Windows hardware run is not part of CI.
"""
import argparse,json,platform,re,subprocess
from pathlib import Path
from static_reference import verify,read_png,read_receipt
from sequence_dataset import sha
from reference_replay import expect,dump
CLIENT_COMMIT='669d8cd5695081288d000fb04717209a4f29a8be'
FLAGS=['--diagnostics','1','--output-scale','1','--transfer','code','--gpu-format','fp16','--mv','absent','--depth','absent','--control-mask','absent','--enabled','1']
def plan(packet,client,out):
    m=verify(packet)
    return {'packet_sha256':sha(packet/'packet.json'),'client_source_commit':CLIENT_COMMIT,'mode':m['mode'],'commands':[[str(client.resolve()),str((packet/c['file']).resolve()),str((out/c['file']).resolve()),*FLAGS] for c in m['frames']],'executes':False}
def diagnostic(text):
    def line(prefix):
        matches=[s[len(prefix):].strip() for s in text.splitlines() if s.startswith(prefix)]
        expect(len(matches)==1 and matches[0],'missing or ambiguous '+prefix);return matches[0]
    for k in ('Feature create: ','Feature evaluate: ','Overall image evaluation result: ','Feature release: ','DLSSNR direct shutdown: '):
        expect(line(k).startswith('Success ('),'unsuccessful '+k)
    expect(line('PCI vendor=').startswith('0x10DE'),'not NVIDIA GPU')
    expect(line('D3D12 device removed reason after execution: ')=='HRESULT 0x00000000','device error')
    expect(line('Frames: ').startswith('1 Reset: first frame only'),'wrong frame history')
    return {'hardware':line('GPU: '),'driver':line('DXGI driver: '),'runtime_version':line('DLSSNR DLL version: '),'runtime_path':line('DLSSNR DLL module: '),'shim_path':line('Immediate-caller shim module: '),'controls':line('Controls: '),'transfer':line('Color conversion: '),'resources':line('Resources: ')}
def execute(packet,client,out,client_hash,runtime_hash,shim_hash,license_basis):
    expect(platform.system()=='Windows','actual client requires Windows and supported NVIDIA GPU')
    expect(client.name.lower()=='dlssnr-image.exe' and client.is_file(),'trusted local CLI required')
    expect(len(license_basis.strip())>10,'explicit license basis required')
    client=client.resolve();runtime=client.parent/'nvngx_dlssnr.dll';shim=client.parent/'caller'/'nvngx.dll'
    for f,h in ((client,client_hash),(runtime,runtime_hash),(shim,shim_hash)):
        expect(re.fullmatch('[a-f0-9]{64}',h or '') is not None and f.is_file() and sha(f)==h,'binary hash mismatch '+f.name)
    m=verify(packet);out.mkdir(parents=True,exist_ok=False);capture=plan(packet,client,out);dump(out/'plan.json',capture)
    rows=[];provenance=None
    for c,cmd in zip(m['frames'],capture['commands']):
        output=out/c['file']
        p=subprocess.run(cmd,cwd=client.parent,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=180,check=False)
        log=out/(c['id']+'-stdout.log');log.write_bytes(p.stdout)
        expect(p.returncode==0,'provider execution failed '+c['id'])
        d=output.with_name(output.stem+'_diagnostic.log');expect(d.is_file(),'missing diagnostics')
        info=diagnostic(d.read_text(encoding='utf-8',errors='replace'))
        expect(Path(info['runtime_path']).resolve()==runtime.resolve() and Path(info['shim_path']).resolve()==shim.resolve(),'unexpected loaded module')
        if provenance is None:provenance=info
        else:expect(provenance==info,'provider settings changed')
        read_png(output,c['shape'])
        rows.append({'id':c['id'],'file':output.name,'input_sha256':c['sha256'],'output_sha256':sha(output),'reset':True,'diagnostic_sha256':sha(d),'stdout_sha256':sha(log)})
    # Refuse to mint a receipt if the supplied module bytes changed mid-run.
    for f,h in ((client,client_hash),(runtime,runtime_hash),(shim,shim_hash)):expect(sha(f)==h,'binary changed')
    dump(out/'receipt.json',{'provider':'nvidia_dll_via_unofficial_client','implementation':'NVIDIA DLL via local unofficial media PoC, not supported official integration','commit':CLIENT_COMMIT,'runtime_sha256':runtime_hash,'client_sha256':client_hash,'shim_sha256':shim_hash,'hardware':provenance['hardware'],'driver':provenance['driver'],'runtime_version':provenance['runtime_version'],'settings':json.dumps({'flags':FLAGS,'actual':provenance},sort_keys=True),'license_basis':license_basis,'packet_sha256':sha(packet/'packet.json'),'mode':m['mode'],'encoding':m['encoding'],'frames':rows})
    read_receipt(packet,out)
if __name__=='__main__':
    a=argparse.ArgumentParser()
    for n in ('packet','client','out'):a.add_argument(n,type=Path)
    a.add_argument('--execute',action='store_true');a.add_argument('--client-sha256');a.add_argument('--runtime-sha256');a.add_argument('--shim-sha256');a.add_argument('--license-basis',default='')
    x=a.parse_args()
    if not x.execute:print(json.dumps(plan(x.packet,x.client,x.out),indent=2))
    else:execute(x.packet,x.client,x.out,x.client_sha256,x.runtime_sha256,x.shim_sha256,x.license_basis)
