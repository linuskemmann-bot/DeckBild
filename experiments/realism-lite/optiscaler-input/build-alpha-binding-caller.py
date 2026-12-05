"""Independent D3D12/FFX caller. No DeckBild observation code or fake receipts."""
from pathlib import Path
import subprocess,sys
out=Path(sys.argv[1])
here=Path(__file__).resolve().parent
subprocess.run([sys.executable,str(here/"build-native-version-dispatch-fixture.py"),str(out)],check=True)
s=out.read_text()
def once(a,b):
    global s
    if s.count(a)!=1:raise ValueError("fixture anchor "+a[:80])
    s=s.replace(a,b)
once('#include <regex>','#include <regex>\n#include <d3dcompiler.h>')
# Place context creation before reset: internal provider init must not
# overwrite the new host generation or evict its newly created roots.
a=s.index(" ffxOverrideVersion v{};")
b=s.index(" ffxDispatchDescUpscale d{};",a)
create=s[a:b]
s=s[:a]+s[b:]
once(" QueueWork work(device);"," QueueWork work(device);\n"+create)
once(" require(provider.fn.Dispatch(&context,&d.header)==FFX_API_RETURN_OK);",'''
 // Host-owned pipeline bindings, through actual device/list vtables.
 D3D12_DESCRIPTOR_RANGE srvRange{};srvRange.RangeType=D3D12_DESCRIPTOR_RANGE_TYPE_SRV;
 srvRange.NumDescriptors=1;srvRange.BaseShaderRegister=0;
 D3D12_ROOT_PARAMETER params[2]{};
 params[0].ParameterType=D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE;
 params[0].DescriptorTable.NumDescriptorRanges=1;params[0].DescriptorTable.pDescriptorRanges=&srvRange;
 params[0].ShaderVisibility=D3D12_SHADER_VISIBILITY_ALL;
 params[1].ParameterType=D3D12_ROOT_PARAMETER_TYPE_32BIT_CONSTANTS;
 params[1].Constants.Num32BitValues=2;params[1].ShaderVisibility=D3D12_SHADER_VISIBILITY_ALL;
 D3D12_ROOT_SIGNATURE_DESC rd{};rd.NumParameters=2;rd.pParameters=params;
 ComPtr<ID3DBlob> blob,error;
 check(D3D12SerializeRootSignature(&rd,D3D_ROOT_SIGNATURE_VERSION_1,&blob,&error));
 ComPtr<ID3D12RootSignature> cr,gr;
 check(device->CreateRootSignature(0,blob->GetBufferPointer(),blob->GetBufferSize(),IID_PPV_ARGS(&cr)));
 D3D12_ROOT_SIGNATURE_DESC emptyRoot{};blob.Reset();error.Reset();
 check(D3D12SerializeRootSignature(&emptyRoot,D3D_ROOT_SIGNATURE_VERSION_1,&blob,&error));
 check(device->CreateRootSignature(0,blob->GetBufferPointer(),blob->GetBufferSize(),IID_PPV_ARGS(&gr)));
 const char code[]="[numthreads(1,1,1)]void main(){}";
 ComPtr<ID3DBlob> shader;error.Reset();
 check(D3DCompile(code,sizeof(code)-1,nullptr,nullptr,nullptr,"main","cs_5_0",0,0,&shader,&error));
 D3D12_COMPUTE_PIPELINE_STATE_DESC ps{};ps.pRootSignature=cr.Get();ps.CS={shader->GetBufferPointer(),shader->GetBufferSize()};
 ComPtr<ID3D12PipelineState> pso;check(device->CreateComputePipelineState(&ps,IID_PPV_ARGS(&pso)));
 D3D12_DESCRIPTOR_HEAP_DESC hd{};hd.NumDescriptors=1;hd.Type=D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV;
 hd.Flags=D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE;
 ComPtr<ID3D12DescriptorHeap> heap;check(device->CreateDescriptorHeap(&hd,IID_PPV_ARGS(&heap)));
 device->CreateShaderResourceView(color.gpu.Get(),nullptr,heap->GetCPUDescriptorHandleForHeapStart());
 ID3D12DescriptorHeap* heaps[]={heap.Get()};
 work.l->SetPipelineState(pso.Get());work.l->SetDescriptorHeaps(1,heaps);
 work.l->SetComputeRootSignature(cr.Get());work.l->SetGraphicsRootSignature(gr.Get());
 work.l->SetComputeRootDescriptorTable(0,heap->GetGPUDescriptorHandleForHeapStart());
 work.l->SetComputeRoot32BitConstant(1,17,0);
 if(round!=1)work.l->SetComputeRoot32BitConstant(1,23,1);
 std::cout<<"CALLER_BINDINGS round="<<round<<" complete="<<(round!=1)<<std::endl;
 require(provider.fn.Dispatch(&context,&d.header)==FFX_API_RETURN_OK);''')
for forbidden in ("RealismBindingObserve","InspectProvider","fsr_provider_binding_probe","DeckBildLiveReadback","DetourAttach","owner_verified"):
    assert forbidden not in s,forbidden
out.write_text(s)
print("PASS independent caller creates actual complete/partial D3D12 bindings; no observer linkage")
