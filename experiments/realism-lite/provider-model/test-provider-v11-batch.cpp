#include "provider-v11-batch.h"
#include <cstdlib>
#include <iostream>
#include <memory>
#include <limits>
using namespace deckbild::provider314;
void req(bool b,const char* why){if(!b){std::cerr<<why<<"\n";std::exit(1);}}
FfxPipelineState pipe(uint32_t st,uint32_t sb,uint32_t ut,uint32_t ub){
 FfxPipelineState p{};static int sentinel=0;p.rootSignature=&sentinel;p.pipeline=&sentinel;
 p.srvTextureCount=st;p.srvBufferCount=sb;p.uavTextureCount=ut;p.uavBufferCount=ub;p.constCount=1;
 for(uint32_t i=0;i<st;++i)p.srvTextureBindings[i].slotIndex=i;
 for(uint32_t i=0;i<sb;++i)p.srvBufferBindings[i].slotIndex=st+i;
 for(uint32_t i=0;i<ut;++i)p.uavTextureBindings[i].slotIndex=i;
 for(uint32_t i=0;i<ub;++i)p.uavBufferBindings[i].slotIndex=ut+i;
 return p;
}
struct Fixture {
 PackConstants p{};Resources r{};Pipelines ps{};
 Fixture(uint32_t w=64,uint32_t h=64){
  p.width=w;p.height=h;p.a=1.001f;p.b=-.1001f;p.previousA=p.a;p.previousB=p.b;
  p.nearM=p.previousNearM=.1f;p.farM=p.previousFarM=100.f;p.scaleX=-2;p.scaleY=2;
  r.color={1};r.depth={2};r.motion={3};r.oldColor={4};r.oldDepth={5};
  r.packed={6};r.work={7};r.result={8};r.weights={9};r.corrected={10};
  req(ComputeSizes(w,h,r.bytes),"size");ps={pipe(5,0,0,1),pipe(0,2,0,2),pipe(1,2,1,0)};
 }
};
void profile(uint32_t w,uint32_t h){
 Fixture f(w,h);auto b=std::make_unique<Batch>();req(b->Assemble(f.p,f.r,f.ps)&&b->Count()==9,"assemble");
 const auto* j=b->Jobs();uint32_t lp=(w/2)*(h/2),n=lp*16;
 const uint32_t modes[]={0,1,2,1,2,3,4};
 const uint32_t offsets[]={0,192,352,624,784,1056,0};
 for(unsigned i=0;i<7;++i){
  auto& v=j[i+1].computeJobDescriptor;auto* c=v.cbs[0].data;
  req(v.cbs[0].num32BitEntries==12&&c[0]==modes[i]&&c[1]==w&&c[2]==h&&c[9]==offsets[i]&&c[10]==1&&c[11]==2,"CNN constants");
  req(v.srvBuffers[0].resource.internalIndex==6&&v.srvBuffers[1].size==4428&&v.srvBuffers[1].stride==4&&v.uavBuffers[0].size==f.r.bytes.work&&v.uavBuffers[1].size==f.r.bytes.result,"CNN bindings");
  req(v.dimensions[0]==((i==5?lp*3:i==6?w*h*3:n)+127)/128,"CNN dimensions");
 }
 req(j[2].computeJobDescriptor.cbs[0].data[7]==1&&j[4].computeJobDescriptor.cbs[0].data[7]==4,"dilation");
 auto& pack=j[0].computeJobDescriptor;auto& end=j[8].computeJobDescriptor;
 req(pack.dimensions[0]==(w+15)/16&&pack.dimensions[1]==(h+15)/16&&pack.uavBuffers[0].size==f.r.bytes.packed,"pack");
 req(end.cbs[0].data[2]==lp*11&&end.srvBuffers[0].resource.internalIndex==6&&end.srvBuffers[1].resource.internalIndex==8&&end.uavTextures[0].resource.internalIndex==10,"compose");
 for(unsigned a=0;a<9;++a)for(unsigned b2=0;b2<a;++b2)req(j[a].computeJobDescriptor.cbs[0].data!=j[b2].computeJobDescriptor.cbs[0].data,"constants alias");
 req(!b->Assemble(f.p,f.r,f.ps),"batch reuse");
 std::cout<<"PASS profile "<<w<<"x"<<h<<"\n";
}
template<class F>void deny(const char* label,F edit){
 Fixture f;auto b=std::make_unique<Batch>();edit(f);req(!b->Assemble(f.p,f.r,f.ps)&&b->Count()==0,label);std::cout<<"PASS "<<label<<"\n";
}
int main(){
 profile(64,64);profile(853,533);profile(747,720);profile(1067,600);
 deny("alias",[](auto& f){f.r.corrected=f.r.color;});
 deny("invalid history index",[](auto& f){f.r.oldDepth={0};});
 deny("wrong weight bytes",[](auto& f){f.r.bytes.weights=4424;});
 deny("wrong work bytes",[](auto& f){f.r.bytes.work-=4;});
 deny("wrong descriptor slot",[](auto& f){f.ps.compose.srvBufferBindings[1].slotIndex=1;});
 deny("incorrect CBV register",[](auto& f){f.ps.cnn.constantBufferBindings[0].slotIndex=1;});
 deny("missing pipeline",[](auto& f){f.ps.pack.pipeline=nullptr;});
 deny("nonfinite exposure",[](auto& f){f.p.exposure=std::numeric_limits<float>::quiet_NaN();});
 deny("nonlinear input",[](auto& f){f.p.linear=0;});
 deny("disabled geometry guard",[](auto& f){f.p.guard=0;});
 deny("too many threadgroups",[](auto& f){f.p.width=f.p.height=2048;});
 std::cout<<"V2_PROVIDER_V11_BATCH_PASS 15 cases 9 jobs fixture_only=1 runtime_approved=0\n";
}
