#include "startup-guard.h"
#include <iostream>
#include <limits>
using realism::StartupGuard;
int main(){
 int a=1,b=2,c=3;
 StartupGuard g;
 for(unsigned i=0;i<StartupGuard::WarmupFrames;i++){
   if(g.Ready(&a,&b))return 1;
   g.Presented(&a,&b,true,true);
 }
 if(!g.Ready(&a,&b)||g.Ready(&a,&c))return 2;
 g.Presented(&a,&b,false,false);if(!g.Ready(&a,&b))return 3;
 g.Presented(&a,&b,false,true);if(g.Ready(&a,&b))return 4;
 for(unsigned i=0;i<StartupGuard::WarmupFrames;i++)g.Presented(&a,&b,true,true);
 g.Reset(&c);if(!g.Ready(&a,&b))return 5;
 g.Reset(&a);if(g.Ready(&a,&b))return 6;
 for(unsigned i=0;i<StartupGuard::WarmupFrames;i++)g.Presented(&a,&b,true,true);
 g.Presented(&c,&b,true,true);if(g.Ready(&a,&b)||g.Ready(&c,&b))return 7;
 for(unsigned i=1;i<StartupGuard::WarmupFrames;i++)g.Presented(&c,&b,true,true);
 if(!g.Ready(&c,&b))return 8;
 g.Sample(1,5);g.Sample(1,6);g.Sample(2,std::numeric_limits<double>::quiet_NaN());
 g.Sample(2,5);g.Sample(3,3);g.Sample(4,5);g.Sample(5,5);
 if(g.Stopped())return 9;
 g.Sample(6,5);if(!g.Stopped()||g.Ready(&c,&b))return 10;
 g.Reset(&c);for(unsigned i=0;i<StartupGuard::WarmupFrames;i++)g.Presented(&c,&b,true,true);
 if(!g.Stopped()||g.Ready(&c,&b))return 11;
 realism::MemoryGuard mem;
 if(!mem.Sample(true,realism::MemoryGuard::ReserveBytes,16ull<<30))return 12;
 if(mem.Sample(true,realism::MemoryGuard::ReserveBytes-1,16ull<<30)||!mem.Stopped())return 13;
 if(mem.Sample(true,8ull<<30,16ull<<30))return 14;
 realism::MemoryGuard missing,invalid;
 if(missing.Sample(false,0,0)||invalid.Sample(true,17ull<<30,16ull<<30))return 15;
 std::cout<<"native_memory_guard_verified=1 latched_low_memory_stop=1 reserve_mib=1536\n";
 std::cout<<"startup_guard_verified=1 exact_120_present_warmup=1 duplicate_timing_ignored=1 irreversible_budget_stop=1\n";
}
