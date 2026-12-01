#pragma once
// Original DeckBild v1 logical contract. No graphics API objects, no DLL loading,
// no hardware or game approval. Native adapters must additionally prove lifetime,
// synchronization and resource states before submitting GPU work.
#include <cstdint>
#include <cmath>
namespace deckbild::neural {
enum class Encoding : uint8_t { Unknown, SdrCode, SceneLinear709, ScRGB, PQ };
enum class Stage : uint8_t { Unknown, PreUpscaleScene, PostUpscalePreUI, Presentation };
enum class FrameKind : uint8_t { Unknown, Native, Generated };
enum class Mode : uint8_t { Off, Observe, ColorBaseline, SceneModel };
enum class Decision : uint8_t { Bypass, Observe, Baseline, Scene };
enum class Reason : uint8_t { Off, NotApproved, InvalidFrame, UnsupportedModel, MissingEvidence, Budget, Accepted };
struct Extent {
    uint32_t width=0,height=0;
    bool Valid() const noexcept {return width>0&&height>0&&width<=16384&&height<=16384;}
    uint64_t Pixels() const noexcept {return uint64_t(width)*height;}
};
struct Frame {
    uint64_t session=0,frame=0;
    Extent render{},output{},input{},model{};
    Encoding encoding=Encoding::Unknown;
    Stage stage=Stage::Unknown;
    FrameKind kind=FrameKind::Unknown;
    bool encodingVerified=false,ownershipVerified=false,queueVerified=false,statesVerified=false,lifetimeVerified=false;
    bool colorReadable=false,depthVerified=false,motionVerified=false,preUIVerified=false;
    bool historyReset=false;
    float exposure=1.f;
};
struct Capabilities {
    bool verifiedBackend=false,authorizedModel=false,hardwareMeasured=false;
    bool sdr=false,linear=false,scrgb=false,pq=false;
    bool colorBaseline=false,sceneModel=false;
    bool requiresDepth=false,requiresMotion=false;
    bool preUpscale=false,postUpscale=false,presentation=false;
    Extent maxModel{};
    uint64_t peakBytes=0;
};
struct Policy {
    Mode mode=Mode::Off;
    bool explicitConsent=false,runtimeApproved=false,hudAccepted=false,externalFGOff=false;
    bool sceneCutOrResize=false;
    uint64_t availableBytes=0;
    double correctionBudgetMs=0,measuredP95Ms=0;
};
struct Plan {Decision decision=Decision::Bypass; Reason reason=Reason::Off; bool resetHistory=true;};
inline bool Supports(const Capabilities& c,Encoding e) noexcept {
    switch(e){case Encoding::SdrCode:return c.sdr;case Encoding::SceneLinear709:return c.linear;
    case Encoding::ScRGB:return c.scrgb;case Encoding::PQ:return c.pq;default:return false;}
}
inline bool StageSupported(const Capabilities& c, Stage s) noexcept {
    switch(s){case Stage::PreUpscaleScene:return c.preUpscale;case Stage::PostUpscalePreUI:return c.postUpscale;
    case Stage::Presentation:return c.presentation;default:return false;}
}
inline Plan Choose(const Frame& f,const Capabilities& c,const Policy& p) noexcept {
    auto bypass=[](Reason r){return Plan{Decision::Bypass,r,true};};
    if(p.mode==Mode::Off)return bypass(Reason::Off);
    if(!p.explicitConsent)return bypass(Reason::NotApproved);
    if(!f.session||!f.frame||!f.output.Valid()||!f.input.Valid())return bypass(Reason::InvalidFrame);
    // Presentation metadata may lack the internal render extent. Never infer
    // it from the backbuffer. Execution still requires a valid render extent.
    if(p.mode==Mode::Observe){
        const bool unknownRender=!f.render.width&&!f.render.height;
        if(!f.render.Valid()&&!(unknownRender&&f.stage==Stage::Presentation&&
            f.input.width==f.output.width&&f.input.height==f.output.height))
            return bypass(Reason::InvalidFrame);
        return {Decision::Observe,Reason::Accepted,true};
    }
    if(!f.render.Valid())return bypass(Reason::InvalidFrame);
    if(!p.runtimeApproved||!c.verifiedBackend||!c.authorizedModel||!c.hardwareMeasured)return bypass(Reason::NotApproved);
    if(!f.model.Valid()||!c.maxModel.Valid()||f.model.width>c.maxModel.width||f.model.height>c.maxModel.height||
       f.model.width>f.input.width||f.model.height>f.input.height||!Supports(c,f.encoding)||!StageSupported(c,f.stage))
        return bypass(Reason::UnsupportedModel);
    const auto expected=f.stage==Stage::PreUpscaleScene?f.render:f.output;
    if(f.input.width!=expected.width||f.input.height!=expected.height||
       !f.encodingVerified||!f.ownershipVerified||!f.queueVerified||!f.statesVerified||!f.lifetimeVerified||
       !f.colorReadable||f.kind!=FrameKind::Native||!std::isfinite(f.exposure)||f.exposure<=0.f)
        return bypass(Reason::MissingEvidence);
    if(!p.externalFGOff)return bypass(Reason::MissingEvidence); // v1 no FG execution approval
    if(!c.peakBytes||c.peakBytes>p.availableBytes||!std::isfinite(p.correctionBudgetMs)||
       !std::isfinite(p.measuredP95Ms)||p.correctionBudgetMs<=0||p.measuredP95Ms<=0||
       p.measuredP95Ms>p.correctionBudgetMs)return bypass(Reason::Budget);
    if(p.mode==Mode::ColorBaseline){
        if(!c.colorBaseline||f.stage!=Stage::Presentation||!p.hudAccepted)return bypass(Reason::MissingEvidence);
        return {Decision::Baseline,Reason::Accepted,true}; // stateless
    }
    if(p.mode==Mode::SceneModel){
        if(!c.sceneModel||f.stage==Stage::Presentation||!f.preUIVerified||
           (c.requiresDepth&&!f.depthVerified)||(c.requiresMotion&&!f.motionVerified))return bypass(Reason::MissingEvidence);
        return {Decision::Scene,Reason::Accepted,f.historyReset||p.sceneCutOrResize||!f.motionVerified||!f.depthVerified};
    }
    return bypass(Reason::NotApproved);
}
}
