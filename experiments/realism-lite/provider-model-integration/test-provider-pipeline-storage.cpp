#include "provider-pipeline-storage.h"
#include <array>
#include <cassert>
#include <cstdio>
using namespace deckbild::provider314;
// CPU stand-ins only; no FSR/D3D12 execution or SDK size assertion.
struct Pipeline {unsigned handle=0;};
struct Backend {
    int fail=-1;bool partial=false;
    unsigned created=0,destroyed=0,calls=0;
    std::array<unsigned,3> order{};
    bool Create(unsigned i,Pipeline& p){
        ++calls;
        if(int(i)==fail&&!partial)return false;
        p.handle=i+1;++created;
        return int(i)!=fail;
    }
    void Destroy(Pipeline& p){if(p.handle){assert(destroyed<3);order[destroyed++]=p.handle;p.handle=0;}}
};
int main(){
    unsigned cases=0;
    auto init=[](Pipeline*& p,Backend& b){return CreateModelPipelines(p,[&](auto i,auto& s){return b.Create(i,s);},[&](auto& s){b.Destroy(s);});};
    auto end=[](Pipeline*& p,Backend& b){DestroyModelPipelines(p,[&](auto& s){b.Destroy(s);});};
    {Pipeline* p=nullptr;Backend b;assert(init(p,b)&&p&&b.created==3&&b.destroyed==0);++cases;
     auto* old=p;assert(!init(p,b)&&p==old&&b.calls==3);++cases;
     end(p,b);assert(!p&&b.destroyed==3&&b.order[0]==3&&b.order[1]==2&&b.order[2]==1);++cases;
     end(p,b);assert(!p&&b.destroyed==3);++cases;}
    for(int fail=0;fail<3;++fail)for(bool partial:{false,true}){
        Pipeline* p=nullptr;Backend b;b.fail=fail;b.partial=partial;
        assert(!init(p,b)&&!p&&b.calls==unsigned(fail+1)&&b.created==b.destroyed);
        for(unsigned j=0;j<b.destroyed;++j)assert(b.order[j]==b.created-j);
        end(p,b);assert(!p&&b.created==b.destroyed);++cases;
    }
    {Pipeline *a=nullptr,*b=nullptr;Backend x,y;assert(init(a,x)&&init(b,y)&&a!=b);end(a,x);assert(!a&&b&&y.destroyed==0);end(b,y);assert(!b&&y.destroyed==3);++cases;}
    std::printf("V2_PROVIDER_PIPELINE_STORAGE_PASS %u cases cpu_only=1 runtime_approved=0\n",cases);
}
