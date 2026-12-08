#pragma once
// Research adapter against exact pinned SDK. No live hook or command injection.
// Owner must positively establish all evidence; declarations are not proof.
#include "runway-d3d12-identity.h"
#include "runway-render-plan.h"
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
// Only an explicit renderer owner may opt into the additional read-state contract.
inline bool ModelReadState(uint32_t state,bool combined) noexcept{
 return state==FFX_API_RESOURCE_STATE_COMPUTE_READ||
        (combined&&state==FFX_API_RESOURCE_STATE_PIXEL_COMPUTE_READ);
}
inline D3D12_RESOURCE_STATES NativeModelReadState(uint32_t state) noexcept{
 return state==FFX_API_RESOURCE_STATE_PIXEL_COMPUTE_READ?
   D3D12_RESOURCE_STATES(D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE|D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE):
   D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE;
}
inline bool Texture(ID3D12Device* d,const FfxApiResource& r,UINT w,UINT h,DXGI_FORMAT f,bool combined=false){
 auto* t=static_cast<ID3D12Resource*>(r.resource);
 if(!Device(d,t)||!ModelReadState(r.state,combined))return false;
 auto a=t->GetDesc();auto b=ffxApiGetResourceDX12(t,FFX_API_RESOURCE_STATE_COMPUTE_READ).description;
 return a.Dimension==D3D12_RESOURCE_DIMENSION_TEXTURE2D&&a.Width==w&&a.Height==h&&a.Format==f&&
 a.MipLevels==1&&a.DepthOrArraySize==1&&a.SampleDesc.Count==1&&!(a.Flags&D3D12_RESOURCE_FLAG_DENY_SHADER_RESOURCE)&&
 r.description.width==b.width&&r.description.height==b.height&&r.description.depth==b.depth&&
 r.description.format==b.format&&r.description.type==b.type;
}
// Opt-in planar depth path for the exact observed D32S8 resource family.
// Only plane zero is sampled. Resource/state/owner evidence is still mandatory.
inline bool DepthTexture(ID3D12Device* d,const FfxApiResource& r,UINT w,UINT h,bool planar,bool combined=false){
 if(!planar)return Texture(d,r,w,h,DXGI_FORMAT_R32_FLOAT,combined);
 auto* t=static_cast<ID3D12Resource*>(r.resource);
 if(!Device(d,t)||!ModelReadState(r.state,combined))return false;
 const auto a=t->GetDesc();
 D3D12_FEATURE_DATA_FORMAT_INFO info{a.Format,0};
 if(a.Flags!=D3D12_RESOURCE_FLAG_ALLOW_DEPTH_STENCIL||a.Layout!=D3D12_TEXTURE_LAYOUT_UNKNOWN||
    FAILED(d->CheckFeatureSupport(D3D12_FEATURE_FORMAT_INFO,&info,sizeof(info)))||info.PlaneCount!=2)return false;
 return Texture(d,r,w,h,DXGI_FORMAT_R32G8X24_TYPELESS,combined)&&
   r.description.format==FFX_API_SURFACE_FORMAT_R32_FLOAT&&r.description.flags==FFX_API_RESOURCE_FLAGS_NONE&&r.description.mipCount==1;
}
inline bool ColorTexture(ID3D12Device* d,const FfxApiResource& r,UINT w,UINT h,bool typedHalf,bool combined=false){
 return Texture(d,r,w,h,typedHalf?DXGI_FORMAT_R16G16B16A16_FLOAT:DXGI_FORMAT_R32G32B32A32_FLOAT,combined);
}
inline bool Frustum(float n,float f,bool reverse,bool infinite,float& a,float& b){
 if(!std::isfinite(n)||n<=0||(!infinite&&(!std::isfinite(f)||f<=n)))return false;
 a=infinite?1.f:f/(f-n);b=infinite?-n:-f*n/(f-n);
 if(reverse){a=1-a;b=-b;}return std::isfinite(a)&&std::isfinite(b)&&b!=0;
}
// Exact FSR 3.1.6 low-resolution, unjittered motion convention (flags 41).
// SDK docs: raw motion * signed scale gives current-to-previous pixel
// displacement. The camera projection shifts raster positions by +jitter
// in pixel coordinates; raw *jittered* history therefore uses
// previousJitter-currentJitter. This is not the SDK's unjittered upscale
// history. Owner must prove the renderer follows the SDK convention.
inline bool Fsr316RawHistoryMotion(const ffxDispatchDescUpscale& current,
 const ffxDispatchDescUpscale& previous,UINT flags,UINT previousFlags,
 float& sx,float& sy,float& jx,float& jy) noexcept{
 if(flags!=41||previousFlags!=41||current.renderSize.width!=previous.renderSize.width||
    current.renderSize.height!=previous.renderSize.height||
    !current.renderSize.width||!current.renderSize.height)return false;
 auto jitter=[](const FfxApiFloatCoords2D& x){
    return std::isfinite(x.x)&&std::isfinite(x.y)&&std::abs(x.x)<=0.5f&&std::abs(x.y)<=0.5f;
 };
 if(!jitter(current.jitterOffset)||!jitter(previous.jitterOffset)||
    !std::isfinite(current.motionVectorScale.x)||!std::isfinite(current.motionVectorScale.y)||
    current.motionVectorScale.x==0||current.motionVectorScale.y==0)return false;
 sx=current.motionVectorScale.x;sy=current.motionVectorScale.y;
 jx=current.reset?0.f:previous.jitterOffset.x-current.jitterOffset.x;
 jy=current.reset?0.f:previous.jitterOffset.y-current.jitterOffset.y;
 return true;
}
inline bool Prepare(ID3D12Device* device,const ffxDispatchDescUpscale& current,const ffxDispatchDescUpscale& previous,
 ID3D12GraphicsCommandList* owned,const Evidence& e,UINT flags,UINT previousFlags,bool linear,
 float signedX,float signedY,float jitterX,float jitterY,Parameters& out,bool typedHalfColor=false,bool sameHostList=false,bool extendedRender=false,bool typedHalfMotion=false,bool planarDepth=false,bool combined=false){
 if(!device||!owned||!Device(device,owned)||owned->GetType()!=D3D12_COMMAND_LIST_TYPE_DIRECT||
 !e.preUI||!e.native||!e.encoding||!e.projection||!e.motion||!e.states||!e.ownership||(!sameHostList&&!e.dedicatedList)||!e.externalFGOff||
 (!current.reset&&!e.history)||current.header.type!=FFX_API_DISPATCH_DESC_TYPE_UPSCALE||previous.header.type!=FFX_API_DISPATCH_DESC_TYPE_UPSCALE||
 current.header.pNext||previous.header.pNext||!current.commandList||(sameHostList?current.commandList!=owned:current.commandList==owned))return false;
 // Render-resolution motion only. Reject display-size and unresolved jitter conventions.
 if((flags|previousFlags)&FFX_UPSCALE_ENABLE_DISPLAY_RESOLUTION_MOTION_VECTORS)return false;
 const UINT w=current.renderSize.width,h=current.renderSize.height;
 RenderPlan plan{};
 if((extendedRender?!PlanRender(w,h,plan):(w<4||h<4||w>1280||h>800))||previous.renderSize.width!=w||previous.renderSize.height!=h)return false;
 if(!ColorTexture(device,current.color,w,h,typedHalfColor,combined)||
 !DepthTexture(device,current.depth,w,h,planarDepth,combined)||
 !Texture(device,current.motionVectors,w,h,typedHalfMotion?DXGI_FORMAT_R16G16_FLOAT:DXGI_FORMAT_R32G32_FLOAT,combined)||
 !ColorTexture(device,previous.color,w,h,typedHalfColor)||
 !DepthTexture(device,previous.depth,w,h,planarDepth))return false;
 std::array<void*,5> resources={current.color.resource,current.depth.resource,current.motionVectors.resource,previous.color.resource,previous.depth.resource};
 for(size_t i=0;i<resources.size();i++){if(resources[i]==current.output.resource||resources[i]==previous.output.resource)return false;
 for(size_t j=0;j<i;j++)if(Same(static_cast<ID3D12Resource*>(resources[i]),static_cast<ID3D12Resource*>(resources[j])))return false;}
 if(!std::isfinite(current.preExposure)||!std::isfinite(previous.preExposure)||current.preExposure<1.f/1024||current.preExposure>1024||
 previous.preExposure<1.f/1024||previous.preExposure>1024||
 !std::isfinite(current.viewSpaceToMetersFactor)||!std::isfinite(previous.viewSpaceToMetersFactor)||current.viewSpaceToMetersFactor<=0||previous.viewSpaceToMetersFactor<=0||
 !std::isfinite(signedX)||!std::isfinite(signedY)||!std::isfinite(jitterX)||!std::isfinite(jitterY)||
 std::abs(signedX)!=std::abs(current.motionVectorScale.x)||std::abs(signedY)!=std::abs(current.motionVectorScale.y)||signedX==0||signedY==0)return false;
 Parameters q{};q.width=w;q.height=h;q.reset=current.reset?1:0;q.linear=linear?1:0;
 bool inf=(flags&FFX_UPSCALE_ENABLE_DEPTH_INFINITE)!=0,pinf=(previousFlags&FFX_UPSCALE_ENABLE_DEPTH_INFINITE)!=0;
 q.nearM=current.cameraNear*current.viewSpaceToMetersFactor;q.farM=inf?0:current.cameraFar*current.viewSpaceToMetersFactor;
 q.previousNearM=previous.cameraNear*previous.viewSpaceToMetersFactor;q.previousFarM=pinf?0:previous.cameraFar*previous.viewSpaceToMetersFactor;
 if(!Frustum(q.nearM,q.farM,(flags&FFX_UPSCALE_ENABLE_DEPTH_INVERTED)!=0,inf,q.a,q.b)||
 !Frustum(q.previousNearM,q.previousFarM,(previousFlags&FFX_UPSCALE_ENABLE_DEPTH_INVERTED)!=0,pinf,q.previousA,q.previousB))return false;
 q.scaleX=signedX;q.scaleY=signedY;q.jitterX=jitterX;q.jitterY=jitterY;q.exposure=current.preExposure;q.previousExposure=previous.preExposure;
 out=q;return true;
}
}
