#include "provider-queue-append.h"
#include <array>
#include <cassert>
#include <cstdio>
#include <limits>
using namespace deckbild::provider314;
// Stand-in jobs. Actual SDK types are checked by the Windows integration build.
struct Job {unsigned id;const unsigned* constants;};
int main(){
    unsigned cases=0;
    unsigned constants[9]={};
    std::array<Job,2> history{{{101,nullptr},{102,nullptr}}};
    std::array<Job,9> model{};
    for(unsigned i=0;i<model.size();++i)model[i]={201+i,&constants[i]};
    std::array<Job,256> queue{};
    auto init=[&]{for(auto& x:queue)x={77,nullptr};};
    auto check=[&](unsigned used){
        for(unsigned i=0;i<used;++i)assert(queue[i].id==77);
        assert(queue[used].id==101&&queue[used+1].id==102);
        for(unsigned i=0;i<9;++i)assert(queue[used+2+i].id==201+i&&queue[used+2+i].constants==&constants[i]);
        for(unsigned i=used+11;i<queue.size();++i)assert(queue[i].id==77);
    };
    for(unsigned initial:{0u,37u,236u}){
        init();unsigned used=initial;
        assert(AppendV11Jobs(queue.data(),used,256,history.data(),model.data(),9));
        assert(used==initial+11);check(initial);++cases;
    }
    auto reject=[&](unsigned initial,unsigned cap,const Job* h,const Job* m,unsigned n,Job* q){
        init();auto before=queue;unsigned used=initial;
        assert(!AppendV11Jobs<Job>(q,used,cap,h,m,n));
        assert(used==initial&&std::memcmp(queue.data(),before.data(),sizeof(queue))==0);++cases;
    };
    reject(237,256,history.data(),model.data(),9,queue.data());
    reject(257,256,history.data(),model.data(),9,queue.data());
    reject(0,19,history.data(),model.data(),9,queue.data());
    reject(0,256,history.data(),model.data(),8,queue.data());
    reject(0,256,history.data(),model.data(),10,queue.data());
    reject(0,256,nullptr,model.data(),9,queue.data());
    reject(0,256,history.data(),nullptr,9,queue.data());
    reject(0,256,history.data(),model.data(),9,nullptr);
    reject(std::numeric_limits<unsigned>::max(),256,history.data(),model.data(),9,queue.data());
    assert(QueueFits(232,256,NativeDispatchMax,0));++cases;
    assert(!QueueFits(233,256,NativeDispatchMax,0));++cases;
    assert(!QueueFits(0,256,std::numeric_limits<unsigned>::max(),9));++cases;
    std::printf("V2_PROVIDER_QUEUE_APPEND_PASS %u cases cpu_only=1 runtime_approved=0\n",cases);
}
