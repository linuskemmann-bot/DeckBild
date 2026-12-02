#pragma once
// Independent conservative snapshot for D3D12 root constants. The owner
// supplies the actual signature layout and generation, not guessed counts.
// Undefined values remain undefined: replay only after every word is known.
#include <cstdint>
#include <array>
namespace realism::runway {
class RootConstants {
    struct Block {unsigned count=0;uint64_t known=0;std::array<uint32_t,64> values{};};
    std::array<Block,64> blocks_{};
    uint64_t generation_=0;
    bool valid_=false;
    static uint64_t mask(unsigned count) noexcept {return count==64?UINT64_MAX:((uint64_t{1}<<count)-1);}
public:
    bool Begin(uint64_t generation,const unsigned* counts,unsigned size) noexcept {
        blocks_={};generation_=0;valid_=false;
        if(!generation||size>64||(size&&!counts))return false;
        unsigned total=0;
        for(unsigned i=0;i<size;i++){
            if(counts[i]>64||counts[i]>64-total)return false;
            total+=counts[i];blocks_[i].count=counts[i];
        }
        generation_=generation;valid_=true;return true;
    }
    void Invalidate() noexcept {valid_=false;}
    bool Write(uint64_t generation,unsigned index,unsigned offset,unsigned count,const uint32_t* values) noexcept {
        if(!valid_||generation!=generation_||index>=blocks_.size()||!count||!values){valid_=false;return false;}
        auto& b=blocks_[index];
        if(offset>=b.count||count>b.count-offset){valid_=false;return false;}
        for(unsigned i=0;i<count;i++)b.values[offset+i]=values[i];
        b.known|=mask(count)<<offset;return true;
    }
    bool Ready(uint64_t generation)const noexcept{
        if(!valid_||generation!=generation_)return false;
        for(const auto& b:blocks_)if(b.count&&b.known!=mask(b.count))return false;
        return true;
    }
    template<class Emit> bool Replay(uint64_t generation,Emit emit)const {
        if(!Ready(generation))return false;
        for(unsigned i=0;i<blocks_.size();i++)if(blocks_[i].count)emit(i,blocks_[i].count,blocks_[i].values.data());
        return true;
    }
};
}
