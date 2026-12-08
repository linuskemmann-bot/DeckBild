// Compiled into the isolated REVIEW DLL only by instrument-alpha-review.py.
// Caller owns the fixed two-table renderer and all resources until retirement.
// No real game call site invokes this export.
#include "alpha-native-review-abi.h"
#include <new>
namespace {
using namespace realism::runway;
struct ReviewSession {
 AlphaSession alpha;
 ComPtr<ID3D12Device> device;
 ffxContext context;
 DWORD thread;
 bool started=false,combinedRead=false;
 ReviewSession(ID3D12Device* d,ffxContext c):alpha(d,c),device(d),context(c),thread(GetCurrentThreadId()){}
};
// One controlled process, one session, one recording thread; never accept an
// arbitrary caller pointer as an internal object. No restart while busy.
ReviewSession* reviewSession=nullptr;
}
extern "C" __declspec(dllexport) UINT WINAPI DeckBildAlphaReviewV1(alpha_review::Packet* p) noexcept {
 using namespace alpha_review;
 if(!p||p->size!=sizeof(Packet))return 0;
 try{
    if(p->op==Open){
       if(reviewSession||p->session||!p->device||!p->context||!*p->context)return 0;
       if(!FfxApiProxy::AlphaReviewProviderVerified(p->context))return 0;
       reviewSession=new ReviewSession(p->device,*p->context);
       reviewSession->alpha.Enable(p->enable==1);p->session=reviewSession;return 1;
    }
    auto* s=reviewSession;
    if(!s||p->session!=s||s->thread!=GetCurrentThreadId())return 0;
    auto& a=s->alpha;
    if(p->op==Dispose){
       if(a.Busy())return 0;
       delete s;reviewSession=nullptr;p->session=nullptr;return 1;
    }
    // Only the independent renderer can request this additional fixture contract.
    // Existing caller ABI is unchanged. No game call site uses this export.
    if(p->op==FixtureCombinedRead){
       if(s->started||s->combinedRead||a.Busy()||!p->context||*p->context!=s->context)return 0;
       s->combinedRead=true;return 1;
    }
    if(p->op==Dispatch){
       if(!p->context||*p->context!=s->context||!p->frame||!p->list||
          p->frame->commandList!=p->list||p->frame->output.resource!=p->srv||
          p->width!=1280||p->height!=800||!p->uav||!p->srv||!p->heap)return 0;
       s->started=true;
       HostRestore restore;
       const HostRestore::Param layout[]={{HostRestore::Kind::Table,0,D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV,1},
          {HostRestore::Kind::Table,0,D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV,1},{HostRestore::Kind::Constants,2}};
       ID3D12DescriptorHeap* heaps[]={p->heap};UINT dims[]={p->width,p->height};
       if(!restore.Begin(s->device.Get(),p->list,p->generation)||!restore.Pipeline(p->generation,p->pipeline)||
          !restore.Heaps(p->generation,1,heaps)||!restore.Signature(p->generation,true,p->compute,layout,3)||
          !restore.Signature(p->generation,false,p->graphics,nullptr,0)||
          !restore.Address(p->generation,true,0,HostRestore::Kind::Table,p->srvHandle)||
          !restore.Address(p->generation,true,1,HostRestore::Kind::Table,p->uavHandle)||
          !restore.Constants(p->generation,true,2,0,2,dims)||!restore.Seal(p->generation,true))return 0;
       std::vector<ComPtr<IUnknown>> deps;
       for(auto* r:{p->srv,p->uav}){ComPtr<IUnknown> ref=r;deps.push_back(ref);}
       ComPtr<ID3D12Resource> srv=p->srv,uav=p->uav;
       std::vector<HostRestore::TableLifetime> tables{{p->heap,p->srvHandle,1,true,{srv}},{p->heap,p->uavHandle,1,true,{uav}}};
       const std::vector<HostRestore::BufferLifetime> buffers;
       AlphaFrame permit{};permit.restore=&restore;permit.dependencies=&deps;permit.tableLifetimes=&tables;permit.bufferLifetimes=&buffers;
       // These statements are the independent fixture's explicit, fixed
       // owner contract; they must never be copied into an actual game hook.
       permit.evidence={true,true,true,true,true,true,true,true,false,true};
       permit.generation=p->generation;permit.frame=p->nativeFrame;permit.flags=41;
       permit.exactPlaneStates=permit.serializedOwner=permit.providerVerified=permit.profileVerified=true;
       permit.ownerCombinedRead=s->combinedRead;
       permit.explicitProbe=p->probe==1;permit.loadTrusted=p->loadKnown==1;
       permit.gpuPercent=p->gpuPercent;permit.loadFrame=p->loadFrame;
       AlphaDecision decision{};
       DeckBildAlphaProvider::OwnerCall owner{a,permit,&decision};
       p->result=FfxApiProxy::D3D12_DispatchWithOwner(p->context,&p->frame->header,&owner);
       p->recorded=decision.recorded;p->restored=decision.restored;p->fault=decision.fault;
       switch(decision.route){
          case AlphaRoute::BypassDisabled:p->route=RouteDisabled;break;
          case AlphaRoute::BypassBudget:p->route=RouteBudget;break;
          case AlphaRoute::Neural:p->route=RouteNeural;break;
          default:p->route=RouteOther;break;
       }
       p->busy=a.Busy();
       return 1;
    }
    bool ok=false;
    switch(p->op){
       case Closed:ok=a.Close(p->list,p->status);break;
       case Executed:ok=a.AfterExecute(p->queue,p->count,p->batch);break;
       case Reset:ok=a.Reset(p->list,p->status);break;
       case Retire:ok=a.Retire();break;
       default:return 0;
    }
    const auto cost=a.LastCost();p->costValid=cost.valid;p->costFrame=cost.frame;p->costMs=cost.Milliseconds();
    p->busy=a.Busy();p->fault=a.Faulted();return ok?1u:0u;
 }catch(...){return 0;}
}
