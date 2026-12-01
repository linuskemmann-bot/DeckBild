// Explicit metadata-only diagnostic. No GPU work, resource retention or frame authorization.
#pragma once
#include <windows.h>
#include <atomic>
#include <cstdio>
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
