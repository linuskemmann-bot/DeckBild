"""Prepare an isolated read-only rejection probe on a COPY of the qualified
native header and proxy. No gate changes, no release, no GPU work by the probe.
Input: already instrumented upstream checkout (not an installed game).
"""
from pathlib import Path
import sys
root=Path(sys.argv[1]).resolve()/"OptiScaler"
header=root/"inputs/DeckBildLiveReadback.h"
proxy=root/"proxies/FfxApi_Proxy.h"
h=header.read_text(encoding="utf-8-sig");p=proxy.read_text(encoding="utf-8-sig")
def once(s,a,b):
    if s.count(a)!=1:raise ValueError("unexpected qualified source: "+a[:100])
    return s.replace(a,b)
# This method is separate from Record; it never alters admission or resource state.
# Only call after a real, freshly leased format rejection.
anchor=" Admission Status()noexcept{"
probe=r''' template<class Log>void ExplainRejectedTexture(const ffxDispatchDescHeader* h,
  const std::array<char,33>& run,const Admission& rejected,Log log)noexcept{
  if(rejected.code!=AdmissionCode::MotionFormat&&rejected.code!=AdmissionCode::DepthFormat)return;
  if(internal||!h||h->type!=FFX_API_DISPATCH_DESC_TYPE_UPSCALE||h->pNext)return;
  static std::mutex throttle;static UINT64 last=0;static unsigned sequence=0;
  std::scoped_lock tick(throttle);
  auto now=GetTickCount64();
  if(sequence>=32||(last&&now>=last&&now-last<5000))return;
  std::array<char,33> current{};
  if(!freshPermit(current)||current!=run)return;
  const auto& d=*reinterpret_cast<const ffxDispatchDescUpscale*>(h);
  auto l=static_cast<ID3D12GraphicsCommandList*>(d.commandList);
  auto z=static_cast<ID3D12Resource*>(d.depth.resource),m=static_cast<ID3D12Resource*>(d.motionVectors.resource);
  if(!l||l->GetType()!=D3D12_COMMAND_LIST_TYPE_DIRECT||!z||!m||z==m)return;
  const auto zd=z->GetDesc(),md=m->GetDesc();
  const bool planar=zd.Format==DXGI_FORMAT_R32G8X24_TYPELESS;
  // Collect a read-only snapshot of the downstream gate conditions even if
  // texture validation rejected. Do not retain resources or change list state.
  UINT snapshot=0,phase=0,deviceOK=0,regionOK=0,identityOK=0,reset=unsigned(d.reset!=0);
  auto id=identity(l);identityOK=unsigned(bool(id));
  {
   std::scoped_lock lock(lock_);
   auto* e=id?find(id.Get()):nullptr;const bool cover=covered(l),thread=e&&e->thread==GetCurrentThreadId();
   D3D12_RESOURCE_STATES zs{},ms{};
   const bool depth=e&&known(*e,z,zs,planar),motion=e&&known(*e,m,ms);
   snapshot=unsigned(hooksReady_)|unsigned(queueReady_)*2|unsigned(disabled_)*4|
    unsigned(cover)*8|unsigned(e!=nullptr)*16|unsigned(e&&e->open)*32|unsigned(thread)*64|
    unsigned(depth)*128|unsigned(motion)*256;
   phase=unsigned(slot_.phase);
  }
  ComPtr<ID3D12Device> device;
  deviceOK=unsigned(SUCCEEDED(l->GetDevice(IID_PPV_ARGS(&device)))&&device&&
     sameDevice(device.Get(),z)&&sameDevice(device.Get(),m)&&SUCCEEDED(device->GetDeviceRemovedReason()));
  regionOK=unsigned(validFloat(d.motionVectorScale.x,16384)&&validFloat(d.motionVectorScale.y,16384)&&
   d.motionVectorScale.x!=0&&d.motionVectorScale.y!=0&&d.renderSize.width>=Grid&&d.renderSize.height>=Grid&&
   d.renderSize.width<=d.depth.description.width&&d.renderSize.width<=d.motionVectors.description.width&&
   d.renderSize.height<=d.depth.description.height&&d.renderSize.height<=d.motionVectors.description.height);
  // Raw descriptors contain no addresses, pixels, filenames or user data.
  // Field order: FFX type, format, flags, depth, mips, state, width, height;
  // D3D12 dimension, format, flags, array, mips, samples, layout, width, height.
  char line[1024]{};
  const auto& a=d.motionVectors.description;const auto& b=d.depth.description;
  int n=snprintf(line,sizeof(line),
   "stage=live_texture_rejection revision=1 sequence=%u run=%s code=%u motion=%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%llu,%u depth=%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%llu,%u gates=%u,%u,%u,%u,%u,%u",
   sequence+1,run.data(),unsigned(rejected.code),
   unsigned(a.type),unsigned(a.format),unsigned(a.flags),unsigned(a.depth),unsigned(a.mipCount),unsigned(d.motionVectors.state),unsigned(a.width),unsigned(a.height),
   unsigned(md.Dimension),unsigned(md.Format),unsigned(md.Flags),unsigned(md.DepthOrArraySize),unsigned(md.MipLevels),unsigned(md.SampleDesc.Count),unsigned(md.Layout),static_cast<unsigned long long>(md.Width),unsigned(md.Height),
   unsigned(b.type),unsigned(b.format),unsigned(b.flags),unsigned(b.depth),unsigned(b.mipCount),unsigned(d.depth.state),unsigned(b.width),unsigned(b.height),
   unsigned(zd.Dimension),unsigned(zd.Format),unsigned(zd.Flags),unsigned(zd.DepthOrArraySize),unsigned(zd.MipLevels),unsigned(zd.SampleDesc.Count),unsigned(zd.Layout),static_cast<unsigned long long>(zd.Width),unsigned(zd.Height),
   snapshot,phase,identityOK,deviceOK,regionOK,reset);
  if(n>0&&n<int(sizeof(line))){try{log(line);++sequence;last=now;}catch(...){}}
 }
'''
# Keep existing Record body bit-for-bit unchanged.
h2=once(h,anchor,probe+anchor)
anchor2="                    DeckBildLiveReadback::state().Record(desc,GetTickCount64(),run,&a);"
p2=once(p,anchor2,anchor2+'''
                    DeckBildLiveReadback::state().ExplainRejectedTexture(desc,run,a,
                        [](const char* msg){LOG_INFO("DeckBild Realism live texture rejection: {}",msg);});''')
assert h2.replace(probe,"",1)==h
assert "bool Record(" in h2 and h2.split("bool Record(",1)[1]==h.split("bool Record(",1)[1]
header.write_text(h2,encoding="utf-8");proxy.write_text(p2,encoding="utf-8")
print("Prepared passive descriptor/gate probe; unchanged Record, no allocation or copy in probe")
