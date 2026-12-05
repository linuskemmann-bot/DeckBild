// SPDX-License-Identifier: GPL-3.0-or-later
// Experimental exact-format same-list sparse readback. No shader/heap/root binding
// changes, no queue switch, no CPU wait. Local aggregate output only.
// Only admit explicit same-generation legacy transitions and non-aliased resources.
// A missing lifecycle proof permanently quarantines the one bounded slot.
#pragma once
#include <windows.h>
#include <d3d12.h>
#include <wrl/client.h>
#include <ffx_upscale.h>
#include <array>
#include <algorithm>
#include <utility>
#include <mutex>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <cstdio>
#include <locale.h>
namespace DeckBildLiveReadback {
using Microsoft::WRL::ComPtr;
inline thread_local bool internal=false;
struct Internal {bool before=internal;Internal(){internal=true;}~Internal(){internal=before;}};
inline ComPtr<IUnknown> identity(IUnknown* p) noexcept {
 ComPtr<IUnknown> id;if(p)p->QueryInterface(IID_PPV_ARGS(&id));return id;
}
inline bool sameDevice(ID3D12Device* d,ID3D12DeviceChild* r)noexcept{
 ComPtr<ID3D12Device> owner;return d&&r&&SUCCEEDED(r->GetDevice(IID_PPV_ARGS(&owner)))&&identity(d).Get()==identity(owner.Get()).Get();
}
inline bool enabled()noexcept{
 static const bool result=[](){char app[32]{},inspect[8]{},submit[8]{};
 return GetEnvironmentVariableA("SteamAppId",app,32)==6&&std::memcmp(app,"292030",6)==0&&
 GetEnvironmentVariableA("DECKBILD_REALISM_INSPECT",inspect,8)==1&&inspect[0]=='1'&&
 GetEnvironmentVariableA("DECKBILD_REALISM_SUBMIT_OBSERVE",submit,8)==1&&submit[0]=='1';}();
 return result;
}
// The existing profile opts in to passive hooks; only a fresh local Lab
// lease permits copying. No launch-option flag enables GPU work. Open a fixed
// adjacent filename, never a user-provided path. Fail closed on every error.
inline bool freshPermit(std::array<char,33>& run) noexcept {
 if(!enabled())return false;
 HMODULE module=nullptr;
 if(!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS|GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
      reinterpret_cast<LPCWSTR>(&freshPermit),&module))return false;
 wchar_t path[32768]{};auto n=GetModuleFileNameW(module,path,32768);
 if(!n||n>=32768)return false;
 while(n&&path[n-1]!=L'\\'&&path[n-1]!=L'/')--n;
 constexpr wchar_t name[]=L"DeckBildLiveMeasurement.lease";
 if(!n||n+sizeof(name)/sizeof(wchar_t)>32768)return false;
 std::memcpy(path+n,name,sizeof(name));
 HANDLE f=CreateFileW(path,GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,nullptr,
      OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL|FILE_FLAG_OPEN_REPARSE_POINT,nullptr);
 if(f==INVALID_HANDLE_VALUE)return false;
 BY_HANDLE_FILE_INFORMATION info{};char raw[80]{};DWORD bytes=0;
 bool ok=GetFileInformationByHandle(f,&info)&&!(info.dwFileAttributes&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT))&&
      info.nNumberOfLinks==1&&info.nFileSizeHigh==0&&info.nFileSizeLow==53&&ReadFile(f,raw,sizeof(raw),&bytes,nullptr)&&bytes==53;
 CloseHandle(f);
 if(!ok||std::memcmp(raw,"DBLIVE1 ",8)||raw[40]!=' '||raw[52]!='\n')return false;
 for(unsigned i=8;i<40;++i)if(!((raw[i]>='0'&&raw[i]<='9')||(raw[i]>='a'&&raw[i]<='f')))return false;
 UINT64 expiry=0;for(unsigned i=41;i<52;++i){if(raw[i]<'0'||raw[i]>'9')return false;expiry=expiry*10+unsigned(raw[i]-'0');}
 FILETIME ft{};GetSystemTimeAsFileTime(&ft);ULARGE_INTEGER t{};t.LowPart=ft.dwLowDateTime;t.HighPart=ft.dwHighDateTime;
 constexpr UINT64 epoch=116444736000000000ull;if(t.QuadPart<epoch)return false;
 UINT64 now=(t.QuadPart-epoch)/10000000ull;
 if(expiry<=now||expiry-now>15)return false;
 std::memcpy(run.data(),raw+8,32);run[32]=0;return true;
}
inline bool permit(std::array<char,33>& run,bool* checked=nullptr)noexcept{
 if(checked)*checked=false;
 // At most one filesystem check per second, no cached positive authorization.
 // The check is performed only on a candidate recording opportunity.
 static std::mutex m;static UINT64 last=0;
 std::scoped_lock lock(m);auto now=GetTickCount64();
 if(last&&now>=last&&now-last<1000)return false;last=now;
 if(checked)*checked=true;
 return freshPermit(run);
}
// A revision witness is emitted only from the actual provider after a fresh
// lease check. The default fixture header must never impersonate a built DLL.
#ifdef DECKBILD_READBACK_BUILD_ID
template<class Log> void ReportIdentity(const std::array<char,33>& run,Log&& log)noexcept{
 static std::mutex guard;static std::array<char,33> previous{};static unsigned emitted=0;
 std::scoped_lock lock(guard);
 if(emitted>=32||run==previous||run[32]!=0)return;
 for(unsigned i=0;i<32;++i)if(!((run[i]>='0'&&run[i]<='9')||(run[i]>='a'&&run[i]<='f')))return;
 constexpr char build[]=DECKBILD_READBACK_BUILD_ID;
 static_assert(sizeof(build)==41,"expected full git revision");
 char msg[160]{};
 // Keep revision in the immutable format literal, not an optimizable local array.
 const int n=std::snprintf(msg,sizeof(msg),"stage=live_readback_identity run=%s build=" DECKBILD_READBACK_BUILD_ID,run.data());
 if(n<0||size_t(n)>=sizeof(msg))return;
 try{log(msg);previous=run;++emitted;}catch(...){}
}
#else
template<class Log> void ReportIdentity(const std::array<char,33>&,Log&&)noexcept{}
#endif
inline float half(uint16_t h)noexcept {
 const unsigned e=(h>>10)&31,m=h&1023;
 if(e==31)return m?NAN:(h&0x8000?-INFINITY:INFINITY);
 const float v=e?std::ldexp(float(1024+m),int(e)-25):std::ldexp(float(m),-24);
 return h&0x8000?-v:v;
}
struct Result {
 std::array<char,33> run{};
 uint64_t generation=0;UINT dw=0,dh=0,mw=0,mh=0,rw=0,rh=0;
 float sx=0,sy=0;
 std::array<UINT,45> counters{};
 UINT64 copiedBytes=0,readbackBytes=0;
 UINT nativeDepthFormat=0,depthRowPitch=0; // present only for planar depth
};
// Bounded scalar status, independent of successful GPU readback.
// All resource/list addresses and game content remain private.
enum class AdmissionCode : UINT {LeaseMissing=1,Header=2,Resource=3,DepthFormat=4,MotionFormat=5,ResetFrame=6,Region=7,Identity=8,
 Queue=9,HookCoverage=10,Disabled=11,SlotBusy=12,RateLimit=13,ListMissing=14,ListClosed=15,Thread=16,
 DepthState=17,MotionState=18,Device=19,PlaneLayout=20,Budget=21,Allocation=22,Recorded=23};
