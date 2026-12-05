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
 const auto zState=round==1?compute:both;
 const auto mState=round==0?compute:both;
 if(zState!=compute)transition(work.l.Get(),depth.gpu.Get(),compute,zState);
 if(mState!=compute)transition(work.l.Get(),motion.gpu.Get(),compute,mState);
 // Explicit non-compute state must never admit a readback.
 transition(work.l.Get(),depth.gpu.Get(),zState,D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
''')
once("  DeckBildLiveReadback::Admission admission{};require(journal.Record",'''  DeckBildLiveReadback::Admission wrongState{};
  require(!journal.Record(&d.header,GetTickCount64(),run,&wrongState));
  require(wrongState.code==DeckBildLiveReadback::AdmissionCode::DepthState);
  transition(work.l.Get(),depth.gpu.Get(),D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE,zState);
  transition(work.l.Get(),motion.gpu.Get(),mState,D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
  require(!journal.Record(&d.header,GetTickCount64(),run,&wrongState));
  require(wrongState.code==DeckBildLiveReadback::AdmissionCode::MotionState);
  transition(work.l.Get(),motion.gpu.Get(),D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE,mState);
  DeckBildLiveReadback::Admission admission{};require(journal.Record''')
once(" auto closed=work.l->Close();check(closed);",''' // Subsequent real transitions use the original exact state, not a
 // hard-coded compute-only state. Exercise restoration on both inputs.
 transition(work.l.Get(),depth.gpu.Get(),zState,D3D12_RESOURCE_STATE_DEPTH_WRITE);
 transition(work.l.Get(),motion.gpu.Get(),mState,D3D12_RESOURCE_STATE_COPY_DEST);
 auto closed=work.l->Close();check(closed);''')
once('  std::cout<<"INDEPENDENT_GPU_READ round="','  std::cout<<"MIXED_STATE_RESTORED depth="<<UINT(zState)<<" motion="<<UINT(mState)<<std::endl;\n  std::cout<<"INDEPENDENT_GPU_READ round="')
p.write_text(s)
