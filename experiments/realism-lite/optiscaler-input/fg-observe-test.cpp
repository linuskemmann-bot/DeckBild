#include "RealismFGObserve.h"
#include <unordered_map>
#include <string>
#include <vector>
#include <stdexcept>
struct TestResource {
    void* resource=nullptr;void* copy=nullptr;bool waitingExecution=false;
    int frameIndex=-1;unsigned validity=0,state=0,left=0,top=0,height=0;
    uint64_t width=0;
};
int main(){
    std::unordered_map<int,TestResource> resources;
    int marker=0;
    resources[1]={&marker,nullptr,true,3,2,128,4,8,720,1280};
    resources[2]={nullptr,&marker,false,3,1,32,0,0,360,640};
    std::shared_mutex mutex;
    std::vector<std::string> log;
    RealismFGObserve::Snapshot("xefg",42,3,mutex,resources,1,2,3,4,[&](const char* s){log.emplace_back(s);});
    if(log.size()!=5||log[0].find("waiting_execution=1")==std::string::npos||
       log[0].find("resource_slot=3")==std::string::npos||log[0].find("rect=4,8,1280x720")==std::string::npos||
       log[1].find("copy=1")==std::string::npos||log[2].find("found=0")==std::string::npos)
        throw std::runtime_error("FG snapshot mismatch");
    for(unsigned i=0;i<4;i++)if(log[i].find("identity=unverified output=unchanged")==std::string::npos)
        throw std::runtime_error("FG snapshot claimed authorization");
    if(log[4].find("eligible=0 output=unchanged")==std::string::npos||
       log[4].find("blocker_mask=0x")==std::string::npos)
        throw std::runtime_error("FG blocker summary missing");
    using namespace RealismFGObserve;
    ResourceInfo v[4]{};
    auto require=[](bool x){if(!x)throw std::runtime_error("FG blocker invariant");};
    require(Blockers(v,3)==(AlwaysUnverified|MissingColor|MissingDepth|MissingMotion));
    for(unsigned i=0;i<3;i++)v[i]={true,true,false,false,3,1,128,0,0,720,1280};
    v[1].width=640;v[1].height=360; // different render/output resolutions are not a blocker by themselves
    require(Blockers(v,3)==AlwaysUnverified);
    v[3]=v[0];require(Blockers(v,3)==AlwaysUnverified); // UI presence alone proves nothing
    v[0].slot=2;v[1].waiting=true;v[2].left=16384;
    require(Blockers(v,3)==(AlwaysUnverified|SlotMismatch|PendingExecution|UnknownRectangle));
    v[0].slot=3;v[1].waiting=false;v[2].left=0;v[2].width=0;
    require(Blockers(v,3)==(AlwaysUnverified|UnknownRectangle));
    v[2].width=1280;v[2].resource=false;v[2].copy=true;
    require(Blockers(v,3)==AlwaysUnverified);
    v[2].copy=false;require(Blockers(v,3)==(AlwaysUnverified|MissingMotion));
    puts("fg_metadata_snapshot_verified=1");
}
