"""Instrument the already device-measured fused native review DLL.

Preserve Packet and DeckBildAlphaReviewV1 ABI. A separate review-only export
returns seven timestamp intervals only for the most recently retired frame.
No extra game hook, admission permit, raw image or public release path.
"""
from pathlib import Path
import subprocess,sys
here=Path(__file__).resolve().parent
root=here.parent/"d3d12"
fixture=root/"alpha-device-format-fixture.cpp"
original=fixture.read_bytes()
try:
    subprocess.run([sys.executable,str(root/"prepare-v11-stage-timing-review.py"),str(root)],check=True)
finally:
    # The independent caller must be generated from the uninstrumented fixture.
    fixture.write_bytes(original)
p=here/"alpha-native-review-abi.h"
s=p.read_text()
a="using Call=UINT (WINAPI*)(Packet*);"
assert s.count(a)==1
p.write_text(s.replace(a,a+'''
// Optional separate review-only export. The original Packet is unchanged.
// Values are scalar ticks, not externally supplied cost/load evidence.
struct TimingPacket {
 UINT size=sizeof(TimingPacket);
 void* session=nullptr;
 ffxContext context=nullptr;
 UINT64 frame=0,generation=0;
 UINT64 totalTicks=0,frequency=0,stageTicks[7]{};
};
using TimingCall=UINT (WINAPI*)(TimingPacket*);
'''))
p=here/"alpha-native-review-implementation.inc"
s=p.read_text()
def once(a,b):
    global s
    if s.count(a)!=1:raise ValueError("unexpected review anchor "+a[:80])
    s=s.replace(a,b)
once(" DWORD thread;"," DWORD thread;\n bool timingAvailable=false;")
once("    if(p->op==Dispatch){","    if(p->op==Dispatch){\n       s->timingAvailable=false;")
once("    const auto cost=a.LastCost();p->costValid=cost.valid;",
     "    const auto cost=a.LastCost();\n    if(p->op==Retire)s->timingAvailable=ok&&cost.valid&&!a.Busy()&&!a.Faulted();\n    p->costValid=cost.valid;")
s+=r'''
extern "C" __declspec(dllexport) UINT WINAPI DeckBildAlphaTimingReviewV1(alpha_review::TimingPacket* p) noexcept {
 using namespace alpha_review;
 if(!p||p->size!=sizeof(TimingPacket))return 0;
 p->totalTicks=0;p->frequency=0;
 for(auto& t:p->stageTicks)t=0;
 auto* s=reviewSession;
 if(!s||p->session!=s||p->context!=s->context||s->thread!=GetCurrentThreadId()||
    !s->timingAvailable||s->alpha.Busy()||s->alpha.Faulted())return 0;
 const auto c=s->alpha.LastCost();
 if(!c.valid||!c.frequency||!c.ticks||p->frame!=c.frame||p->generation!=c.generation)return 0;
 UINT64 remaining=c.ticks;
 for(auto t:c.stageTicks){if(t>remaining)return 0;remaining-=t;}
 if(remaining)return 0;
 p->totalTicks=c.ticks;p->frequency=c.frequency;
 for(UINT i=0;i<7;i++)p->stageTicks[i]=c.stageTicks[i];
 return 1;
}
'''
p.write_text(s)
print("NATIVE_STAGE_TIMING_EXPORT_READY: separate scalar ABI, current retired frame only, original budget and game routes unchanged")
