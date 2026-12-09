#pragma once
// Private, serialized DX12 research contract. Not a game or public SDK ABI.
// A dedicated owner must exclusively control list submission and fence signals.
#include <cstdint>
namespace deckbild::provider314 {
constexpr std::uint64_t OwnerKey=0x44424f574e455231ull;
constexpr std::uint64_t OwnerArm=1,OwnerDiscard=2;
struct OwnerLease {
    std::uint32_t bytes=sizeof(OwnerLease),version=1;
    void* fence=nullptr;
    void* queue=nullptr;
    void* list=nullptr;
    std::uint64_t target=0;
};
enum class OwnerPhase { Empty,Armed,Pending,Faulted,Discarded };
struct OwnerGate {
    OwnerPhase phase=OwnerPhase::Empty;
    OwnerLease lease{};
    static constexpr std::uint64_t Removed=UINT64_MAX;
    bool Same(const OwnerLease& x)const noexcept {
        return x.fence==lease.fence&&x.queue==lease.queue&&x.list==lease.list;
    }
    bool Arm(const OwnerLease& x,std::uint64_t completed) noexcept {
        if(x.bytes!=sizeof(OwnerLease)||x.version!=1||!x.fence||!x.queue||!x.list||
           completed>=Removed-1||x.target!=completed+1)return false;
        if(phase!=OwnerPhase::Empty &&
           (phase!=OwnerPhase::Pending||!Same(x)||completed!=lease.target))return false;
        lease=x;phase=OwnerPhase::Armed;return true;
    }
    bool CanRecord(void* list,std::uint64_t completed)const noexcept {
        return phase==OwnerPhase::Armed&&list==lease.list&&completed==lease.target-1;
    }
    bool Finish(bool ok) noexcept {
        if(phase!=OwnerPhase::Armed)return false;
        phase=ok?OwnerPhase::Pending:OwnerPhase::Faulted;return true;
    }
    bool Discard(const OwnerLease& x,std::uint64_t completed) noexcept {
        // Explicit owner attestation AFTER closing/resetting an unsubmitted list.
        // A fence alone does not establish that the owner actually discarded it.
        if((phase!=OwnerPhase::Faulted&&phase!=OwnerPhase::Armed)||
           x.bytes!=sizeof(OwnerLease)||x.version!=1||!Same(x)||x.target!=lease.target||
           completed!=lease.target-1)return false;
        phase=OwnerPhase::Discarded;return true;
    }
    bool CanDestroy(std::uint64_t completed)const noexcept {
        return phase==OwnerPhase::Empty||phase==OwnerPhase::Discarded||
            (phase==OwnerPhase::Pending&&completed==lease.target);
    }
};
}
