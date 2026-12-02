#pragma once
#include <cstdint>
#include <cmath>
namespace realism {
// Fail closed for unavailable or insufficient physical-memory measurements.
class MemoryGuard {
    bool stopped_=false;
public:
    static constexpr uint64_t ReserveBytes=2048ull*1024*1024;
    bool Sample(bool valid,uint64_t available,uint64_t total) noexcept {
        if(!valid||total<ReserveBytes||available>total||available<ReserveBytes)stopped_=true;
        return !stopped_;
    }
    bool Stopped()const noexcept{return stopped_;}
};
class StartupGuard {
    const void* chain_=nullptr;
    const void* queue_=nullptr;
    unsigned good_=0,slow_=0,busy_=0;
    uint64_t pendingSince_=0;
    bool pendingObserved_=false;
    uint64_t serial_=0;
    bool stopped_=false;
    bool clockSeen_=false;
    uint64_t previousPresentMs_=0;
public:
    static constexpr unsigned WarmupFrames=120;
    static constexpr double BudgetMs=4.;
    static constexpr uint64_t PresentGapMs=250;
    static constexpr uint64_t MemorySampleMs=250;
    // Loading, suspend, long stalls: require a fresh warmup, never submit
    // a correction immediately on the first frame after a long gap.
    void PresentClock(uint64_t now) noexcept {
        if(stopped_)return;
        if(clockSeen_&&(now<previousPresentMs_||now-previousPresentMs_>=PresentGapMs))good_=0;
        previousPresentMs_=now;clockSeen_=true;
    }
    static constexpr unsigned SlowLimit=3;
    static constexpr unsigned BusyLimit=8;
    static constexpr uint64_t PendingLimitMs=250;
    // Never submit again after sustained backlog. No wait and no release of live resources.
    bool Pending(bool pending,uint64_t now) noexcept {
        if(stopped_)return false;
        if(!pending){busy_=0;pendingObserved_=false;return true;}
        if(!pendingObserved_){pendingObserved_=true;pendingSince_=now;}
        if(++busy_>=BusyLimit||now<pendingSince_||now-pendingSince_>=PendingLimitMs)stopped_=true;
        return !stopped_;
    }
    bool Ready(const void* chain,const void* queue)const noexcept{
        return !stopped_&&chain&&queue&&chain==chain_&&queue==queue_&&good_>=WarmupFrames;
    }
    void Presented(const void* chain,const void* queue,bool success,bool ordinary) noexcept{
        if(stopped_||!ordinary||!chain||!queue)return;
        if(chain_!=chain||queue_!=queue){chain_=chain;queue_=queue;good_=0;}
        if(!success){good_=0;return;}
        if(good_<WarmupFrames)++good_;
    }
    void Reset(const void* chain) noexcept {if(chain==chain_){good_=0;slow_=0;busy_=0;pendingObserved_=false;}}
    void Sample(uint64_t serial,double ms) noexcept{
        if(stopped_||!serial||serial<=serial_)return;
        serial_=serial;
        if(!std::isfinite(ms)||ms<=0){stopped_=true;return;}
        slow_=ms>BudgetMs?slow_+1:0;
        if(slow_>=SlowLimit)stopped_=true;
    }
    void Stop() noexcept {stopped_=true;}
    bool Stopped()const noexcept{return stopped_;}
};
}
