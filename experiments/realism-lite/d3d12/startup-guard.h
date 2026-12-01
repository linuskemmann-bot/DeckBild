#pragma once
#include <cstdint>
#include <cmath>
namespace realism {
// Fail closed for unavailable or insufficient physical-memory measurements.
class MemoryGuard {
    bool stopped_=false;
public:
    static constexpr uint64_t ReserveBytes=1536ull*1024*1024;
    bool Sample(bool valid,uint64_t available,uint64_t total) noexcept {
        if(!valid||total<ReserveBytes||available>total||available<ReserveBytes)stopped_=true;
        return !stopped_;
    }
    bool Stopped()const noexcept{return stopped_;}
};
class StartupGuard {
    const void* chain_=nullptr;
    const void* queue_=nullptr;
    unsigned good_=0,slow_=0;
    uint64_t serial_=0;
    bool stopped_=false;
public:
    static constexpr unsigned WarmupFrames=120;
    static constexpr double BudgetMs=4.;
    static constexpr unsigned SlowLimit=3;
    bool Ready(const void* chain,const void* queue)const noexcept{
        return !stopped_&&chain&&queue&&chain==chain_&&queue==queue_&&good_>=WarmupFrames;
    }
    void Presented(const void* chain,const void* queue,bool success,bool ordinary) noexcept{
        if(stopped_||!ordinary||!chain||!queue)return;
        if(chain_!=chain||queue_!=queue){chain_=chain;queue_=queue;good_=0;}
        if(!success){good_=0;return;}
        if(good_<WarmupFrames)++good_;
    }
    void Reset(const void* chain) noexcept {if(chain==chain_){good_=0;slow_=0;}}
    void Sample(uint64_t serial,double ms) noexcept{
        if(stopped_||!serial||serial<=serial_||!std::isfinite(ms)||ms<0)return;
        serial_=serial;slow_=ms>BudgetMs?slow_+1:0;
        if(slow_>=SlowLimit)stopped_=true;
    }
    void Stop() noexcept {stopped_=true;}
    bool Stopped()const noexcept{return stopped_;}
};
}
