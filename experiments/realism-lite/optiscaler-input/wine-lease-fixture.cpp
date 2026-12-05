// Isolated PE fixture using the exact native lease and identity functions.
// Does not load OptiScaler, hook a game, or read any GPU resource.
#define DECKBILD_READBACK_BUILD_ID "0123456789abcdef0123456789abcdef01234567"
#include "DeckBildLiveReadback.h"
extern "C" __declspec(dllexport) BOOL WINAPI ProbeLease(char* out,UINT size){
 if(!out||size<33)return FALSE;
 std::array<char,33> run{};
 if(!DeckBildLiveReadback::freshPermit(run))return FALSE;
 std::memcpy(out,run.data(),33);
 DeckBildLiveReadback::ReportIdentity(run,[](const char* msg){
  std::printf("DeckBild Realism live identity: %s\n",msg);std::fflush(stdout);
 });
 return TRUE;
}
