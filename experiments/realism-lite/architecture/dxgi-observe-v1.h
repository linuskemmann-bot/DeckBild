#pragma once
#include "frame-contract-v1.h"
#include <cstdint>

namespace deckbild::neural {
// Scalar-only translation of the existing DXGI observation. The caller
// checks the real direct queue and canonical COM device identity before
// constructing this record. No GPU objects, ownership transfer or commands.
struct DxgiPresentationEvidence {
    uint64_t session=0, frame=0, width=0, height=0;
    bool directQueue=false, sameDevice=false, texture2D=false;
};
inline Frame ObserveDxgi(const DxgiPresentationEvidence& e) noexcept {
    Frame f{};
    if(!e.session||!e.frame||!e.directQueue||!e.sameDevice||!e.texture2D||
       !e.width||!e.height||e.width>16384||e.height>16384)return f;
    f.session=e.session; f.frame=e.frame;
    f.input=f.output={static_cast<uint32_t>(e.width),static_cast<uint32_t>(e.height)};
    f.stage=Stage::Presentation;
    // Format is not proof of encoding. Present is not proof of native
    // provenance, ordering, state, lifetime or actual render resolution.
    // Keep every execution-related field at its conservative default.
    return f;
}
inline bool AcceptDxgiObservation(const DxgiPresentationEvidence& e) noexcept {
    Policy p{}; p.mode=Mode::Observe; p.explicitConsent=true;
    return Choose(ObserveDxgi(e),Capabilities{},p).decision==Decision::Observe;
}
}
