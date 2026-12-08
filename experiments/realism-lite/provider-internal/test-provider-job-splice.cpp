#include "provider-job-splice.h"
#include <cstdlib>
#include <iostream>
#include <vector>
#include <algorithm>
using namespace deckbild::provider;
void req(bool ok,const char* why){if(!ok){std::cerr<<why<<"\n";std::exit(1);}}
FfxPipelineState pipe(uint32_t reads,uint32_t writes,bool color=false){
    FfxPipelineState p{};static int sentinel=0;p.pipeline=&sentinel;p.rootSignature=&sentinel;
    p.srvTextureCount=reads;p.uavTextureCount=writes;
    if(color)p.srvTextureBindings[0].resourceIdentifier=ColorRole;
    return p;
}
FfxGpuJobDescription compute(const FfxPipelineState& p,int src,int dst){
    FfxGpuJobDescription j{};j.jobType=FFX_GPU_JOB_COMPUTE;
    auto& c=j.computeJobDescriptor;
#if defined(DECKBILD_PROVIDER_SDK_314)
    c.pipeline=p;
#else
    c.pipeline=&p;
#endif
    c.dimensions[0]=8;c.dimensions[1]=8;c.dimensions[2]=1;
    c.srvTextures[0].resource={src};c.uavTextures[0].resource={dst};return j;
}
struct Fixture{
    FfxPipelineState first=pipe(1,1),second=pipe(1,1),fsr=pipe(1,1,true),other=pipe(1,1);
    std::vector<FfxGpuJobDescription> jobs=std::vector<FfxGpuJobDescription>(8),prefix=std::vector<FfxGpuJobDescription>(2);
    uint32_t count=4;Lease l{};
    Fixture(){
        l.enabled=l.providerOwned=l.serialized=l.exactStateAndViews=l.immutableUntilRetire=l.privateNoAlias=true;
        l.generation=l.resourceGeneration=7;l.effectContext=l.resourceContext=3;
        l.color={1};l.depth={2};l.motion={3};l.corrected={12};
        l.scratch[0]={11};l.scratch[1]={12};l.scratchCount=2;l.persistent[0]={13};l.persistentCount=1;
        prefix[0]=compute(first,1,11);prefix[1]=compute(second,11,12);
        jobs[0].jobType=FFX_GPU_JOB_CLEAR_FLOAT;jobs[0].clearJobDescriptor.target={21};
        jobs[1]=compute(fsr,1,22);jobs[2]=compute(other,22,23);jobs[3]=compute(fsr,1,24);
    }
    Decision run(){return Splice(jobs.data(),count,uint32_t(jobs.size()),prefix.data(),uint32_t(prefix.size()),l);}
};
// Fixture objects own their pipeline values/pointers for the entire call.
FfxPipelineState& EditPipeline(FfxGpuJobDescription& j){
#if defined(DECKBILD_PROVIDER_SDK_314)
    return j.computeJobDescriptor.pipeline;
#else
    return *const_cast<FfxPipelineState*>(j.computeJobDescriptor.pipeline);
#endif
}
template<class Fn>void denies(const char* label,Result expected,Fn mutate){
    Fixture f;mutate(f);auto before=f.jobs;const auto n=f.count;auto d=f.run();
    req(d.result==expected,label);req(f.count==n,"denied count changed");
    req(std::memcmp(before.data(),f.jobs.data(),before.size()*sizeof(before[0]))==0,"denied bytes changed");
    std::cout<<"PASS "<<label<<"\n";
}
int main(){
    {
        Fixture f;auto before=f.jobs;auto d=f.run();req(d.result==Result::Spliced&&d.inserted==2&&d.rewritten==2&&f.count==6,"commit");
        req(f.jobs[0].computeJobDescriptor.srvTextures[0].resource.internalIndex==1,"original read");
        req(f.jobs[1].computeJobDescriptor.uavTextures[0].resource.internalIndex==12,"corrected output");
        req(f.jobs[2].clearJobDescriptor.target.internalIndex==21,"clear unchanged");
        req(f.jobs[3].computeJobDescriptor.srvTextures[0].resource.internalIndex==12&&
            f.jobs[5].computeJobDescriptor.srvTextures[0].resource.internalIndex==12,"all color consumers");
        req(std::memcmp(&before[2],&f.jobs[4],sizeof(before[0]))==0,"noncolor job unchanged");
        req(f.jobs[3].computeJobDescriptor.uavTextures[0].resource.internalIndex==22,"original output unchanged");
        std::cout<<"PASS atomic prefix and all color consumers\n";
    }
    denies("disabled",Result::BypassDisabled,[](auto& f){f.l.enabled=false;});
    denies("unproven owner",Result::BypassUnproven,[](auto& f){f.l.providerOwned=false;});
    denies("stale generation",Result::BypassUnproven,[](auto& f){f.l.resourceGeneration=6;});
    denies("foreign effect context",Result::BypassUnproven,[](auto& f){f.l.resourceContext=2;});
    denies("unknown plane states",Result::BypassUnproven,[](auto& f){f.l.exactStateAndViews=false;});
    denies("mutable descriptors",Result::BypassUnproven,[](auto& f){f.l.immutableUntilRetire=false;});
    denies("capacity",Result::BypassCapacity,[](auto& f){f.jobs.resize(5);});
    denies("resource index alias",Result::BypassAlias,[](auto& f){f.l.scratch[0]=f.l.color;});
    denies("prefix source overwrite",Result::BypassAlias,[](auto& f){f.prefix[0].computeJobDescriptor.uavTextures[0].resource=f.l.color;});
    denies("prefix read before write",Result::BypassUninitialized,[](auto& f){std::swap(f.prefix[0],f.prefix[1]);});
    denies("prefix unknown read",Result::BypassUninitialized,[](auto& f){f.prefix[0].computeJobDescriptor.srvTextures[0].resource={99};});
    denies("prefix output not produced",Result::BypassUninitialized,[](auto& f){f.prefix.resize(1);});
    denies("original unrecognized color role",Result::BypassInvalidJob,[](auto& f){EditPipeline(f.jobs[1]).srvTextureBindings[0].resourceIdentifier=9;});
    denies("original role points elsewhere",Result::BypassInvalidJob,[](auto& f){f.jobs[1].computeJobDescriptor.srvTextures[0].resource={99};});
    denies("original writes color",Result::BypassAlias,[](auto& f){f.jobs[1].computeJobDescriptor.uavTextures[0].resource=f.l.color;});
    denies("original references private scratch",Result::BypassAlias,[](auto& f){f.jobs[2].computeJobDescriptor.srvTextures[0].resource={11};});
    denies("unknown original job",Result::BypassInvalidJob,[](auto& f){f.jobs[3].jobType=static_cast<FfxGpuJobType>(99);});
#if defined(DECKBILD_PROVIDER_SDK_314)
    denies("missing root signature",Result::BypassInvalidJob,[](auto& f){EditPipeline(f.prefix[0]).rootSignature=nullptr;});
#else
    denies("disabled barriers",Result::BypassInvalidJob,[](auto& f){f.prefix[0].computeJobDescriptor.flags=FFX_GPU_JOB_FLAGS_SKIP_BARRIERS;});
#endif
    denies("indirect job",Result::BypassInvalidJob,[](auto& f){auto& p=EditPipeline(f.jobs[1]);p.cmdSignature=p.pipeline;});
    denies("static descriptors",Result::BypassInvalidJob,[](auto& f){EditPipeline(f.jobs[1]).staticTextureSrvCount=1;});
    denies("no color consumers",Result::BypassMissingColor,[](auto& f){f.count=1;});
    {
        Fixture f;const auto before=f.jobs;auto d=Splice(f.jobs.data(),f.count,8,f.jobs.data()+2,2,f.l);
        req(d.result==Result::BypassAlias&&f.count==4,"overlapping job arrays");
        req(std::memcmp(before.data(),f.jobs.data(),before.size()*sizeof(before[0]))==0,"overlap mutated");
        std::cout<<"PASS overlapping arrays\n";
    }
    denies("zero dispatch dimension",Result::BypassInvalidJob,[](auto& f){f.prefix[0].computeJobDescriptor.dimensions[1]=0;});
    denies("missing constants",Result::BypassInvalidJob,[](auto& f){EditPipeline(f.prefix[0]).constCount=1;});
    denies("persistent resource overwrite",Result::BypassAlias,[](auto& f){f.prefix[0].computeJobDescriptor.uavTextures[0].resource={13};});
    denies("prefix reads and writes same scratch",Result::BypassAlias,[](auto& f){f.prefix[1].computeJobDescriptor.uavTextures[0].resource={11};});
    std::cout<<"V2_PROVIDER_JOB_SPLICE_CONTRACT_PASS 27 fixture_only=1 runtime_approved=0\n";
}
