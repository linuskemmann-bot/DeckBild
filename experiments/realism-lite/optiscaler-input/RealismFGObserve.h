// Explicit metadata-only diagnostic. No GPU work, resource retention or frame authorization.
#pragma once
#include <windows.h>
#include <atomic>
#include <cstdio>
#include <shared_mutex>
#include <cstdint>
namespace RealismFGObserve {
inline bool Enabled() noexcept {
    char f[8]{},app[16]{};
    return GetEnvironmentVariableA("DECKBILD_REALISM_FG_INSPECT",f,8)==1&&f[0]=='1'&&
           GetEnvironmentVariableA("SteamAppId",app,16)==6&&lstrcmpA(app,"292030")==0;
}
enum class Stage { XeFGTag, FSRConfigure, FSRCallback };
inline bool Due(Stage stage=Stage::XeFGTag) noexcept {
    static std::atomic<unsigned long long> clocks[3]{};
    auto& last=clocks[static_cast<unsigned>(stage)];
    const auto now=GetTickCount64();
    auto old=last.load(std::memory_order_relaxed);
    return now-old>=5000&&last.compare_exchange_strong(old,now,std::memory_order_relaxed);
}
// Scalar metadata only. Never dereference an unretained GPU resource.
struct ResourceInfo {
    bool found=false,resource=false,copy=false,waiting=false;
    int slot=-1;
    unsigned validity=0,state=0,left=0,top=0,height=0;
    uint64_t width=0;
};
template<class Map,class Key>
ResourceInfo ReadResource(const Map& map,Key key) {
    auto it=map.find(key);
    if(it==map.end())return {};
    const auto& r=it->second;
    return {true,r.resource!=nullptr,r.copy!=nullptr,r.waitingExecution,r.frameIndex,
        static_cast<unsigned>(r.validity),static_cast<unsigned>(r.state),r.left,r.top,r.height,r.width};
}
// Metadata-only negative evidence. Even zero metadata blockers is not
// authorization: color encoding, ordering, GPU lifetime and mask semantics
// remain unverified. Dimensions need not match between render and output.
enum Blocker : unsigned {
    MissingColor=1u<<0, MissingDepth=1u<<1, MissingMotion=1u<<2,
    SlotMismatch=1u<<3, PendingExecution=1u<<4, UnknownRectangle=1u<<5,
    UISeparationUnverified=1u<<6, ColorEncodingUnverified=1u<<7,
    QueueOrderUnverified=1u<<8, LifetimeUnverified=1u<<9,
    NativeIdentityUnverified=1u<<10, GeometryAlignmentUnverified=1u<<11
};
constexpr unsigned AlwaysUnverified=UISeparationUnverified|ColorEncodingUnverified|
    QueueOrderUnverified|LifetimeUnverified|NativeIdentityUnverified|GeometryAlignmentUnverified;
inline unsigned Blockers(const ResourceInfo (&v)[4],unsigned slot) noexcept {
    unsigned result=AlwaysUnverified;
    constexpr unsigned missing[]={MissingColor,MissingDepth,MissingMotion};
    for(unsigned i=0;i<3;i++){
        const auto& r=v[i];
        if(!r.found||(!r.resource&&!r.copy)){result|=missing[i];continue;}
        if(r.slot<0||static_cast<unsigned>(r.slot)!=slot)result|=SlotMismatch;
        if(r.waiting)result|=PendingExecution;
        if(!r.width||!r.height||r.width>16384||r.height>16384||
           r.left>16384||r.top>16384||r.width>16384-r.left||
           r.height>16384-r.top)result|=UnknownRectangle;
    }
    return result;
}
template<class Map,class Key,class Log>
void Snapshot(const char* provider,unsigned long long frame,unsigned slot,
              std::shared_mutex& mutex,const Map& resources,Key color,Key depth,Key motion,Key ui,Log log) noexcept {
    try {
        ResourceInfo values[4]{};
        {
            std::shared_lock<std::shared_mutex> lock(mutex,std::try_to_lock);
            if(!lock.owns_lock())return;
            values[0]=ReadResource(resources,color);values[1]=ReadResource(resources,depth);
            values[2]=ReadResource(resources,motion);values[3]=ReadResource(resources,ui);
        }
        // A single locked map snapshot is not a GPU fence, frame identity,
        // render-rectangle contract, or proof that UI is separated.
        const char* names[]={"hudless","depth","motion","ui"};
        for(unsigned i=0;i<4;i++){
            const auto& v=values[i];
            char out[512]{};
            const int n=snprintf(out,sizeof(out),
                "provider=%s stage=slot_snapshot frame=%llu slot=%u role=%s found=%u resource=%u copy=%u waiting_execution=%u resource_slot=%d validity=%u state=%u rect=%u,%u,%llux%u identity=unverified output=unchanged",
                provider,frame,slot,names[i],unsigned(v.found),unsigned(v.resource),unsigned(v.copy),unsigned(v.waiting),
                v.slot,v.validity,v.state,v.left,v.top,static_cast<unsigned long long>(v.width),v.height);
            if(n>0&&n<static_cast<int>(sizeof(out)))log(out);
        }
        char summary[256]{};
        const int n=snprintf(summary,sizeof(summary),
            "provider=%s stage=slot_blockers frame=%llu slot=%u blocker_mask=0x%03x eligible=0 output=unchanged",
            provider,frame,slot,Blockers(values,slot));
        if(n>0&&n<static_cast<int>(sizeof(summary)))log(summary);
    }catch(...){}
}
template<class Log>
void XeFG(unsigned long long frame,unsigned slot,bool depthReady,bool motionReady,
          bool hudlessReady,bool hudlessPresent,bool queuePresent,bool contextPresent,Log log) noexcept {
    char out[384]{};
    const int n=snprintf(out,sizeof(out),
        "provider=xefg stage=present_id_accepted frame=%llu slot=%u depth_ready=%u motion_ready=%u hudless_ready=%u hudless_present=%u queue_present=%u context_present=%u native_identity=unverified output=unchanged",
        frame,slot,unsigned(depthReady),unsigned(motionReady),unsigned(hudlessReady),
        unsigned(hudlessPresent),unsigned(queuePresent),unsigned(contextPresent));
    if(n>0&&n<static_cast<int>(sizeof(out)))try{log(out);}catch(...){}
}
template<class Log>
void FSRConfigure(unsigned long long frame,unsigned slot,bool depthReady,bool motionReady,
                  bool hudlessReady,bool hudlessPresent,bool queuePresent,bool contextPresent,Log log) noexcept {
    char out[384]{};
    const int n=snprintf(out,sizeof(out),
        "provider=fsrfg stage=configure_accepted frame=%llu slot=%u depth_ready=%u motion_ready=%u hudless_ready=%u hudless_present=%u queue_present=%u context_present=%u native_identity=unverified output=unchanged",
        frame,slot,unsigned(depthReady),unsigned(motionReady),unsigned(hudlessReady),
        unsigned(hudlessPresent),unsigned(queuePresent),unsigned(contextPresent));
    if(n>0&&n<static_cast<int>(sizeof(out)))try{log(out);}catch(...){}
}
template<class Log>
void FSRCallback(unsigned long long frame,unsigned generatedCount,bool reset,bool colorPresent,bool commandListPresent,Log log) noexcept {
    char out[384]{};
    const int n=snprintf(out,sizeof(out),
        "provider=fsrfg stage=generation_callback frame=%llu requested_generated=%u reset=%u color_present=%u command_list_present=%u native_identity=unverified output=unchanged",
        frame,generatedCount,unsigned(reset),unsigned(colorPresent),unsigned(commandListPresent));
    if(n>0&&n<static_cast<int>(sizeof(out)))try{log(out);}catch(...){}
}
}
