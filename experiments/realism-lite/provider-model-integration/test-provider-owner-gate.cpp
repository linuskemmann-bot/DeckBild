#include "provider-owner-gate.h"
#include <cassert>
#include <cstdio>
using namespace deckbild::provider314;
int main(){
 int f,q,l,other;OwnerLease a{};a.fence=&f;a.queue=&q;a.list=&l;a.target=1;
 unsigned n=0;OwnerGate g{};
 assert(g.CanDestroy(0)&&!g.CanRecord(&l,0));++n;
 assert(g.Arm(a,0)&&g.CanRecord(&l,0)&&!g.CanDestroy(0));++n;
 assert(!g.Arm(a,0)&&!g.CanRecord(&other,0)&&!g.CanRecord(&l,1));++n;
 assert(g.Finish(true)&&!g.Finish(true)&&!g.CanRecord(&l,0));++n;
 auto b=a;b.target=2;
 assert(!g.Arm(b,0)&&!g.CanDestroy(0));++n;
 auto wrong=b;wrong.fence=&other;assert(!g.Arm(wrong,1));++n;
 wrong=b;wrong.queue=&other;assert(!g.Arm(wrong,1));++n;
 wrong=b;wrong.list=&other;assert(!g.Arm(wrong,1));++n;
 assert(!g.Arm(b,2)&&!g.CanDestroy(2)&&!g.CanDestroy(OwnerGate::Removed));++n;
 assert(g.CanDestroy(1)&&g.Arm(b,1)&&g.Finish(false));++n;
 assert(!g.Arm(b,1)&&!g.CanRecord(&l,1)&&!g.CanDestroy(1));++n;
 assert(!g.Discard(b,2)&&!g.Discard(wrong,1)&&!g.Discard(a,1));++n;
 assert(g.Discard(b,1)&&g.CanDestroy(1)&&!g.Arm(b,1));++n;
 OwnerGate h{};wrong=a;wrong.version=2;assert(!h.Arm(wrong,0));++n;
 wrong=a;wrong.bytes=0;assert(!h.Arm(wrong,0));++n;
 wrong=a;wrong.list=nullptr;assert(!h.Arm(wrong,0));++n;
 wrong=a;wrong.target=OwnerGate::Removed;assert(!h.Arm(wrong,OwnerGate::Removed-1));++n;
 assert(h.Arm(a,0)&&h.Discard(a,0)&&h.CanDestroy(0));++n;
 OwnerGate loop{};for(unsigned i=0;i<20;++i){a.target=i+1;assert(loop.Arm(a,i)&&loop.CanRecord(&l,i)&&loop.Finish(true)&&!loop.CanDestroy(i)&&loop.CanDestroy(i+1));}++n;
 std::printf("V2_PROVIDER_OWNER_GATE_PASS %u cases cpu_only=1 runtime_approved=0\n",n);
}
