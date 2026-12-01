#pragma once
#include "session-guard-v1.h"
#include <limits>
namespace deckbild::neural {
// Bridge for a single serialized backend slot whose lifetime exceeds binding.
// Receipts are observations of backend-owned fences, never a fence themselves.
// No waits, resource release, submission, or authority to enable rendering.
// Not valid for PresentationRing's aggregate/latest timestamp interface.
class SlotCompletion {
    const void* slot_=nullptr;
    uint64_t serial_=0;
    Ticket ticket_{};
public:
    SlotCompletion()=default;
    SlotCompletion(const SlotCompletion&)=delete;
    SlotCompletion& operator=(const SlotCompletion&)=delete;
    template<class Receipt>
    bool Bind(SessionGuard& g, Ticket ticket, const Receipt& before, const Receipt& after) noexcept {
        if(ticket_||!g.Matches(ticket)||!before.slot||before.slot!=after.slot||
           before.pending||before.retained||before.faulted||before.deviceLost||
           before.submitted!=before.retired||before.submitted==UINT64_MAX||
           after.submitted!=before.submitted+1||after.retired!=before.retired||
           !after.pending||!after.retained){
            g.Stop();return false;
        }
        slot_=after.slot;serial_=after.submitted;ticket_=ticket;
        if(after.faulted||after.deviceLost||!after.signaled)g.Stop();
        return true;
    }
    template<class Receipt>
    bool Poll(SessionGuard& g,const Receipt& r) noexcept {
        if(!ticket_||!g.Matches(ticket_)||r.slot!=slot_||r.submitted<serial_)return false;
        if(r.deviceLost){g.Report(ticket_,Completion::DeviceLost,0);return false;}
        if(r.submitted!=serial_){g.Stop();return false;} // no reuse ahead of retirement
        if(r.faulted)g.Stop();
        if(r.pending||r.retained||!r.signaled||r.retired!=serial_)return false;
        const double ms=r.timing==serial_?r.gpuMs:std::numeric_limits<double>::quiet_NaN();
        if(!g.Report(ticket_,Completion::Completed,ms))return false;
        ticket_={};slot_=nullptr;serial_=0;return true;
    }
};
}
