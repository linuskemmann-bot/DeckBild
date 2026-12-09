#pragma once
// SDK 1.1.4 DX12 research queue only. Caller serializes the effect and
// supplies separate, live job arrays. CPU atomicity is not GPU retirement.
#include <cstdint>
#include <cstring>
#include <type_traits>

namespace deckbild::provider314 {
constexpr std::uint32_t HistoryJobs=2, ModelJobs=9;
// Pinned fsr3upscalerDispatch: at most 4 first-use clears + 3 reset clears
// + 2 depth/SPD clears + 5 discards + 1 SPD clear + 9 native compute jobs.
constexpr std::uint32_t NativeTailMax=9, NativeDispatchMax=24;
inline bool QueueFits(std::uint32_t used,std::uint32_t capacity,
                      std::uint32_t add,std::uint32_t reserve) noexcept {
    return used<=capacity && reserve<=capacity-used && add<=capacity-used-reserve;
}
template<class Job>
bool AppendV11Jobs(Job* queue,std::uint32_t& used,std::uint32_t capacity,
                  const Job* history,const Job* model,std::uint32_t count) noexcept {
    static_assert(std::is_trivially_copyable<Job>::value,"SDK jobs must be byte-copyable");
    if(!queue||!history||!model||count!=ModelJobs||
       !QueueFits(used,capacity,HistoryJobs+ModelJobs,NativeTailMax))return false;
    // Sources are independent arrays owned by the synchronous dispatch.
    // No queue mutation before all admission checks; publish count last.
    std::memcpy(queue+used,history,HistoryJobs*sizeof(Job));
    std::memcpy(queue+used+HistoryJobs,model,ModelJobs*sizeof(Job));
    used+=HistoryJobs+ModelJobs;
    return true;
}
}
