"""Extend the real repeated-readback fixture with mixed shader-read states.
No game files, simulated receipts or publication. Both resource state
combinations are explicitly recorded by actual D3D12 calls.
"""
from pathlib import Path
import sys
p=Path(sys.argv[1])
s=p.read_text()
def once(a,b):
    global s
    if s.count(a)!=1: raise ValueError("fixture anchor "+a[:100])
    s=s.replace(a,b)
once(" auto motion=halfMotion(device,work.l.Get(),W,H);",''' auto motion=halfMotion(device,work.l.Get(),W,H);
 const auto compute=D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE;
 const auto both=D3D12_RESOURCE_STATES(UINT(compute)|UINT(D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE));
 const auto depthRead=D3D12_RESOURCE_STATE_DEPTH_READ;
 const auto zState=D3D12_RESOURCE_STATES(UINT(round==1?compute:both)|UINT(depthRead));
 const auto mState=round==0?compute:both;
 if(zState!=compute)transition(work.l.Get(),depth.gpu.Get(),compute,zState);
 if(mState!=compute)transition(work.l.Get(),motion.gpu.Get(),compute,mState);
 // Explicit non-compute state must never admit a readback.
 transition(work.l.Get(),depth.gpu.Get(),zState,D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
 // More than 64 live, unrelated but same-format resources in this list.
 // Retain every allocation through submission/fence, no fake barrier events.
 std::vector<ComPtr<ID3D12Resource>> churn;churn.reserve(96);
 auto churnDesc=motion.gpu->GetDesc();churnDesc.Width=16;churnDesc.Height=16;
 for(UINT i=0;i<96;++i){
  auto extra=allocate(device,churnDesc,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_COPY_DEST);
  transition(work.l.Get(),extra.Get(),D3D12_RESOURCE_STATE_COPY_DEST,compute);
  churn.push_back(extra);
 }
''')
once("  DeckBildLiveReadback::Admission admission{};require(journal.Record",'''  DeckBildLiveReadback::Admission wrongState{};
  require(!journal.Record(&d.header,GetTickCount64(),run,&wrongState));
  require(wrongState.code==DeckBildLiveReadback::AdmissionCode::DepthState);
  transition(work.l.Get(),depth.gpu.Get(),D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE,zState);
  transition(work.l.Get(),motion.gpu.Get(),mState,D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
  require(!journal.Record(&d.header,GetTickCount64(),run,&wrongState));
  require(wrongState.code==DeckBildLiveReadback::AdmissionCode::MotionState);
  transition(work.l.Get(),motion.gpu.Get(),D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE,mState);
  // A distinct native resource with the exact same description and legal
  // initial state has no observed transition in this list. It must not
  // inherit the original resource's state proof.
  auto otherDepth=allocate(device,depth.gpu->GetDesc(),D3D12_HEAP_TYPE_DEFAULT,zState);
  auto otherMotion=allocate(device,motion.gpu->GetDesc(),D3D12_HEAP_TYPE_DEFAULT,mState);
  auto other=d;other.depth=ffxApiGetResourceDX12(otherDepth.Get());
  require(!journal.Record(&other.header,GetTickCount64(),run,&wrongState));
  require(wrongState.code==DeckBildLiveReadback::AdmissionCode::DepthState);
  other=d;other.motionVectors=ffxApiGetResourceDX12(otherMotion.Get());
  require(!journal.Record(&other.header,GetTickCount64(),run,&wrongState));
  require(wrongState.code==DeckBildLiveReadback::AdmissionCode::MotionState);
  std::cout<<"UNTRACKED_RESOURCE_REJECTED round="<<round+1<<std::endl;
  // Stress both retired and simultaneously open list capacity with real
  // Reset/Close hooks. Never discard the measured open generation.
  std::vector<ComPtr<ID3D12CommandAllocator>> allocators;
  std::vector<ComPtr<ID3D12GraphicsCommandList>> lists;
  for(UINT k=0;k<44;++k){
   ComPtr<ID3D12CommandAllocator> ca;ComPtr<ID3D12GraphicsCommandList> cl;
   check(device->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT,IID_PPV_ARGS(&ca)));
   check(device->CreateCommandList(0,D3D12_COMMAND_LIST_TYPE_DIRECT,ca.Get(),nullptr,IID_PPV_ARGS(&cl)));
   check(cl->Close());check(ca->Reset());check(cl->Reset(ca.Get(),nullptr));
   if(k<24)check(cl->Close());
   allocators.push_back(ca);lists.push_back(cl);
  }
  std::cout<<"LIST_CHURN retired=24 open=20"<<std::endl;
  DeckBildLiveReadback::Admission admission{};require(journal.Record''')
once(" auto closed=work.l->Close();check(closed);",''' // Subsequent real transitions use the original exact state, not a
 // hard-coded compute-only state. Exercise restoration on both inputs.
 transition(work.l.Get(),depth.gpu.Get(),zState,D3D12_RESOURCE_STATE_DEPTH_WRITE);
 transition(work.l.Get(),motion.gpu.Get(),mState,D3D12_RESOURCE_STATE_COPY_DEST);
 auto closed=work.l->Close();check(closed);''')
once('  require(!journal.Poll(none)&&std::memcmp(before.data(),&d,sizeof(d))==0);','  require(!journal.Poll(none)&&std::memcmp(before.data(),&d,sizeof(d))==0);\n  for(UINT k=24;k<lists.size();++k)check(lists[k]->Close());')
once('  std::cout<<"INDEPENDENT_GPU_READ round="','  std::cout<<"MIXED_STATE_RESTORED depth="<<UINT(zState)<<" motion="<<UINT(mState)<<" churn="<<churn.size()<<std::endl;\n  std::cout<<"INDEPENDENT_GPU_READ round="')
p.write_text(s)
