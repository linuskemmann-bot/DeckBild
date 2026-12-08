#pragma once
// Source-buildable SDK 1.1.4 / FSR 3.1.4 ABI only. Assembles the existing
// reference V11 Pack/CNN/Compose shaders into actual FfxComputeJobDescription
// values, without executing or claiming ownership of any physical resource.
#include <FidelityFX/host/ffx_types.h>
#include <array>
#include <cstdint>
#include <cstring>
#include <cmath>

namespace deckbild::provider314 {
constexpr uint32_t Channel=11,Width=16,Weights=1107,JobCount=9;
struct PackConstants {
 uint32_t width=0,height=0,reset=0,linear=1;
 float a=0,b=0,previousA=0,previousB=0;
 float scaleX=0,scaleY=0,jitterX=0,jitterY=0;
 float exposure=1,previousExposure=1,nearM=0,farM=0;
 float previousNearM=0,previousFarM=0,guard=1,pad=0;
};
static_assert(sizeof(PackConstants)==80);
struct Sizes {uint32_t packed=0,work=0,result=0,weights=Weights*4;};
inline bool ComputeSizes(uint32_t w,uint32_t h,Sizes& out) noexcept {
 if(w<2||h<2||w>2048||h>2048)return false;
 const uint64_t full=uint64_t(w)*h,low=uint64_t(w/2)*(h/2);
 if((low*Width+127)/128>65535||(full*3+127)/128>65535)return false;
 out={uint32_t((low*Channel+full*4)*4),uint32_t(low*Width*2*4),
      uint32_t(full*3*4),Weights*4};return true;
}
struct Resources {
 // All refer to distinct backend-registered resources of the same effect.
 // Caller must validate actual object identities, views, shapes and retirement.
 FfxResourceInternal color{},depth{},motion{},oldColor{},oldDepth{},
   packed{},work{},result{},weights{},corrected{};
 Sizes bytes{};
};
struct Pipelines {FfxPipelineState pack{},cnn{},compose{};};
inline bool Distinct(const Resources& r) noexcept {
 const FfxResourceInternal ids[]={r.color,r.depth,r.motion,r.oldColor,r.oldDepth,
      r.packed,r.work,r.result,r.weights,r.corrected};
 for(unsigned i=0;i<10;++i){
   if(ids[i].internalIndex<=0)return false;
   for(unsigned j=0;j<i;++j)if(ids[i].internalIndex==ids[j].internalIndex)return false;
 }
 return true;
}
inline bool Binding(const FfxResourceBinding& b,uint32_t slot) noexcept {
 return b.slotIndex==slot&&b.arrayIndex==0;
}
inline bool Layout(const FfxPipelineState& p,uint32_t st,uint32_t sb,uint32_t ut,uint32_t ub) noexcept {
 if(!p.pipeline||!p.rootSignature||p.cmdSignature||
    p.srvTextureCount!=st||p.srvBufferCount!=sb||p.uavTextureCount!=ut||
    p.uavBufferCount!=ub||p.constCount!=1||p.staticTextureSrvCount||
    p.staticBufferSrvCount||p.staticTextureUavCount||p.staticBufferUavCount||
    !Binding(p.constantBufferBindings[0],0))return false;
 for(uint32_t i=0;i<st;++i)if(!Binding(p.srvTextureBindings[i],i))return false;
 for(uint32_t i=0;i<sb;++i)if(!Binding(p.srvBufferBindings[i],st+i))return false;
 for(uint32_t i=0;i<ut;++i)if(!Binding(p.uavTextureBindings[i],i))return false;
 for(uint32_t i=0;i<ub;++i)if(!Binding(p.uavBufferBindings[i],ut+i))return false;
 return true;
}
inline bool Valid(const PackConstants& p) noexcept {
 const float f[]={p.a,p.b,p.previousA,p.previousB,p.scaleX,p.scaleY,p.jitterX,p.jitterY,
                  p.exposure,p.previousExposure,p.nearM,p.farM,p.previousNearM,p.previousFarM};
 for(float x:f)if(!std::isfinite(x))return false;
 return p.reset<=1&&p.linear==1&&p.b!=0&&p.previousB!=0&&p.scaleX!=0&&p.scaleY!=0&&
   p.exposure>=1.f/1024&&p.exposure<=1024&&p.previousExposure>=1.f/1024&&p.previousExposure<=1024&&
   p.nearM>0&&p.previousNearM>0&&(p.farM==0||p.farM>p.nearM)&&
   (p.previousFarM==0||p.previousFarM>p.previousNearM)&&p.guard==1.f&&p.pad==0.f;
}
class Batch {
 std::array<FfxGpuJobDescription,JobCount> jobs_{};
 std::array<std::array<uint32_t,20>,JobCount> constants_{};
 uint32_t count_=0;
 static void Buffer(FfxBufferSRV& b,FfxResourceInternal id,uint32_t bytes) noexcept {
   b.resource=id;b.offset=0;b.size=bytes;b.stride=4;
 }
 static void Buffer(FfxBufferUAV& b,FfxResourceInternal id,uint32_t bytes) noexcept {
   b.resource=id;b.offset=0;b.size=bytes;b.stride=4;
 }
 FfxComputeJobDescription& Add(const FfxPipelineState& pipe,const wchar_t* name,
   uint32_t gx,uint32_t gy,const void* c,uint32_t words) noexcept {
   auto& j=jobs_[count_];j={};j.jobType=FFX_GPU_JOB_COMPUTE;
   wcscpy_s(j.jobLabel,FFX_RESOURCE_NAME_SIZE,name);
   auto& v=j.computeJobDescriptor;v.pipeline=pipe;
   v.dimensions[0]=gx;v.dimensions[1]=gy;v.dimensions[2]=1;
   std::memcpy(constants_[count_].data(),c,words*4);
   v.cbs[0].num32BitEntries=words;v.cbs[0].data=constants_[count_].data();
   ++count_;return v;
 }
public:
 Batch()=default;
 Batch(const Batch&)=delete;Batch& operator=(const Batch&)=delete;
 Batch(Batch&&)=delete;Batch& operator=(Batch&&)=delete;
 uint32_t Count()const noexcept{return count_;}
 const FfxGpuJobDescription* Jobs()const noexcept{return jobs_.data();}
 // A fresh batch must live through fpExecuteGpuJobs, when the backend
 // copies the constants. The GPU resources/PSOs must live through real
 // GPU retirement independently. A true caller-owned fence is not inferred.
 bool Assemble(const PackConstants& p,const Resources& r,const Pipelines& pipes) noexcept {
   Sizes s{};
   if(count_||!Valid(p)||!ComputeSizes(p.width,p.height,s)||!Distinct(r)||
      r.bytes.packed!=s.packed||r.bytes.work!=s.work||r.bytes.result!=s.result||r.bytes.weights!=s.weights||
      !Layout(pipes.pack,5,0,0,1)||!Layout(pipes.cnn,0,2,0,2)||!Layout(pipes.compose,1,2,1,0))return false;
   const uint32_t w=p.width,h=p.height,lp=(w/2)*(h/2),n=lp*Width;
   auto& a=Add(pipes.pack,L"DB_V11_pack",(w+15)/16,(h+15)/16,&p,20);
   const FfxResourceInternal tex[]={r.color,r.depth,r.motion,r.oldColor,r.oldDepth};
   for(unsigned i=0;i<5;++i)a.srvTextures[i].resource=tex[i];
   Buffer(a.uavBuffers[0],r.packed,s.packed);
   auto cnn=[&](uint32_t mode,uint32_t src,uint32_t aux,uint32_t dst,uint32_t off,uint32_t items,const wchar_t* label){
      const uint32_t c[]={mode,w,h,Channel,Width,2,src,aux,dst,off,1,2};
      auto& j=Add(pipes.cnn,label,(items+127)/128,1,c,12);
      Buffer(j.srvBuffers[0],r.packed,s.packed);Buffer(j.srvBuffers[1],r.weights,s.weights);
      // The reference shader declares a single RW work buffer. Each fixed
      // stage uses the validated compact offsets; old backend addBarrier
      // orders consecutive UAV accesses before each actual compute dispatch.
      Buffer(j.uavBuffers[0],r.work,s.work);Buffer(j.uavBuffers[1],r.result,s.result);
   };
   uint32_t off=0;
   cnn(0,0,0,0,off,n,L"DB_V11_stem");off+=Width*Channel+Width;
   cnn(1,0,1,n,off,n,L"DB_V11_depth1");off+=Width*9+Width;
   cnn(2,0,n,0,off,n,L"DB_V11_mix1");off+=Width*Width+Width;
   cnn(1,0,4,n,off,n,L"DB_V11_depth4");off+=Width*9+Width;
   cnn(2,0,n,0,off,n,L"DB_V11_mix4");off+=Width*Width+Width;
   cnn(3,0,0,n,off,lp*3,L"DB_V11_residual");off+=3*Width+3;
   cnn(4,n,1,0,0,w*h*3,L"DB_V11_guard");
   struct Compose {uint32_t width,height,sourceOffset,enabled;float exposure;};
   static_assert(sizeof(Compose)==20);
   Compose c{w,h,lp*Channel,1,p.exposure};
   auto& j=Add(pipes.compose,L"DB_V11_compose",(w+7)/8,(h+7)/8,&c,5);
   j.srvTextures[0].resource=r.color;
   Buffer(j.srvBuffers[0],r.packed,s.packed);Buffer(j.srvBuffers[1],r.result,s.result);
   j.uavTextures[0].resource=r.corrected;j.uavTextures[0].mip=0;
   return off==Weights&&count_==JobCount;
 }
};
}
