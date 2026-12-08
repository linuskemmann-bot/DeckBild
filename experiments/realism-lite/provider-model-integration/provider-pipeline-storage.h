#pragma once
// Research-only context-owned storage for three provider pipelines.
// A single raw pointer stays in the SDK's memset-initialized opaque context.
// Only the serialized context owner may create/release it, with GPU work retired.
#include <cstdint>
#include <memory>
#include <new>

namespace deckbild::provider314 {
constexpr std::uint32_t ModelPipelineCount=3;

template<class Pipeline,class Create,class Destroy>
bool CreateModelPipelines(Pipeline*& slot,Create create,Destroy destroy) noexcept {
    if(slot)return false;
    std::unique_ptr<Pipeline[]> pending(new(std::nothrow) Pipeline[ModelPipelineCount]{});
    if(!pending)return false;
    for(std::uint32_t i=0;i<ModelPipelineCount;++i){
        if(!create(i,pending[i])){
            // Include the failing entry: a backend may have initialized part of it.
            // The pinned DX12 destroy function accepts an empty pipeline state.
            for(std::uint32_t n=i+1;n>0;--n)destroy(pending[n-1]);
            return false;
        }
    }
    slot=pending.release();
    return true;
}

template<class Pipeline,class Destroy>
void DestroyModelPipelines(Pipeline*& slot,Destroy destroy) noexcept {
    if(!slot)return;
    std::unique_ptr<Pipeline[]> pending(slot);
    slot=nullptr;
    for(std::uint32_t n=ModelPipelineCount;n>0;--n)destroy(pending[n-1]);
}
}
