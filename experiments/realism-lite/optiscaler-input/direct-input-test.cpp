// Real official FFX SDK ABI, synthetic resource identities (never dereferenced).
#include "DeckBildGameInput.h"
#include <cassert>
#include <cstring>
int main(){
    using namespace DeckBildGameInput;
    ffxDispatchDescUpscale d{};
    d.header.type=FFX_API_DISPATCH_DESC_TYPE_UPSCALE;
    d.commandList=reinterpret_cast<decltype(d.commandList)>(1);
    d.depth.resource=reinterpret_cast<decltype(d.depth.resource)>(2);
    d.motionVectors.resource=reinterpret_cast<decltype(d.motionVectors.resource)>(3);
    d.color.resource=reinterpret_cast<decltype(d.color.resource)>(4);
    d.output.resource=reinterpret_cast<decltype(d.output.resource)>(5);
    d.depth.description.type=d.motionVectors.description.type=FFX_API_RESOURCE_TYPE_TEXTURE2D;
    d.depth.description.width=d.motionVectors.description.width=853;
    d.depth.description.height=d.motionVectors.description.height=533;
    d.renderSize.width=853;d.renderSize.height=533;d.upscaleSize.width=1280;d.upscaleSize.height=800;
    d.motionVectorScale.x=853;d.motionVectorScale.y=-533;
    Sample s{};assert(Extract(&d.header,s));assert(s.dw==853&&s.mh==533&&s.sy==-533);
    SetEnvironmentVariableA("SteamAppId","292030");SetEnvironmentVariableA("DECKBILD_REALISM_INSPECT","1");
    unsigned count=0;Observe(&d.header,Route::FfxInput,[&](const char* line){++count;assert(strstr(line,"stage=game_ffx_input route=1"));assert(strstr(line,"depth_size=853x533"));assert(strstr(line,"execution=0"));});
    Observe(&d.header,Route::FfxInput,[&](const char*){++count;});assert(count==1);
    Observe(&d.header,Route::FfxProvider,[&](const char*){++count;});assert(count==2);
    d.motionVectors.resource=d.depth.resource;assert(!Extract(&d.header,s));
    assert(!Extract(nullptr,s));
    SetEnvironmentVariableA("DECKBILD_REALISM_INSPECT","0");
    Observe(&d.header,Route::FfxExe,[&](const char*){++count;});assert(count==2);
}
