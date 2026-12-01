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
    if(log.size()!=4||log[0].find("waiting_execution=1")==std::string::npos||
       log[0].find("resource_slot=3")==std::string::npos||log[0].find("rect=4,8,1280x720")==std::string::npos||
       log[1].find("copy=1")==std::string::npos||log[2].find("found=0")==std::string::npos)
        throw std::runtime_error("FG snapshot mismatch");
    for(auto& line:log)if(line.find("identity=unverified output=unchanged")==std::string::npos)
        throw std::runtime_error("FG snapshot claimed authorization");
    puts("fg_metadata_snapshot_verified=1");
}
