#pragma once
// Research adapter against exact pinned SDK. No live hook or command injection.
// Owner must positively establish all evidence; declarations are not proof.
#include "runway-d3d12-identity.h"
#include "runway-render-plan.h"
#include "runway-projection.h"
#include "runway-motion.h"
#include <ffx_upscale.h>
#include <dx12/ffx_api_dx12.h>
#include <cmath>
#include <array>
namespace realism::runway {
using Microsoft::WRL::ComPtr;
struct Evidence {
 bool preUI=false,native=false,encoding=false,projection=false,motion=false,
 states=false,ownership=false,history=false,dedicatedList=false,externalFGOff=false;
};
struct Parameters {
 UINT width=0,height=0,reset=0,linear=0;
 float a=0,b=0,previousA=0,previousB=0;
 float scaleX=0,scaleY=0,jitterX=0,jitterY=0;
 float exposure=1,previousExposure=1,nearM=0,farM=0;
 float previousNearM=0,previousFarM=0,pad0=0,pad1=0;
};
static_assert(sizeof(Parameters)==80);
// Match the descriptor against the real typed resource. Extra SDK usage hints
// may be present, but required usage and physical dimensions cannot disagree.
inline bool ResourceShape(const FfxApiResource& r,const D3D12_RESOURCE_DESC& a,
 const FfxApiResourceDescription& b,UINT w,UINT h,DXGI_FORMAT f){
 return a.Dimension==D3D12_RESOURCE_DIMENSION_TEXTURE2D&&a.Width==w&&a.Height==h&&a.Format==f&&
 a.MipLevels==1&&a.DepthOrArraySize==1&&a.SampleDesc.Count==1&&a.SampleDesc.Quality==0&&
 r.description.width==b.width&&r.description.height==b.height&&r.description.depth==b.depth&&
 r.description.format==b.format&&r.description.type==b.type&&r.description.mipCount==b.mipCount&&
 r.description.flags==b.flags&&(r.description.usage&b.usage)==b.usage;
}
inline bool Texture(ID3D12Device* d,const FfxApiResource& r,UINT w,UINT h,DXGI_FORMAT f){
 auto* t=static_cast<ID3D12Resource*>(r.resource);
 if(!Device(d,t)||r.state!=FFX_API_RESOURCE_STATE_COMPUTE_READ)return false;
 auto a=t->GetDesc();auto b=ffxApiGetResourceDX12(t,FFX_API_RESOURCE_STATE_COMPUTE_READ).description;
 return !(a.Flags&D3D12_RESOURCE_FLAG_DENY_SHADER_RESOURCE)&&ResourceShape(r,a,b,w,h,f);
}
// Only the single-plane R32 typeless depth family is additionally supported.
 // A typed shader view must be independently established by the actual owner;
 // never reinterpret a generic typeless color resource as depth.
inline bool DepthTexture(ID3D12Device* d,const FfxApiResource& r,UINT w,UINT h,bool typedDepthView=false){
 if(Texture(d,r,w,h,DXGI_FORMAT_R32_FLOAT))return true;
 if(!typedDepthView||!Texture(d,r,w,h,DXGI_FORMAT_R32_TYPELESS))return false;
 auto* t=static_cast<ID3D12Resource*>(r.resource);
 if(!(t->GetDesc().Flags&D3D12_RESOURCE_FLAG_ALLOW_DEPTH_STENCIL))return false;
 D3D12_FEATURE_DATA_FORMAT_SUPPORT support{DXGI_FORMAT_R32_FLOAT};
 return SUCCEEDED(d->CheckFeatureSupport(D3D12_FEATURE_FORMAT_SUPPORT,&support,sizeof(support)))&&
 (support.Support1&D3D12_FORMAT_SUPPORT1_TEXTURE2D)&&(support.Support1&D3D12_FORMAT_SUPPORT1_SHADER_LOAD);
}
inline bool OutputTexture(ID3D12Device* d,const FfxApiResource& r,UINT w,UINT h){
 auto* t=static_cast<ID3D12Resource*>(r.resource);
 if(!Device(d,t)||r.state!=FFX_API_RESOURCE_STATE_UNORDERED_ACCESS)return false;
 auto a=t->GetDesc();auto b=ffxApiGetResourceDX12(t,FFX_API_RESOURCE_STATE_UNORDERED_ACCESS).description;
 return (a.Format==DXGI_FORMAT_R32G32B32A32_FLOAT||a.Format==DXGI_FORMAT_R16G16B16A16_FLOAT)&&
 (a.Flags&D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS)&&ResourceShape(r,a,b,w,h,a.Format);
}
// The current composer consumes verified linear scene RGB, not sRGB/PQ or
// debug visualization. Unknown/new flags are not implicitly supported.
// Motion jitter correction remains an explicitly verified owner input.
inline bool SceneSemantics(UINT contextFlags,UINT dispatchFlags) noexcept{
 constexpr UINT allowed=FFX_UPSCALE_ENABLE_HIGH_DYNAMIC_RANGE|
 FFX_UPSCALE_ENABLE_MOTION_VECTORS_JITTER_CANCELLATION|FFX_UPSCALE_ENABLE_DEPTH_INVERTED|
 FFX_UPSCALE_ENABLE_DEPTH_INFINITE|FFX_UPSCALE_ENABLE_AUTO_EXPOSURE|
 FFX_UPSCALE_ENABLE_DYNAMIC_RESOLUTION|FFX_UPSCALE_ENABLE_DEBUG_CHECKING;
 return (contextFlags&~allowed)==0&&dispatchFlags==0;
}
inline bool HistorySemantics(UINT prior,UINT current) noexcept{
 constexpr UINT mask=FFX_UPSCALE_ENABLE_HIGH_DYNAMIC_RANGE|
 FFX_UPSCALE_ENABLE_MOTION_VECTORS_JITTER_CANCELLATION|FFX_UPSCALE_ENABLE_DEPTH_INVERTED|
 FFX_UPSCALE_ENABLE_DEPTH_INFINITE|FFX_UPSCALE_ENABLE_AUTO_EXPOSURE;
 return (prior&mask)==(current&mask);
}
inline bool ColorTexture(ID3D12Device* d,const FfxApiResource& r,UINT w,UINT h,bool typedHalf){
 return Texture(d,r,w,h,typedHalf?DXGI_FORMAT_R16G16B16A16_FLOAT:DXGI_FORMAT_R32G32B32A32_FLOAT);
}
inline bool Frustum(float n,float f,bool reverse,bool infinite,float& a,float& b){
 if(!std::isfinite(n)||n<=0||(!infinite&&(!std::isfinite(f)||f<=n)))return false;
 a=infinite?1.f:f/(f-n);b=infinite?-n:-f*n/(f-n);
 if(reverse){a=1-a;b=-b;}return std::isfinite(a)&&std::isfinite(b)&&b!=0;
}
// Cheap scalar validation before allocating any private history or scratch.
inline bool SceneScalars(const ffxDispatchDescUpscale& current,UINT flags,
 float signedX,float signedY,float jitterX,float jitterY) noexcept{
 if(!SceneSemantics(flags,current.flags)||!std::isfinite(current.preExposure)||
 current.preExposure<1.f/1024||current.preExposure>1024||
 !std::isfinite(signedX)||!std::isfinite(signedY)||!std::isfinite(jitterX)||!std::isfinite(jitterY)||
 std::abs(signedX)!=std::abs(current.motionVectorScale.x)||std::abs(signedY)!=std::abs(current.motionVectorScale.y)||
 signedX==0||signedY==0)return false;
 float n=0,f=0,a=0,b=0;const bool infinite=(flags&FFX_UPSCALE_ENABLE_DEPTH_INFINITE)!=0;
 return NormalizePlanes(current.cameraNear,current.cameraFar,current.viewSpaceToMetersFactor,infinite,n,f)&&
 Frustum(n,f,(flags&FFX_UPSCALE_ENABLE_DEPTH_INVERTED)!=0,infinite,a,b);
}
inline bool Prepare(ID3D12Device* device,const ffxDispatchDescUpscale& current,const ffxDispatchDescUpscale& previous,
 ID3D12GraphicsCommandList* owned,const Evidence& e,UINT flags,UINT previousFlags,bool linear,
 float signedX,float signedY,float jitterX,float jitterY,Parameters& out,bool typedHalfColor=false,bool sameHostList=false,bool extendedRender=false,bool typedHalfMotion=false,bool typedDepthView=false,bool sdkRawMotion=false){
 if(!device||!owned||!Device(device,owned)||owned->GetType()!=D3D12_COMMAND_LIST_TYPE_DIRECT||
 !e.preUI||!e.native||!e.encoding||!e.projection||!e.motion||!e.states||!e.ownership||(!sameHostList&&!e.dedicatedList)||!e.externalFGOff||
 (!current.reset&&!e.history)||current.header.type!=FFX_API_DISPATCH_DESC_TYPE_UPSCALE||previous.header.type!=FFX_API_DISPATCH_DESC_TYPE_UPSCALE||
 current.header.pNext||previous.header.pNext||!current.commandList||(sameHostList?current.commandList!=owned:current.commandList==owned))return false;
 // Never process unsupported perceptual colors or debug output. Declarations
 // still do not prove actual encoding, states, owner or native frame identity.
 if(!linear||!SceneScalars(current,flags,signedX,signedY,jitterX,jitterY)||
    !SceneSemantics(previousFlags,previous.flags))return false;
 const UINT w=current.renderSize.width,h=current.renderSize.height;
 RenderPlan plan{};
 if((extendedRender?!PlanRender(w,h,plan):(w<4||h<4||w>1280||h>800))||previous.renderSize.width!=w||previous.renderSize.height!=h)return false;
 if(!ColorTexture(device,current.color,w,h,typedHalfColor)||
 !DepthTexture(device,current.depth,w,h,typedDepthView)||
 !Texture(device,current.motionVectors,w,h,typedHalfMotion?DXGI_FORMAT_R16G16_FLOAT:DXGI_FORMAT_R32G32_FLOAT)||
 !ColorTexture(device,previous.color,w,h,typedHalfColor)||
 !DepthTexture(device,previous.depth,w,h,typedDepthView))return false;
 std::array<void*,5> resources={current.color.resource,current.depth.resource,current.motionVectors.resource,previous.color.resource,previous.depth.resource};
 for(size_t i=0;i<resources.size();i++){if(resources[i]==current.output.resource||resources[i]==previous.output.resource)return false;
 for(size_t j=0;j<i;j++)if(Same(static_cast<ID3D12Resource*>(resources[i]),static_cast<ID3D12Resource*>(resources[j])))return false;}
 if(!std::isfinite(previous.preExposure)||previous.preExposure<1.f/1024||previous.preExposure>1024)return false;
 Parameters q{};q.width=w;q.height=h;q.reset=current.reset?1:0;q.linear=linear?1:0;
 bool inf=(flags&FFX_UPSCALE_ENABLE_DEPTH_INFINITE)!=0,pinf=(previousFlags&FFX_UPSCALE_ENABLE_DEPTH_INFINITE)!=0;
 if(!NormalizePlanes(current.cameraNear,current.cameraFar,current.viewSpaceToMetersFactor,inf,q.nearM,q.farM)||
 !NormalizePlanes(previous.cameraNear,previous.cameraFar,previous.viewSpaceToMetersFactor,pinf,q.previousNearM,q.previousFarM))return false;
 if(!Frustum(q.nearM,q.farM,(flags&FFX_UPSCALE_ENABLE_DEPTH_INVERTED)!=0,inf,q.a,q.b)||
 !Frustum(q.previousNearM,q.previousFarM,(previousFlags&FFX_UPSCALE_ENABLE_DEPTH_INVERTED)!=0,pinf,q.previousA,q.previousB))return false;
 if(sdkRawMotion){
    // No ambiguous mixing of the explicit owner transform and SDK route.
    if(signedX!=current.motionVectorScale.x||signedY!=current.motionVectorScale.y||
       jitterX!=0||jitterY!=0||!HistorySemantics(previousFlags,flags))return false;
    MotionTransform m{};
    if(!RawHistoryMotion(signedX,signedY,current.jitterOffset.x,current.jitterOffset.y,
       previous.jitterOffset.x,previous.jitterOffset.y,
       (flags&FFX_UPSCALE_ENABLE_MOTION_VECTORS_JITTER_CANCELLATION)!=0,current.reset!=0,m))return false;
    q.scaleX=m.scaleX;q.scaleY=m.scaleY;q.jitterX=m.jitterX;q.jitterY=m.jitterY;
 }else{q.scaleX=signedX;q.scaleY=signedY;q.jitterX=jitterX;q.jitterY=jitterY;}q.exposure=current.preExposure;q.previousExposure=previous.preExposure;
 out=q;return true;
}
}
