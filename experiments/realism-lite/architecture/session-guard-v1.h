#pragma once
#include "frame-contract-v1.h"
#include <cstdint>
#include <cmath>

namespace deckbild::neural {
// Logical, single-owner, non-blocking admission state. NOT a GPU fence,
// resource owner, thread-safe object, or permission to submit GPU commands.
// The backend must keep actual resources alive until confirmed completion.
// Call all methods on the serialized session owner; never wait in Present.
struct Ticket {
    uint64_t session=0, frame=0;
    explicit operator bool() const noexcept { return session && frame; }
};
enum class Completion : uint8_t { Pending, Completed, DeviceLost };
class SessionGuard {
    uint64_t session_=0, lastFrame_=0, lastPresented_=0;
    Ticket pending_{};
    unsigned overBudget_=0, warmup_=0;
    double pendingBudgetMs_=0;
    bool stopped_=true, poisoned_=false;
public:
    SessionGuard()=default;
    SessionGuard(const SessionGuard&)=delete;
    SessionGuard& operator=(const SessionGuard&)=delete;
    bool Begin(uint64_t session) noexcept {
        if (!session || session<=session_ || !stopped_ || pending_ || poisoned_) return false;
        session_=session; lastFrame_=0; lastPresented_=0; warmup_=0; overBudget_=0; stopped_=false;
        return true;
    }
    void Stop() noexcept { stopped_=true; }
    // Count only backend-confirmed, successful native presentations.
    // Failed or unverified presentations break the warm-up sequence.
    void Presented(uint64_t session, uint64_t frame, bool verifiedNativeSuccess) noexcept {
        if(session!=session_ || stopped_) return;
        if(!frame || frame<=lastPresented_) return;
        lastPresented_=frame;
        if(!verifiedNativeSuccess) warmup_=0;
        else if(warmup_<120) ++warmup_;
    }
    Ticket Admit(const Frame& f,const Capabilities& c,const Policy& p) noexcept {
        if(stopped_ || f.session!=session_ || !f.frame ||
           f.frame<=lastFrame_) return {};
        lastFrame_=f.frame;
        if(pending_ || warmup_<120) return {};
        const auto plan=Choose(f,c,p);
        if(plan.decision!=Decision::Baseline && plan.decision!=Decision::Scene) return {};
        pending_={session_,f.frame};
        pendingBudgetMs_=p.correctionBudgetMs;
        return pending_;
    }
    // A ticket alone does not establish a fence. Backend must verify completion
    // of the exact submission; stale and duplicate callbacks never clear it.
    bool Report(Ticket t, Completion status, double gpuMs) noexcept {
        if(poisoned_ || !pending_ || t.session!=pending_.session || t.frame!=pending_.frame) return false;
        if(status==Completion::Pending) return false;
        if(status==Completion::DeviceLost) {
            stopped_=true; poisoned_=true;
            // Do not authorize reuse of resources or session restart on device loss.
            return false;
        }
        pending_={};
        const double budgetMs=pendingBudgetMs_; pendingBudgetMs_=0;
        if(!std::isfinite(gpuMs)||!std::isfinite(budgetMs)||gpuMs<=0||budgetMs<=0) {
            Stop(); return true;
        }
        if(gpuMs>budgetMs) { if(++overBudget_>=3) Stop(); }
        else overBudget_=0;
        return true;
    }
    bool Stopped() const noexcept { return stopped_; }
    bool InFlight() const noexcept { return bool(pending_); }
    bool Matches(Ticket t) const noexcept { return pending_&&t.session==pending_.session&&t.frame==pending_.frame; }
};
}
