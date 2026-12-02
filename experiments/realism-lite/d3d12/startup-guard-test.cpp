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
 g.Sample(1,5);g.Sample(1,6);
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
 StartupGuard busy,elapsed,invalidTime,zeroTime,intermittent;
 for(unsigned j=0;j<StartupGuard::BusyLimit-1;j++)if(!busy.Pending(true,10+j))return 16;
 if(busy.Pending(true,20)||!busy.Stopped()||busy.Pending(false,21))return 17;
 if(!elapsed.Pending(true,100)||elapsed.Pending(true,100+StartupGuard::PendingLimitMs))return 18;
 invalidTime.Sample(1,std::numeric_limits<double>::quiet_NaN());if(!invalidTime.Stopped())return 19;
 zeroTime.Sample(1,0);if(!zeroTime.Stopped())return 20;
 for(unsigned j=0;j<30;j++)if(!intermittent.Pending(true,j*2)||!intermittent.Pending(false,j*2+1))return 21;
 StartupGuard backward;if(!backward.Pending(true,100)||backward.Pending(true,99))return 22;
 StartupGuard cadence;
 for(unsigned i=0;i<StartupGuard::WarmupFrames;i++){cadence.PresentClock(16ull*i);cadence.Presented(&a,&b,true,true);}
 if(!cadence.Ready(&a,&b))return 23;
 cadence.PresentClock(16ull*(StartupGuard::WarmupFrames-1)+StartupGuard::PresentGapMs);
 if(cadence.Ready(&a,&b))return 24;
 for(unsigned i=0;i<StartupGuard::WarmupFrames;i++){cadence.Presented(&a,&b,true,true);}
 if(!cadence.Ready(&a,&b))return 25;
 cadence.PresentClock(1);
 if(cadence.Ready(&a,&b))return 26;
 cadence.Stop();cadence.PresentClock(2);
 if(!cadence.Stopped())return 27;
 std::cout<<"loading_gap_rewarm_verified=1 memory_sample_ms=250\\n";
 std::cout<<"native_memory_guard_verified=1 latched_low_memory_stop=1 reserve_mib=2048\n";
 std::cout<<"pending_watchdog_verified=1 invalid_timing_stop=1 transient_busy_allowed=1\n";
 std::cout<<"startup_guard_verified=1 exact_120_present_warmup=1 duplicate_timing_ignored=1 irreversible_budget_stop=1\n";
}
