#pragma once
// Experimental SDK-internal queue transaction, not a game hook or an activation API.
// The backend owner must serialize access and supply real registered resources,
// pipeline objects, immutable constants, and retirement evidence. This helper
// never records GPU commands, submits a list, or changes the signed FSR DLL.
#if defined(DECKBILD_PROVIDER_SDK_314)
#include <FidelityFX/host/ffx_types.h>
#include <FidelityFX/gpu/fsr3upscaler/ffx_fsr3upscaler_resources.h>
#else
#include "ffx_internal_types.h"
#include "ffx_fsr3upscaler_resources.h"
#endif
#include <cstdint>
#include <array>
#include <cstring>
#include <type_traits>
#include <cstddef>

namespace deckbild::provider {
constexpr uint32_t MaxPrefix=16, MaxPrivate=32, MaxOriginal=FFX_MAX_GPU_JOBS;
constexpr uint32_t ColorRole=FFX_FSR3UPSCALER_RESOURCE_IDENTIFIER_INPUT_COLOR;
enum class Result {BypassDisabled,BypassUnproven,BypassCapacity,BypassInvalidJob,
                   BypassAlias,BypassMissingColor,BypassUninitialized,Spliced};
struct Lease {
    bool enabled=false,providerOwned=false,serialized=false,exactStateAndViews=false,
         immutableUntilRetire=false,privateNoAlias=false;
    uint64_t generation=0,resourceGeneration=0;
    uint32_t effectContext=0,resourceContext=0;
    FfxResourceInternal color{},depth{},motion{},corrected{};
    // Only private SDK-owned intermediates; corrected is included.
    std::array<FfxResourceInternal,MaxPrivate> scratch{};
    uint32_t scratchCount=0;
    // Previously initialized read-only private resources (weights/history).
    std::array<FfxResourceInternal,MaxPrivate> persistent{};
    uint32_t persistentCount=0;
};
struct Decision {Result result;uint32_t inserted=0,rewritten=0;};
inline bool Same(FfxResourceInternal a,FfxResourceInternal b) noexcept {
    return a.internalIndex==b.internalIndex;
}
inline bool Valid(FfxResourceInternal a) noexcept {return a.internalIndex>0;}
template<size_t N> inline int Find(const std::array<FfxResourceInternal,N>& a,
                                    uint32_t n,FfxResourceInternal id) noexcept {
    for(uint32_t i=0;i<n;++i)if(Same(a[i],id))return int(i);
    return -1;
}
inline bool External(const Lease& l,FfxResourceInternal id) noexcept {
    return Same(id,l.color)||Same(id,l.depth)||Same(id,l.motion);
}
inline bool Private(const Lease& l,FfxResourceInternal id) noexcept {
    return Find(l.scratch,l.scratchCount,id)>=0||Find(l.persistent,l.persistentCount,id)>=0;
}
inline bool ResourceContract(const Lease& l) noexcept {
    if(!Valid(l.color)||!Valid(l.depth)||!Valid(l.motion)||!Valid(l.corrected)||
       Same(l.color,l.depth)||Same(l.color,l.motion)||Same(l.depth,l.motion)||
       !l.scratchCount||l.scratchCount>MaxPrivate||l.persistentCount>MaxPrivate||
       Find(l.scratch,l.scratchCount,l.corrected)<0)return false;
    for(uint32_t i=0;i<l.scratchCount;++i){
        auto id=l.scratch[i];
        if(!Valid(id)||External(l,id)||Find(l.scratch,i,id)>=0||
           Find(l.persistent,l.persistentCount,id)>=0)return false;
    }
    for(uint32_t i=0;i<l.persistentCount;++i){
        auto id=l.persistent[i];
        if(!Valid(id)||External(l,id)||Find(l.persistent,i,id)>=0)return false;
    }
    return true;
}
// The older source-buildable SDK stores a complete pipeline value in each
// job; the modern SDK stores a pointer. Never reinterpret one ABI as another.
inline const FfxPipelineState* Pipeline(const FfxComputeJobDescription& c) noexcept {
#if defined(DECKBILD_PROVIDER_SDK_314)
    return &c.pipeline;
#else
    return c.pipeline;
#endif
}
inline bool SkipBarriers(const FfxComputeJobDescription& c) noexcept {
#if defined(DECKBILD_PROVIDER_SDK_314)
    (void)c;return false; // no flags field in this pinned ABI
#else
    return c.flags!=0;
#endif
}
inline bool ComputeContract(const FfxComputeJobDescription& c) noexcept {
    auto* p=Pipeline(c);
    // Reject bindless/static descriptors, indirect work and disabled barriers.
    if(!p||!p->rootSignature||!p->pipeline||p->cmdSignature||
       c.cmdArgument.internalIndex||c.cmdArgumentOffset||SkipBarriers(c)||
       !c.dimensions[0]||!c.dimensions[1]||!c.dimensions[2]||
       c.dimensions[0]>65535||c.dimensions[1]>65535||c.dimensions[2]>65535||
       p->srvTextureCount>FFX_MAX_NUM_SRVS||p->srvBufferCount>FFX_MAX_NUM_SRVS||
       p->uavTextureCount>FFX_MAX_NUM_UAVS||p->uavBufferCount>FFX_MAX_NUM_UAVS||
       p->constCount>FFX_MAX_NUM_CONST_BUFFERS||p->staticTextureSrvCount||
       p->staticBufferSrvCount||p->staticTextureUavCount||p->staticBufferUavCount)return false;
    for(uint32_t i=0;i<p->constCount;++i)
        if(!c.cbs[i].data||!c.cbs[i].num32BitEntries||c.cbs[i].num32BitEntries>4096)return false;
    return true;
}
// Preflight all changes first. No original queue bytes are changed on denial.
// Backend owner must also prove underlying resource identity (not just index),
// registered effect context, view compatibility, full pixel coverage and
// retirement. This queue transaction cannot manufacture those facts.
inline Decision Splice(FfxGpuJobDescription* jobs,uint32_t& count,uint32_t capacity,
                       const FfxGpuJobDescription* prefix,uint32_t prefixCount,
                       const Lease& l) noexcept {
    static_assert(std::is_trivially_copyable_v<FfxGpuJobDescription>);
    if(!l.enabled)return {Result::BypassDisabled};
    if(!l.providerOwned||!l.serialized||!l.exactStateAndViews||
       !l.immutableUntilRetire||!l.privateNoAlias||!l.generation||
       l.generation!=l.resourceGeneration||l.effectContext!=l.resourceContext)
        return {Result::BypassUnproven};
    if(!jobs||!prefix||!count||!prefixCount||prefixCount>MaxPrefix||
       count>capacity||capacity>MaxOriginal||prefixCount>capacity-count)
        return {Result::BypassCapacity};
    // Reject overlapping input/output array spans before any copying.
    const auto a=reinterpret_cast<uintptr_t>(jobs),b=reinterpret_cast<uintptr_t>(prefix);
    const auto bytes=sizeof(FfxGpuJobDescription)*size_t(capacity);
    const auto pbytes=sizeof(FfxGpuJobDescription)*size_t(prefixCount);
    if((a<=b&&b-a<bytes)||(b<a&&a-b<pbytes))return {Result::BypassAlias};
    if(!ResourceContract(l))return {Result::BypassAlias};
    std::array<bool,MaxPrivate> initialized{};
    bool readsColor=false;
    // Prefix may only read declared external inputs, initialized scratch or
    // persistent read-only resources, and may write only private scratch.
    for(uint32_t j=0;j<prefixCount;++j){
        if(prefix[j].jobType!=FFX_GPU_JOB_COMPUTE||
           !ComputeContract(prefix[j].computeJobDescriptor))return {Result::BypassInvalidJob};
        const auto& c=prefix[j].computeJobDescriptor;const auto& p=*Pipeline(c);
        std::array<bool,MaxPrivate> reads{},writes{};
        auto read=[&](FfxResourceInternal id){
            if(!Valid(id))return false;
            if(External(l,id)){readsColor|=Same(id,l.color);return true;}
            if(Find(l.persistent,l.persistentCount,id)>=0)return true;
            const int s=Find(l.scratch,l.scratchCount,id);
            if(s<0||!initialized[s])return false;
            reads[s]=true;return true;
        };
        auto write=[&](FfxResourceInternal id){
            const int s=Find(l.scratch,l.scratchCount,id);
            if(s<0||reads[s]||writes[s])return false;
            writes[s]=true;return true;
        };
        for(uint32_t i=0;i<p.srvTextureCount;++i)
            if(!read(c.srvTextures[i].resource))return {Result::BypassUninitialized};
        for(uint32_t i=0;i<p.srvBufferCount;++i)
            if(!read(c.srvBuffers[i].resource))return {Result::BypassUninitialized};
        for(uint32_t i=0;i<p.uavTextureCount;++i)
            if(c.uavTextures[i].mip||!write(c.uavTextures[i].resource))return {Result::BypassAlias};
        for(uint32_t i=0;i<p.uavBufferCount;++i)
            if(!write(c.uavBuffers[i].resource))return {Result::BypassAlias};
        bool any=false;for(uint32_t i=0;i<l.scratchCount;++i)if(writes[i]){initialized[i]=true;any=true;}
        if(!any)return {Result::BypassInvalidJob};
    }
    if(!readsColor||!initialized[Find(l.scratch,l.scratchCount,l.corrected)])
        return {Result::BypassUninitialized};
    // Original jobs may not already reference private model resources. Only
    // the SDK-declared INPUT_COLOR texture-SRV binding may be replaced.
    // Unknown operations, input writes and copies deny without mutation.
    uint32_t rewritten=0;
    for(uint32_t j=0;j<count;++j){
        const auto& job=jobs[j];
        auto safe=[&](FfxResourceInternal r){return !Same(r,l.color)&&!Private(l,r);};
        switch(job.jobType){
        case FFX_GPU_JOB_CLEAR_FLOAT:
            if(!safe(job.clearJobDescriptor.target))return {Result::BypassAlias};break;
        case FFX_GPU_JOB_DISCARD:
            if(!safe(job.discardJobDescriptor.target))return {Result::BypassAlias};break;
        case FFX_GPU_JOB_BARRIER:
            if(!safe(job.barrierDescriptor.resource))return {Result::BypassAlias};break;
        case FFX_GPU_JOB_COPY:
            if(!safe(job.copyJobDescriptor.src)||!safe(job.copyJobDescriptor.dst))
                return {Result::BypassAlias};break;
        case FFX_GPU_JOB_COMPUTE:{
            const auto& c=job.computeJobDescriptor;
            if(!ComputeContract(c))return {Result::BypassInvalidJob};
            const auto& p=*Pipeline(c);
            for(uint32_t i=0;i<p.srvTextureCount;++i){
                auto r=c.srvTextures[i].resource;
                if(Private(l,r))return {Result::BypassAlias};
                const bool role=p.srvTextureBindings[i].resourceIdentifier==ColorRole;
                if(role!=Same(r,l.color))return {Result::BypassInvalidJob};
                if(role)++rewritten;
            }
            for(uint32_t i=0;i<p.srvBufferCount;++i)
                if(!safe(c.srvBuffers[i].resource))return {Result::BypassAlias};
            for(uint32_t i=0;i<p.uavTextureCount;++i)
                if(!safe(c.uavTextures[i].resource))return {Result::BypassAlias};
            for(uint32_t i=0;i<p.uavBufferCount;++i)
                if(!safe(c.uavBuffers[i].resource))return {Result::BypassAlias};
            break;}
        default:return {Result::BypassInvalidJob};
        }
    }
    if(!rewritten)return {Result::BypassMissingColor};
    // Commit: all operations are bounded trivially-copyable memory changes.
    // The owner holds its queue lock; no allocation, SDK callbacks or
    // partial dispatch can occur here. Existing FSR order is unchanged.
    std::memmove(jobs+prefixCount,jobs,size_t(count)*sizeof(*jobs));
    std::memcpy(jobs,prefix,size_t(prefixCount)*sizeof(*jobs));
    for(uint32_t j=prefixCount;j<count+prefixCount;++j)
        if(jobs[j].jobType==FFX_GPU_JOB_COMPUTE){
            auto& c=jobs[j].computeJobDescriptor;
            for(uint32_t i=0;i<Pipeline(c)->srvTextureCount;++i)
                if(Pipeline(c)->srvTextureBindings[i].resourceIdentifier==ColorRole)
                    c.srvTextures[i].resource=l.corrected;
        }
    count+=prefixCount;
    return {Result::Spliced,prefixCount,rewritten};
}
}
