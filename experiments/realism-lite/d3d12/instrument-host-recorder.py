"""Compile-test the owner recorder in the actual FSR fixture, not a game hook."""
import hashlib,sys
from pathlib import Path
src,dst,weights,header=map(Path,sys.argv[1:])
data=weights.read_bytes()
if len(data)!=1107*4:raise ValueError("qualified weight ABI")
# The source package was independently SHA-pinned by the workflow.
header.write_text("#pragma once\nstatic const unsigned char deckbild_qualified_weights[]={"+",".join(str(x) for x in data)+"};\n",encoding="ascii")
s=src.read_text(encoding="utf-8")
def rep(a,b):
    global s
    if s.count(a)!=1:raise ValueError("anchor "+a[:80])
    s=s.replace(a,b)
rep('#include "runway-host-slot.h"','#include "runway-host-slot.h"\n#include "runway-host-recorder.h"')
rep(' HostSlot hostSlot;', ''' HostSlot hostSlot;
 HostRecorder recorder;Res recycledColor,recycledDepth;
 if(sameList)req(recorder.Init(t.d.Get()),"host recorder init");''')
rep('   check(t.al->Reset());check(t.upAl->Reset());check(t.l->Reset(t.al.Get(),nullptr));','   if(!sameList){check(t.al->Reset());check(t.upAl->Reset());check(t.l->Reset(t.al.Get(),nullptr));}')
rep(' stage("model_resources");auto packed=t.buffer(',''' #ifdef DECKBILD_FSR_DIRECT
 if(sameList){
    auto td=color->GetDesc();td.Width=W*2;td.Height=H*2;td.Flags=D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS;
    auto target=t.resource(td,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
    auto dst=t.buffer(UINT64(pixels)*64,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
    auto rb=t.buffer(UINT64(pixels)*64,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
    auto consumer=t.pipe(L"runway-texture-read.hlsl",1,1,2);
    t.srvTex(target,19);t.uav(dst,20);
    // Simulate the engine overwriting the same input allocations each frame.
    // Original fixture uploads remain the source of the known reference data.
    auto reuse=[&](Res fresh,Res& recycled){
        if(!recycled){auto desc=fresh->GetDesc();recycled=t.resource(desc,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_COPY_DEST);}
        else t.transition(recycled,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_DEST);
        t.transition(fresh,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_SOURCE);
        t.l->CopyResource(recycled.Get(),fresh.Get());
        t.transition(fresh,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
        t.transition(recycled,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    };
    reuse(color,recycledColor);reuse(depth,recycledDepth);
    current.color=ffxApiGetResourceDX12(recycledColor.Get(),FFX_API_RESOURCE_STATE_COMPUTE_READ);
    current.depth=ffxApiGetResourceDX12(recycledDepth.Get(),FFX_API_RESOURCE_STATE_COMPUTE_READ);
    current.commandList=t.l.Get();current.upscaleSize={W*2,H*2};
    current.motionVectorScale={-2,2};current.jitterOffset={0,0};current.frameTimeDelta=16.667f;current.cameraFovAngleVertical=1;
    current.output=ffxApiGetResourceDX12(target.Get(),FFX_API_RESOURCE_STATE_UNORDERED_ACCESS);
    // Test harness, not a real game: the owner explicitly supplies all evidence
    // and is responsible for the original list, command allocator and FSR context.
    Evidence own=ev;own.dedicatedList=false;own.history=false;
    // The test owner sets its actual consumer bindings BEFORE the injected
    // recorder/FSR; afterwards only the sealed snapshot may restore them.
    UINT dims[]={W*2,H*2};
    t.bind(consumer,19,20);t.l->SetComputeRoot32BitConstants(2,2,dims,0);
    D3D12_ROOT_SIGNATURE_DESC emptyDesc{};ComPtr<ID3DBlob> emptyBlob,emptyError;
    check(D3D12SerializeRootSignature(&emptyDesc,D3D_ROOT_SIGNATURE_VERSION_1,&emptyBlob,&emptyError));
    ComPtr<ID3D12RootSignature> graphicsRoot;
    check(t.d->CreateRootSignature(0,emptyBlob->GetBufferPointer(),emptyBlob->GetBufferSize(),IID_PPV_ARGS(&graphicsRoot)));
    t.l->SetGraphicsRootSignature(graphicsRoot.Get());
    HostRestore restored,unsealed;
    const UINT64 generation=frame+1;
    char recoveryOpt[8]{};
    const bool privateRecovery=GetEnvironmentVariableA("DECKBILD_TEST_PRIVATE_RECOVERY",recoveryOpt,8)==1&&recoveryOpt[0]=='1';
    const UINT64 native=privateRecovery?UINT64(frame)*2:UINT64(frame);
    char poolOpt[8]{};
    const bool poolPrivate=privateRecovery&&GetEnvironmentVariableA("DECKBILD_TEST_PRIVATE_POOL",poolOpt,8)==1&&poolOpt[0]=='1';
    HostRestore::Param layout[]={{HostRestore::Kind::Table,0},{HostRestore::Kind::Table,0},{HostRestore::Kind::Constants,2}};
    ID3D12DescriptorHeap* heaps[]={t.heap.Get()};
    req(restored.Begin(t.d.Get(),t.l.Get(),generation)&&restored.Pipeline(generation,consumer.ps.Get())&&restored.Heaps(generation,1,heaps),"host snapshot setup");
    req(restored.Signature(generation,true,consumer.root.Get(),layout,3)&&restored.Signature(generation,false,graphicsRoot.Get(),nullptr,0),"host snapshot signature");
    req(restored.Address(generation,true,0,HostRestore::Kind::Table,t.gpu(19).ptr)&&restored.Address(generation,true,1,HostRestore::Kind::Table,t.gpu(20).ptr),"host snapshot tables");
    req(restored.Constants(generation,true,2,0,1,dims)&&!restored.Seal(generation,true)&&restored.Constants(generation,true,2,1,1,dims+1)&&restored.Seal(generation,true),"host snapshot constants");
    std::vector<ComPtr<IUnknown>> hostDeps;
    for(auto* r:{target.Get(),dst.Get(),rb.Get()}){ComPtr<IUnknown> ref=r;hostDeps.push_back(ref);}
    ffxDispatchDescUpscale next=current;
    auto attempt=[&](const ffxDispatchDescUpscale& input,const Evidence& e,UINT64 gen,UINT64 native,bool restore,bool recovery=false){
        return recorder.TryRecordHistoryLateRestorable(input,t.l.Get(),gen,native,e,flags,-2,2,.25f,-.5f,restore?restored:unsealed,hostDeps,true,false,directOn,next,recovery,recovery,recovery&&poolPrivate);
    };
    req(!attempt(current,own,frame+1,frame,false),"unproven restore admitted");
    req(!recorder.TryRecordHistoryLateRestorable(current,t.l.Get(),frame+1,frame,own,flags,-2,2,.25f,-.5f,restored,hostDeps,false,false,directOn,next),"unproven copy states admitted");
    if(!frame){auto noReset=current;noReset.reset=false;req(!attempt(noReset,own,1,0,true),"historyless first frame admitted");}
    if(frame&&!reset)req(!attempt(current,own,frame+2,frame+1,true),"history gap admitted");
    auto missing=own;missing.ownership=false;
    req(!attempt(current,missing,frame+1,frame,true),"unproven owner admitted");
    auto bad=current;bad.color.state=FFX_API_RESOURCE_STATE_COMMON;
    req(!attempt(bad,own,frame+1,frame,true),"bad state admitted");
    bad=current;bad.commandList=t.original.Get();
    req(!attempt(bad,own,frame+1,frame,true),"wrong host list admitted");
    req(!recorder.Busy()&&next.color.resource==current.color.resource,"denied call changed candidate");
    if(frame)req(!attempt(current,own,frame,frame-1,true),"stale generation admitted");
    req(attempt(current,own,frame+1,native,true,privateRecovery),"host recorder denied valid frame");
    req(next.reset==current.reset,"private recovery modified FSR reset");
    if(poolPrivate){
       req(recorder.ReusedScratch()==frame&&recorder.ReusedHistory()==(frame>1?frame-1:0),"private buffer reuse count mismatch");
       std::cout<<"private_pool_frame="<<frame<<" scratch_reuses="<<recorder.ReusedScratch()<<" history_reuses="<<recorder.ReusedHistory()<<"\\n";
    }
    if(privateRecovery)std::cout<<"private_recovery_frame="<<frame<<" native="<<native<<" game_reset="<<current.reset<<" descriptor_reset_unchanged=1\\n";
    req(recorder.Busy()&&!recorder.Retire()&&!recorder.HistoryReady(native),"history promoted before submit");
    req(next.color.resource!=current.color.resource&&next.output.resource==current.output.resource&&next.commandList==current.commandList,"descriptor changed");
    req(!attempt(current,own,frame+2,frame+1,true),"busy recorder reused");
    auto rc=provider->fn.Dispatch(&ctx,&next.header);
    std::cout<<"direct_fsr_dispatch_rc="<<rc<<"\\n";
    req(rc==FFX_API_RETURN_OK,"host fixture FSR dispatch failed");
    t.transition(target,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    req(restored.Replay(t.l.Get(),generation),"host restore after actual FSR denied");t.l->Dispatch((W*2+7)/8,(H*2+7)/8,1);
    t.transition(dst,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);t.l->CopyResource(rb.Get(),dst.Get());
    HRESULT hr=t.l->Close();check(hr);req(recorder.LateClosed(t.l.Get(),frame+1,hr),"late close denied");
    ID3D12CommandList* batch[]={t.l.Get()};t.q->ExecuteCommandLists(1,batch);
    req(recorder.LateExecuted(t.q.Get(),1,batch,frame+1),"actual late queue receipt denied");
    check(t.q->Signal(t.fence.Get(),++t.signal));t.wait();
    req(!recorder.Retire()&&recorder.Busy()&&!recorder.HistoryReady(native),"released before reset");
    check(t.al->Reset());hr=t.l->Reset(t.al.Get(),nullptr);check(hr);
    req(recorder.LateReset(t.l.Get(),frame+1,hr),"late reset denied");
    req(recorder.Retire()&&!recorder.Busy()&&!recorder.Retire()&&recorder.HistoryReady(native),"host recorder retirement failed");
    std::cout<<"host_restore_frame="<<frame<<" sealed_before_record=1 replay_after_fsr=1 consumer_dispatch=1\\n";
    std::cout<<"late_owner_frame="<<frame<<" actual_queue=1 reset_gated=1 retired=1\\n";
    t.save(rb,out+"-queued-upscale.f32");t.debugCheck();
    std::cout<<"owned_history_frame="<<frame<<" private_copy=1 recycled_engine_inputs=1 retired=1 reset="<<reset<<"\\n";
    std::cout<<"host_slot_frame="<<frame<<" exact_owner_receipt=1 retired=1\\n";
    std::cout<<"host_recorder_frame="<<frame<<" reserved_before_record=1 denied_without_commands=1 owner_submits=1\\n";
    std::cout<<"same_list_fsr=1 frame="<<frame<<" reset="<<reset<<" on="<<directOn<<" fence="<<t.signal<<" submissions=1 intermediate_cpu_wait=0\\n";
    historyColor=color;historyDepth=depth;historyFrame=frame;
    std::cout<<"sequence_frame="<<frame<<" reset="<<reset<<" consumer_fence="<<t.signal<<" gpu_history="<<gpuHistory<<" history_reuploads="<<(gpuHistory?0:2)<<"\\n";
    continue;
 }
 #endif
 stage("model_resources");auto packed=t.buffer(''')
dst.write_text(s,encoding="utf-8")