struct Admission {AdmissionCode code=AdmissionCode::LeaseMissing;UINT mask=0,phase=0;};
class Journal {
 static constexpr UINT Grid=16,Rows=Grid,MaxWidth=4096,MaxHeight=4096;
 static constexpr UINT64 MaxReadback=8ull*1024*1024,MaxAlloc=8ull*1024*1024;
 enum class Phase {Empty,Recorded,Closed,Executing,Submitted,ResetSeen,Quarantined};
 struct ResourceState {ComPtr<IUnknown> resource;D3D12_RESOURCE_STATES state{};bool whole=false;bool split=false;D3D12_RESOURCE_STATES before{},after{};UINT subresource=0;};
 struct Entry {ComPtr<IUnknown> id;uint64_t gen=0;DWORD thread=0;bool open=false;UINT replace=0;std::array<ResourceState,256> states{};};
 struct Slot {
  Phase phase=Phase::Empty;ComPtr<IUnknown> listId,queueId;
  ComPtr<ID3D12Device> device;ComPtr<ID3D12GraphicsCommandList> list;
  ComPtr<ID3D12Resource> depth,motion,readback;ComPtr<ID3D12Fence> fence;
  std::array<char,33> run{};
  uint64_t generation=0;UINT dw=0,dh=0,mw=0,mh=0,rw=0,rh=0,zPitch=0,mPitch=0;
  UINT64 zStride=0,mStride=0,mOffset=0,bytes=0;float sx=0,sy=0;
  bool planar=false;D3D12_RESOURCE_STATES depthState{},motionState{};D3D12_PLACED_SUBRESOURCE_FOOTPRINT zFootprint{};
 };
 std::mutex lock_;std::array<Entry,16> entries_{};Slot slot_{};
 uint64_t serial_=0,last_=0;UINT reports_=0;bool disabled_=false,hooksReady_=false,queueReady_=false;
 const void* const* listVtable_=nullptr;
#if defined(__ID3D12GraphicsCommandList4_INTERFACE_DEFINED__) && defined(__ID3D12GraphicsCommandList7_INTERFACE_DEFINED__)
 const void* const* v4_=nullptr;const void* const* v7_=nullptr;
#endif
 static const void* const* vtable(IUnknown* p)noexcept{return p?*reinterpret_cast<const void* const* const*>(p):nullptr;}
 bool covered(ID3D12GraphicsCommandList* l)const noexcept{
  if(!hooksReady_||vtable(l)!=listVtable_)return false;
#if defined(__ID3D12GraphicsCommandList4_INTERFACE_DEFINED__) && defined(__ID3D12GraphicsCommandList7_INTERFACE_DEFINED__)
  ComPtr<ID3D12GraphicsCommandList4> a;ComPtr<ID3D12GraphicsCommandList7> b;
  auto ha=l->QueryInterface(IID_PPV_ARGS(&a)),hb=l->QueryInterface(IID_PPV_ARGS(&b));
  return (v4_?SUCCEEDED(ha)&&vtable(a.Get())==v4_:ha==E_NOINTERFACE)&&
         (v7_?SUCCEEDED(hb)&&vtable(b.Get())==v7_:hb==E_NOINTERFACE);
#else
  return false;
#endif
 }
 static constexpr UINT64 Interval=5000;
 Entry* find(IUnknown* id)noexcept{for(auto& e:entries_)if(id&&e.id.Get()==id)return &e;return nullptr;}
 static UINT pitch(UINT w)noexcept{return (w*4+255u)&~255u;}
 static UINT64 stride(UINT p)noexcept{return (UINT64(p)+511u)&~511ull;}
 static bool texture(const FfxApiResource& api,ID3D12Resource* res,DXGI_FORMAT format,UINT sdk)noexcept{
  if(!res||api.resource!=res||api.description.format!=sdk||api.description.type!=FFX_API_RESOURCE_TYPE_TEXTURE2D||
     api.description.flags!=FFX_API_RESOURCE_FLAGS_NONE||api.description.depth!=1||api.description.mipCount!=1||
     api.state!=FFX_API_RESOURCE_STATE_COMPUTE_READ)return false;
  auto d=res->GetDesc();
  const bool planar=format==DXGI_FORMAT_R32G8X24_TYPELESS;
  constexpr UINT flags=UINT(D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET)|UINT(D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
  // Physical Witcher 3 receipt 2245a42: exactly RT|UAV|SIMULTANEOUS_ACCESS (37).
  // Same-list explicit shader-read state, lifecycle, queue and fence checks
  // remain mandatory. No inferred COMMON promotion or cross-queue copies.
  constexpr UINT observedMotionFlags=flags|UINT(D3D12_RESOURCE_FLAG_ALLOW_SIMULTANEOUS_ACCESS);
  const bool observedMotion=format==DXGI_FORMAT_R16G16_FLOAT&&UINT(d.Flags)==observedMotionFlags;
  const bool flagsOK=planar?d.Flags==D3D12_RESOURCE_FLAG_ALLOW_DEPTH_STENCIL:((UINT(d.Flags)&~flags)==0||observedMotion);
  return d.Dimension==D3D12_RESOURCE_DIMENSION_TEXTURE2D&&d.Format==format&&
   d.Width==api.description.width&&d.Height==api.description.height&&
   d.Width>=Grid&&d.Width<=MaxWidth&&d.Height>=Grid&&d.Height<=MaxHeight&&
   d.DepthOrArraySize==1&&d.MipLevels==1&&d.SampleDesc.Count==1&&
   d.Layout==D3D12_TEXTURE_LAYOUT_UNKNOWN&&flagsOK;
 }
 // Admit only an explicitly observed, complete shader-read state. The
 // additional pixel-read bit and, for planar depth only, depth-read bit
 // are legal in D3D12; never infer either from FFX.
 static bool known(const Entry& e,ID3D12Resource* r,D3D12_RESOURCE_STATES& observed,bool planar=false)noexcept{
  const auto id=identity(r);if(!id)return false;
  for(const auto& x:e.states)if(x.resource.Get()==id.Get()){
   constexpr UINT required=UINT(D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
   const UINT allowed=required|UINT(D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE)|
       (planar?UINT(D3D12_RESOURCE_STATE_DEPTH_READ):0u);
   const UINT bits=UINT(x.state);
   if(!x.whole||x.split||(bits&required)!=required||(bits&~allowed)!=0)return false;
   observed=x.state;return true;
  }
  return false;
 }
 static void transition(ID3D12GraphicsCommandList* l,ID3D12Resource* r,D3D12_RESOURCE_STATES a,D3D12_RESOURCE_STATES b)noexcept{
  D3D12_RESOURCE_BARRIER v{};v.Type=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;v.Transition.pResource=r;v.Transition.StateBefore=a;v.Transition.StateAfter=b;v.Transition.Subresource=D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;l->ResourceBarrier(1,&v);
 }
 static void copyDepthPlane(const Slot& s)noexcept{
  // Plane zero only. The D32S8 family is planar; a depth/stencil copy must
  // cover its entire subresource, never use a cropped D3D12_BOX.
  D3D12_RESOURCE_BARRIER v{};v.Type=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;
  v.Transition.pResource=s.depth.Get();v.Transition.Subresource=0;
  v.Transition.StateBefore=s.depthState;
  v.Transition.StateAfter=D3D12_RESOURCE_STATE_COPY_SOURCE;s.list->ResourceBarrier(1,&v);
  D3D12_TEXTURE_COPY_LOCATION a{},b{};a.pResource=s.depth.Get();a.Type=D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;a.SubresourceIndex=0;
  b.pResource=s.readback.Get();b.Type=D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;b.PlacedFootprint=s.zFootprint;
  s.list->CopyTextureRegion(&b,0,0,0,&a,nullptr);
  std::swap(v.Transition.StateBefore,v.Transition.StateAfter);s.list->ResourceBarrier(1,&v);
 }
 static void copyRows(const Slot& s,ID3D12Resource* src,DXGI_FORMAT fmt,UINT w,UINT h,UINT p,UINT64 step,UINT64 offset,D3D12_RESOURCE_STATES original)noexcept{
  transition(s.list.Get(),src,original,D3D12_RESOURCE_STATE_COPY_SOURCE);
  D3D12_TEXTURE_COPY_LOCATION a{},b{};a.pResource=src;a.Type=D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;b.pResource=s.readback.Get();b.Type=D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;
  b.PlacedFootprint.Footprint={fmt,w,1,1,p};
  for(UINT j=0;j<Grid;++j){
   const UINT y=((2*j+1)*h)/(2*Grid);D3D12_BOX box{0,y,0,w,y+1,1};
   b.PlacedFootprint.Offset=offset+step*j;s.list->CopyTextureRegion(&b,0,0,0,&a,&box);
  }
  transition(s.list.Get(),src,D3D12_RESOURCE_STATE_COPY_SOURCE,original);
 }
 static bool validFloat(float x,float limit)noexcept{return std::isfinite(x)&&std::abs(x)<=limit;}
 static void reduce(const Slot& s,const unsigned char* raw,Result& r)noexcept{
  r.run=s.run;r.generation=s.generation;r.dw=s.dw;r.dh=s.dh;r.mw=s.mw;r.mh=s.mh;r.rw=s.rw;r.rh=s.rh;r.sx=s.sx;r.sy=s.sy;
  // The recorded CopyTextureRegion boxes use the active render width, not the allocated extents.
  r.copiedBytes=s.planar?UINT64(s.dw)*s.dh*4+UINT64(Grid)*s.rw*4:UINT64(Grid)*2*s.rw*4;r.readbackBytes=s.bytes;
  if(s.planar){r.nativeDepthFormat=19;r.depthRowPitch=s.zPitch;}
  auto& c=r.counters;
  for(UINT y=0;y<Grid;++y)for(UINT x=0;x<Grid;++x){
   const UINT zx=((2*x+1)*s.rw)/(2*Grid),mx=((2*x+1)*s.rw)/(2*Grid);
   const UINT zy=s.planar?((2*y+1)*s.rh)/(2*Grid):y;
   float z=0;uint16_t mv[2]{};std::memcpy(&z,raw+UINT64(zy)*s.zStride+4*zx,4);std::memcpy(mv,raw+s.mOffset+y*s.mStride+4*mx,4);
   const float vx=half(mv[0])*s.sx,vy=half(mv[1])*s.sy,mag=std::sqrt(vx*vx+vy*vy);
   const bool dz=std::isfinite(z)&&z>=0&&z<=1,dm=validFloat(vx,16384)&&validFloat(vy,16384)&&validFloat(mag,16384);
   ++c[0];if(dz){
    UINT q=UINT(std::floor(z*65535.f+.5f));++c[1];c[4]+=q;c[6]=(std::max)(c[6],q);c[7]=(std::max)(c[7],65535-q);
    ++c[9+(std::min)(15u,UINT(std::floor(z*16.f)))];
   }
   if(dm){
    UINT q=UINT(std::floor(mag*32.f+.5f));++c[2];c[5]+=q;c[8]=(std::max)(c[8],q);
    ++c[25+(std::min)(15u,UINT(std::floor(std::log2(1.f+mag))))];
    c[vx>=0?41:42]+=UINT(std::floor(std::abs(vx)*32.f+.5f));
    c[vy>=0?43:44]+=UINT(std::floor(std::abs(vy)*32.f+.5f));
   }
   if(dz&&dm)++c[3];
  }
 }
 void quarantine()noexcept{if(slot_.phase!=Phase::Empty)slot_.phase=Phase::Quarantined;disabled_=true;}
public:
 Journal()=default;
 void HooksReady(bool ready,ID3D12GraphicsCommandList* sample=nullptr)noexcept{
  std::scoped_lock lock(lock_);hooksReady_=false;listVtable_=vtable(sample);
#if defined(__ID3D12GraphicsCommandList4_INTERFACE_DEFINED__) && defined(__ID3D12GraphicsCommandList7_INTERFACE_DEFINED__)
  ComPtr<ID3D12GraphicsCommandList4> a;ComPtr<ID3D12GraphicsCommandList7> b;
  if(ready&&sample){
   auto ha=sample->QueryInterface(IID_PPV_ARGS(&a)),hb=sample->QueryInterface(IID_PPV_ARGS(&b));
   v4_=vtable(a.Get());v7_=vtable(b.Get());
   hooksReady_=(v4_?SUCCEEDED(ha):ha==E_NOINTERFACE)&&(v7_?SUCCEEDED(hb):hb==E_NOINTERFACE);
  }
#endif
 }
 void QueueReady(bool ready)noexcept{
  std::scoped_lock lock(lock_);queueReady_=ready;
  if(!ready&&slot_.phase!=Phase::Empty)quarantine();
 }
 Journal(const Journal&)=delete;Journal& operator=(const Journal&)=delete;
 // The actual Reset hook must run on the same thread that records this generation.
 void Reset(ID3D12GraphicsCommandList* l,HRESULT hr)noexcept{
  if(internal||!l||l->GetType()!=D3D12_COMMAND_LIST_TYPE_DIRECT)return;
  auto id=identity(l);if(!id)return;std::scoped_lock lock(lock_);
  if(slot_.listId.Get()==id.Get()&&slot_.phase!=Phase::Empty){
   if(SUCCEEDED(hr)&&slot_.phase==Phase::Submitted)slot_.phase=Phase::ResetSeen;
   else if(slot_.phase!=Phase::ResetSeen)quarantine();
  }
  auto* e=find(id.Get());if(e)*e=Entry{};
  if(FAILED(hr)||disabled_||serial_==UINT64_MAX)return;
  if(!e){for(auto& x:entries_)if(!x.id){e=&x;break;}}
  // Closed/invalidated lists are reusable. Never evict another open
  // generation merely because unrelated command lists churn.
  if(!e){for(auto& x:entries_)if(!x.open){e=&x;break;}}
  if(!e)return; // all slots open: fail closed for the new list
  *e=Entry{};e->id=id;e->gen=++serial_;e->thread=GetCurrentThreadId();e->open=true;
 }
 void InvalidateList(ID3D12GraphicsCommandList* l)noexcept{
  if(internal)return;auto id=identity(l);std::scoped_lock lock(lock_);if(auto* e=find(id.Get())){e->open=false;for(auto& x:e->states)x=ResourceState{};}
 }
 void Barriers(ID3D12GraphicsCommandList* l,UINT n,const D3D12_RESOURCE_BARRIER* b)noexcept{
  if(internal)return;auto id=identity(l);std::scoped_lock lock(lock_);auto* e=find(id.Get());
  if(!e||!e->open)return;
  if(e->thread!=GetCurrentThreadId()||!b||!n||n>1024){e->open=false;for(auto& x:e->states)x=ResourceState{};return;}
  for(UINT i=0;i<n;++i){
   const auto& v=b[i];
   if(v.Type==D3D12_RESOURCE_BARRIER_TYPE_UAV&&v.Flags==D3D12_RESOURCE_BARRIER_FLAG_NONE)continue;
   if(v.Type==D3D12_RESOURCE_BARRIER_TYPE_ALIASING&&v.Flags==D3D12_RESOURCE_BARRIER_FLAG_NONE){
    // A wildcard alias can affect any resource. Forget receipts, never infer
    // a state. A later explicit transition can re-establish proof.
    const auto before=identity(v.Aliasing.pResourceBefore),after=identity(v.Aliasing.pResourceAfter);
    if(!before||!after){for(auto& x:e->states)x=ResourceState{};}
    else for(auto& x:e->states)if(x.resource.Get()==before.Get()||x.resource.Get()==after.Get())x=ResourceState{};
    continue;
   }
   if(v.Type!=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION||!v.Transition.pResource){e->open=false;for(auto& x:e->states)x=ResourceState{};return;}
   auto r=v.Transition.pResource;auto d=r->GetDesc();
   const bool planar=d.Format==DXGI_FORMAT_R32G8X24_TYPELESS;
   // Ignore unrelated resources before evaluating flags or subresources.
   if(!planar&&d.Format!=DXGI_FORMAT_R32_FLOAT&&d.Format!=DXGI_FORMAT_R16G16_FLOAT)continue;
   if(planar&&d.MipLevels==1&&d.DepthOrArraySize==1&&v.Transition.Subresource==1)continue;
   // Retain canonical COM identity for the open generation only. A recycled
   // interface address cannot inherit another resource's observed state.
   const auto resourceId=identity(r);if(!resourceId){e->open=false;for(auto& x:e->states)x=ResourceState{};return;}
   ResourceState* state=nullptr;for(auto& x:e->states)if(x.resource.Get()==resourceId.Get()){state=&x;break;}
   if(!state)for(auto& x:e->states)if(!x.resource){state=&x;break;}
   if(!state){state=&e->states[e->replace++%e->states.size()];*state=ResourceState{};}
   const bool whole=v.Transition.Subresource==D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES||
        (v.Transition.Subresource==0&&d.MipLevels==1&&d.DepthOrArraySize==1);
   const bool priorOK=!state->resource||(!state->split&&(!state->whole||state->state==v.Transition.StateBefore));
   if(v.Flags==D3D12_RESOURCE_BARRIER_FLAG_NONE&&whole&&priorOK){
    *state={resourceId,v.Transition.StateAfter,true};continue;
   }
   if(v.Flags==D3D12_RESOURCE_BARRIER_FLAG_BEGIN_ONLY&&whole&&priorOK){
    *state={resourceId,{},false,true,v.Transition.StateBefore,v.Transition.StateAfter,v.Transition.Subresource};continue;
   }
   if(v.Flags==D3D12_RESOURCE_BARRIER_FLAG_END_ONLY&&whole&&state->resource.Get()==resourceId.Get()&&state->split&&
      state->before==v.Transition.StateBefore&&state->after==v.Transition.StateAfter&&state->subresource==v.Transition.Subresource){
    *state={resourceId,v.Transition.StateAfter,true};continue;
   }
   // Unknown/split/mismatched transition invalidates only this resource.
   // Do not admit it until a new explicit whole transition establishes state.
   *state={resourceId,{},false};
  }
 }
 Admission Status()noexcept{
  std::scoped_lock lock(lock_);Admission a{};
  a.mask=unsigned(hooksReady_)|unsigned(queueReady_)*2|unsigned(disabled_)*4;
  a.phase=unsigned(slot_.phase);return a;
 }
 bool Record(const ffxDispatchDescHeader* h,UINT64 now,const std::array<char,33>& run,Admission* status=nullptr)noexcept{
  auto reject=[&](AdmissionCode c){if(status)status->code=c;return false;};
  if(run[32]!=0)return reject(AdmissionCode::Header);for(unsigned i=0;i<32;++i)if(!((run[i]>='0'&&run[i]<='9')||(run[i]>='a'&&run[i]<='f')))return reject(AdmissionCode::Header);
  if(internal||!h||h->type!=FFX_API_DISPATCH_DESC_TYPE_UPSCALE||h->pNext)return reject(AdmissionCode::Header);
  const auto& d=*reinterpret_cast<const ffxDispatchDescUpscale*>(h);
  auto l=static_cast<ID3D12GraphicsCommandList*>(d.commandList);
  auto z=static_cast<ID3D12Resource*>(d.depth.resource),m=static_cast<ID3D12Resource*>(d.motionVectors.resource);
  const bool planar=z&&z->GetDesc().Format==DXGI_FORMAT_R32G8X24_TYPELESS;
  if(!l||l->GetType()!=D3D12_COMMAND_LIST_TYPE_DIRECT||!z||!m||z==m||
     !d.color.resource||!d.output.resource||d.output.resource==z||d.output.resource==m)return reject(AdmissionCode::Resource);
  if(!texture(d.depth,z,planar?DXGI_FORMAT_R32G8X24_TYPELESS:DXGI_FORMAT_R32_FLOAT,FFX_API_SURFACE_FORMAT_R32_FLOAT))return reject(AdmissionCode::DepthFormat);
  if(!texture(d.motionVectors,m,DXGI_FORMAT_R16G16_FLOAT,FFX_API_SURFACE_FORMAT_R16G16_FLOAT))return reject(AdmissionCode::MotionFormat);
  if(d.reset)return reject(AdmissionCode::ResetFrame);
  if(!validFloat(d.motionVectorScale.x,16384)||!validFloat(d.motionVectorScale.y,16384)||
     d.motionVectorScale.x==0||d.motionVectorScale.y==0)return reject(AdmissionCode::Region);
  // The actual render region, not the possibly padded allocation, is sampled.
  if(d.renderSize.width<Grid||d.renderSize.height<Grid||
     d.renderSize.width>d.depth.description.width||d.renderSize.width>d.motionVectors.description.width||
     d.renderSize.height>d.depth.description.height||d.renderSize.height>d.motionVectors.description.height)return reject(AdmissionCode::Region);
  auto id=identity(l);if(!id)return reject(AdmissionCode::Identity);std::scoped_lock lock(lock_);
  auto* e=find(id.Get());const bool cover=covered(l),thread=e&&e->thread==GetCurrentThreadId();
  D3D12_RESOURCE_STATES depthState{},motionState{};
  const bool depth=e&&known(*e,z,depthState,planar),motion=e&&known(*e,m,motionState);
  if(status){status->mask=unsigned(hooksReady_)|unsigned(queueReady_)*2|unsigned(disabled_)*4|
    unsigned(cover)*8|unsigned(e!=nullptr)*16|unsigned(e&&e->open)*32|unsigned(thread)*64|
    unsigned(depth)*128|unsigned(motion)*256;status->phase=unsigned(slot_.phase);}
  if(!queueReady_)return reject(AdmissionCode::Queue);
  if(!cover)return reject(AdmissionCode::HookCoverage);
  if(disabled_)return reject(AdmissionCode::Disabled);
  if(slot_.phase!=Phase::Empty)return reject(AdmissionCode::SlotBusy);
  if(reports_>=32||(last_&&(now<last_||now-last_<Interval)))return reject(AdmissionCode::RateLimit);
  if(!e)return reject(AdmissionCode::ListMissing);
  if(!e->open)return reject(AdmissionCode::ListClosed);
  if(!thread)return reject(AdmissionCode::Thread);
  if(!depth)return reject(AdmissionCode::DepthState);
  if(!motion)return reject(AdmissionCode::MotionState);
  Slot s{};s.run=run;s.listId=id;s.list=l;s.depth=z;s.motion=m;s.generation=e->gen;
  if(FAILED(l->GetDevice(IID_PPV_ARGS(&s.device)))||!sameDevice(s.device.Get(),z)||!sameDevice(s.device.Get(),m)||
     FAILED(s.device->GetDeviceRemovedReason()))return reject(AdmissionCode::Device);
  s.dw=d.depth.description.width;s.dh=d.depth.description.height;s.mw=d.motionVectors.description.width;s.mh=d.motionVectors.description.height;
  s.rw=d.renderSize.width;s.rh=d.renderSize.height;s.sx=d.motionVectorScale.x;s.sy=d.motionVectorScale.y;
  s.planar=planar;s.depthState=depthState;s.motionState=motionState;s.zPitch=pitch(s.rw);s.mPitch=pitch(s.rw);s.zStride=stride(s.zPitch);s.mStride=stride(s.mPitch);
  if(planar){
   auto desc=z->GetDesc();D3D12_FEATURE_DATA_FORMAT_INFO info{desc.Format,0};
   if(FAILED(s.device->CheckFeatureSupport(D3D12_FEATURE_FORMAT_INFO,&info,sizeof(info)))||info.PlaneCount!=2)return reject(AdmissionCode::PlaneLayout);
   UINT rows=0;UINT64 rowBytes=0,total=0;
   s.device->GetCopyableFootprints(&desc,0,1,0,&s.zFootprint,&rows,&rowBytes,&total);
   const auto& f=s.zFootprint.Footprint;
   const bool fmt=f.Format==DXGI_FORMAT_R32_TYPELESS||f.Format==DXGI_FORMAT_R32_FLOAT||f.Format==DXGI_FORMAT_R32_UINT||f.Format==DXGI_FORMAT_D32_FLOAT;
   if(!fmt||s.zFootprint.Offset!=0||rows!=s.dh||rowBytes!=UINT64(s.dw)*4||
      f.Width!=s.dw||f.Height!=s.dh||f.Depth!=1||f.RowPitch<rowBytes||
      f.RowPitch%256||total<UINT64(f.RowPitch)*(s.dh-1)+rowBytes||total>UINT64(f.RowPitch)*s.dh)return reject(AdmissionCode::PlaneLayout);
   s.zPitch=f.RowPitch;s.zStride=f.RowPitch;s.mOffset=(UINT64(f.RowPitch)*s.dh+511)&~511ull;
  }else s.mOffset=s.zStride*Rows;
  s.bytes=s.mOffset+s.mStride*Rows;
  if(!s.bytes||s.bytes>MaxReadback)return reject(AdmissionCode::Budget);
  D3D12_RESOURCE_DESC rb{};rb.Dimension=D3D12_RESOURCE_DIMENSION_BUFFER;rb.Width=s.bytes;rb.Height=1;rb.DepthOrArraySize=1;rb.MipLevels=1;rb.SampleDesc.Count=1;rb.Layout=D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
  auto alloc=s.device->GetResourceAllocationInfo(0,1,&rb);
  if(!alloc.SizeInBytes||alloc.SizeInBytes>MaxAlloc)return reject(AdmissionCode::Budget);
  D3D12_HEAP_PROPERTIES heap{};heap.Type=D3D12_HEAP_TYPE_READBACK;heap.CreationNodeMask=heap.VisibleNodeMask=1;
  if(FAILED(s.device->CreateCommittedResource(&heap,D3D12_HEAP_FLAG_NONE,&rb,D3D12_RESOURCE_STATE_COPY_DEST,nullptr,IID_PPV_ARGS(&s.readback)))||
     FAILED(s.device->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&s.fence))))return reject(AdmissionCode::Allocation);
  // All fallible allocation and validation precedes recording. Keep the sources,
  // list and readback alive until exact retirement; never reuse an uncertain slot.
  s.phase=Phase::Recorded;slot_=std::move(s);last_=now;
  {Internal guard;if(slot_.planar)copyDepthPlane(slot_);else copyRows(slot_,z,DXGI_FORMAT_R32_FLOAT,slot_.rw,slot_.rh,slot_.zPitch,slot_.zStride,0,slot_.depthState);
   copyRows(slot_,m,DXGI_FORMAT_R16G16_FLOAT,slot_.rw,slot_.rh,slot_.mPitch,slot_.mStride,slot_.mOffset,slot_.motionState);}
  if(status){status->code=AdmissionCode::Recorded;status->phase=unsigned(slot_.phase);}
  return true;
 }
 void Close(ID3D12GraphicsCommandList* l,HRESULT hr)noexcept{
  if(internal)return;auto id=identity(l);std::scoped_lock lock(lock_);
  if(auto* e=find(id.Get())){e->open=false;for(auto& x:e->states)x=ResourceState{};}
  if(slot_.listId.Get()!=id.Get()||slot_.phase==Phase::Empty)return;
  if(SUCCEEDED(hr)&&slot_.phase==Phase::Recorded)slot_.phase=Phase::Closed;
  else if(slot_.phase!=Phase::Closed&&slot_.phase!=Phase::ResetSeen)quarantine();
 }
 uint64_t BeforeExecute(ID3D12CommandQueue* q,UINT n,ID3D12CommandList* const* b)noexcept{
  if(internal)return 0;std::scoped_lock lock(lock_);
  if(slot_.phase==Phase::Empty||slot_.phase==Phase::Quarantined||slot_.phase==Phase::ResetSeen)return 0;
  if(!q||!b||!n||n>256){quarantine();return 0;}
  UINT hits=0;for(UINT i=0;i<n;++i)if(identity(b[i]).Get()==slot_.listId.Get())++hits;
  if(!hits)return 0;
  if(hits!=1||slot_.phase!=Phase::Closed||q->GetDesc().Type!=D3D12_COMMAND_LIST_TYPE_DIRECT||
     !sameDevice(slot_.device.Get(),q)){quarantine();return 0;}
  slot_.queueId=identity(q);if(!slot_.queueId){quarantine();return 0;}
  slot_.phase=Phase::Executing;return slot_.generation;
 }
 void AfterExecute(ID3D12CommandQueue* q,uint64_t ticket)noexcept{
  if(!ticket||internal)return;std::scoped_lock lock(lock_);
  if(slot_.phase!=Phase::Executing||slot_.generation!=ticket||identity(q).Get()!=slot_.queueId.Get()){quarantine();return;}
  if(FAILED(q->Signal(slot_.fence.Get(),1))){quarantine();return;}
  slot_.phase=Phase::Submitted;
 }
 bool Poll(Result& r)noexcept{
  if(internal)return false;std::scoped_lock lock(lock_);
  if(slot_.phase!=Phase::ResetSeen)return false;
  auto done=slot_.fence->GetCompletedValue();if(done==UINT64_MAX){quarantine();return false;}if(done!=1)return false;
  void* p=nullptr;D3D12_RANGE read{0,SIZE_T(slot_.bytes)},empty{0,0};
  if(FAILED(slot_.readback->Map(0,&read,&p))||!p){quarantine();return false;}
  Result out{};reduce(slot_,static_cast<unsigned char*>(p),out);slot_.readback->Unmap(0,&empty);
  slot_=Slot{};++reports_;r=out;return true;
 }
 void Invalidate()noexcept{std::scoped_lock lock(lock_);queueReady_=false;for(auto& e:entries_)e=Entry{};quarantine();}
 ~Journal(){if(slot_.phase!=Phase::Empty){
  // The one bounded uncertain allocation survives until process/device teardown.
  (void)slot_.listId.Detach();(void)slot_.queueId.Detach();(void)slot_.device.Detach();(void)slot_.list.Detach();
  (void)slot_.depth.Detach();(void)slot_.motion.Detach();(void)slot_.readback.Detach();(void)slot_.fence.Detach();
 }}
};
inline Journal& state(){static auto* j=new Journal;return *j;}
template<class Log>void ReportAdmission(const Admission& a,const std::array<char,33>& run,Log log)noexcept{
 static std::mutex m;static UINT64 last=0;static unsigned seq=0;
 std::scoped_lock lock(m);auto now=GetTickCount64();
 if(seq>=64||(last&&now>=last&&now-last<5000))return;last=now;
 char line[256]{};auto n=snprintf(line,sizeof(line),"stage=live_readback_admission revision=2 sequence=%u run=%s code=%u mask=%u phase=%u",
  ++seq,run[0]?run.data():"none",unsigned(a.code),a.mask,a.phase);
 if(n>0&&n<int(sizeof(line)))try{log(line);}catch(...){}
}
template<class Log>void Report(const Result& r,Log log)noexcept{
 char line[1200]{};
 static _locale_t loc=_create_locale(LC_NUMERIC,"C");if(!loc)return;
 int n=_snprintf_l(line,sizeof(line),"stage=live_depth_motion run=%s generation=%llu render=%ux%u depth=%ux%u motion=%ux%u grid=16x16 scale=%.9g,%.9g copy_bytes=%llu readback_bytes=%llu counters=",loc,
  r.run.data(),static_cast<unsigned long long>(r.generation),r.rw,r.rh,r.dw,r.dh,r.mw,r.mh,double(r.sx),double(r.sy),
  static_cast<unsigned long long>(r.copiedBytes),static_cast<unsigned long long>(r.readbackBytes));
 if(n<=0||n>=int(sizeof(line)))return;
 for(size_t i=0;i<r.counters.size();++i){
  auto k=snprintf(line+n,sizeof(line)-n,"%s%u",i?",":"",r.counters[i]);
  if(k<=0||k>=int(sizeof(line))-n)return;n+=k;
 }
 if(r.nativeDepthFormat){
  auto k=snprintf(line+n,sizeof(line)-n," native_depth_format=%u depth_row_pitch=%u",r.nativeDepthFormat,r.depthRowPitch);
  if(k<=0||k>=int(sizeof(line))-n)return;n+=k;
 }
 auto k=snprintf(line+n,sizeof(line)-n," fence_verified=1 reset_verified=1 raw_buffer_exported=0 model_execution=0");
 if(k>0&&k<int(sizeof(line))-n)try{log(line);}catch(...){}
}
}
