// Owned synthetic renderer exercising the real trained recorder and official FSR.
// Uses the device-reported format/extent, not Witcher image contents or game ownership.
#define main deckbild_legacy_fixture_main
#include "runway-ffx-fixture.cpp"
#undef main
#include <filesystem>
#include <limits>
#include <cstdlib>
#include "runway-fsr-provider.h"
#include "runway-alpha-session.h"
using namespace realism::runway;
static Res motionTexture(Fixture& t,UINT w,UINT h,bool reset){
 D3D12_RESOURCE_DESC desc{};desc.Dimension=D3D12_RESOURCE_DIMENSION_TEXTURE2D;desc.Width=w;desc.Height=h;
 desc.DepthOrArraySize=1;desc.MipLevels=1;desc.Format=DXGI_FORMAT_R16G16_FLOAT;desc.SampleDesc.Count=1;
 desc.Flags=D3D12_RESOURCE_FLAGS(37);
 auto r=t.resource(desc,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_COPY_DEST);
 req(UINT(r->GetDesc().Flags)==37,"actual motion flags");
 D3D12_PLACED_SUBRESOURCE_FOOTPRINT fp{};UINT rows=0;UINT64 rowBytes=0,total=0;
 t.d->GetCopyableFootprints(&desc,0,1,0,&fp,&rows,&rowBytes,&total);
 req(rows==h&&rowBytes==UINT64(w)*4,"motion footprint");
 auto up=t.buffer(total,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
 void* p=nullptr;D3D12_RANGE no{0,0};check(up->Map(0,&no,&p));
 for(UINT y=0;y<h;y++)for(UINT x=0;x<w;x++){
   const uint16_t pair[]={uint16_t(reset?0:0x1c00),uint16_t(reset?0:0xa000)};
   std::memcpy(static_cast<char*>(p)+fp.Offset+UINT64(y)*fp.Footprint.RowPitch+4*x,pair,4);
 }
 up->Unmap(0,nullptr);D3D12_TEXTURE_COPY_LOCATION a{},b{};
 a.pResource=r.Get();a.Type=D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;b.pResource=up.Get();b.Type=D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;b.PlacedFootprint=fp;
 t.l->CopyTextureRegion(&a,0,0,0,&b,nullptr);
 t.transition(r,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);t.keep.push_back(up);
 return r;
}
static Res planarDepth(Fixture& t,UINT w,UINT h,UINT frame,ComPtr<ID3D12DescriptorHeap>& heap){
 D3D12_RESOURCE_DESC d{};d.Dimension=D3D12_RESOURCE_DIMENSION_TEXTURE2D;d.Width=w;d.Height=h;
 d.DepthOrArraySize=1;d.MipLevels=1;d.Format=DXGI_FORMAT_R32G8X24_TYPELESS;d.SampleDesc.Count=1;d.Flags=D3D12_RESOURCE_FLAG_ALLOW_DEPTH_STENCIL;
 auto z=t.resource(d,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_DEPTH_WRITE);
 D3D12_DESCRIPTOR_HEAP_DESC hd{};hd.Type=D3D12_DESCRIPTOR_HEAP_TYPE_DSV;hd.NumDescriptors=1;
 check(t.d->CreateDescriptorHeap(&hd,IID_PPV_ARGS(&heap)));
 D3D12_DEPTH_STENCIL_VIEW_DESC v{};v.Format=DXGI_FORMAT_D32_FLOAT_S8X24_UINT;v.ViewDimension=D3D12_DSV_DIMENSION_TEXTURE2D;
 auto handle=heap->GetCPUDescriptorHandleForHeapStart();t.d->CreateDepthStencilView(z.Get(),&v,handle);
 t.l->ClearDepthStencilView(handle,D3D12_CLEAR_FLAG_DEPTH|D3D12_CLEAR_FLAG_STENCIL,.125f,UINT8(17+frame),0,nullptr);
 D3D12_RECT right{LONG(w/2),0,LONG(w),LONG(h)};
 t.l->ClearDepthStencilView(handle,D3D12_CLEAR_FLAG_DEPTH|D3D12_CLEAR_FLAG_STENCIL,.25f,UINT8(93+frame),1,&right);
 // Test owner explicitly establishes both planes; recorder copies plane 0 only.
 t.transition(z,D3D12_RESOURCE_STATE_DEPTH_WRITE,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
 return z;
}
template<unsigned Limit> int run(int argc,char** argv){try{
 req(argc==8,"usage: alpha loader prefix renderW renderH outputW outputH bypass|off|on|guard|limit|zero");
 const auto dll=std::filesystem::u8path(argv[1]);req(dll.is_absolute(),"absolute pinned SDK loader");
 const std::string prefix=argv[2],mode=argv[7];req(mode=="bypass"||mode=="off"||mode=="on"||mode=="guard"||mode=="limit"||mode=="zero","mode");
 const char* ownerEnv=std::getenv("DECKBILD_FIXTURE_READ_STATES");
 const std::string stateMode=ownerEnv?ownerEnv:"legacy";
 req(stateMode=="legacy"||stateMode=="combined"||stateMode=="mixed","fixture read states");
 const UINT W=std::stoul(argv[3]),H=std::stoul(argv[4]),OW=std::stoul(argv[5]),OH=std::stoul(argv[6]);
 RenderPlan plan{};req(PlanRender(W,H,plan)&&PlanOutput(plan,OW,OH),"device extent");
 req(SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_DEFAULT_DIRS)!=0,"loader policy");
 auto cookie=AddDllDirectory(dll.parent_path().c_str());req(cookie!=nullptr,"SDK directory");
 Fixture t;Provider provider(dll.c_str());req(provider.select(t.d.Get()),"FSR3.1.6 unavailable");
 auto ctx=provider.create(t.d.Get(),W,H,OW,OH);
 BasicAlphaSession<Limit> session(t.d.Get(),ctx);session.Enable(mode!="bypass");
 auto consumer=t.pipe(L"runway-texture-read.hlsl",1,1,2);
 UINT64 frequency=0;check(t.q->GetTimestampFrequency(&frequency));req(frequency!=0,"timestamp frequency");
 D3D12_QUERY_HEAP_DESC qd{};qd.Type=D3D12_QUERY_HEAP_TYPE_TIMESTAMP;qd.Count=3;
 ComPtr<ID3D12QueryHeap> queries;check(t.d->CreateQueryHeap(&qd,IID_PPV_ARGS(&queries)));
 auto timeRB=t.buffer(24,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
 for(UINT frame=0;frame<3;frame++){
   const bool active=mode=="off"||mode=="on"||mode=="zero"||(mode=="limit"&&frame==0);
   const bool reset=frame==0||frame==2;const UINT64 gen=frame+1;
   std::vector<float> rgba(size_t(W)*H*4);
   for(UINT y=0;y<H;y++)for(UINT x=0;x<W;x++){
     auto p=(size_t(y)*W+x)*4;auto stripe=((x+frame*3)/16+y/32)%16;
     rgba[p]=.125f+stripe/64.f;rgba[p+1]=.1875f+((x/32+y/16)%8)/32.f;
     rgba[p+2]=.0625f+((x/16+y/32)%8)/64.f;rgba[p+3]=1.f;
     if(y<8)rgba[p]=rgba[p+1]=rgba[p+2]=0;
     if(y>=8&&y<16)rgba[p]=rgba[p+1]=rgba[p+2]=4;
   }
   auto color=t.tex(W,H,DXGI_FORMAT_R16G16B16A16_FLOAT,rgba,4);
   ComPtr<ID3D12DescriptorHeap> dsv;auto depth=planarDepth(t,W,H,frame,dsv),motion=motionTexture(t,W,H,reset);
   auto od=color->GetDesc();od.Width=OW;od.Height=OH;od.Flags=D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS;
   auto output=t.resource(od,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
   // Actual owner records the state transitions before the FFX call.
   // Legacy fixture leaves the original resource states unchanged.
   const auto state=[&](UINT channel)->uint32_t{
      return (stateMode=="combined"||(stateMode=="mixed"&&channel==frame))?
        FFX_API_RESOURCE_STATE_PIXEL_COMPUTE_READ:FFX_API_RESOURCE_STATE_COMPUTE_READ;
   };
   const auto cs=state(0),zs=state(1),ms=state(2);
   const uint32_t os=stateMode=="combined"||(stateMode=="mixed"&&frame==1)?
      FFX_API_RESOURCE_STATE_PIXEL_COMPUTE_READ:FFX_API_RESOURCE_STATE_UNORDERED_ACCESS;
   if(cs==FFX_API_RESOURCE_STATE_PIXEL_COMPUTE_READ)t.transition(color,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,NativeModelReadState(cs));
   if(zs==FFX_API_RESOURCE_STATE_PIXEL_COMPUTE_READ)t.transition(depth,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,NativeModelReadState(zs));
   if(ms==FFX_API_RESOURCE_STATE_PIXEL_COMPUTE_READ)t.transition(motion,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,NativeModelReadState(ms));
   if(os==FFX_API_RESOURCE_STATE_PIXEL_COMPUTE_READ)t.transition(output,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,NativeModelReadState(os));
   const UINT64 bytes=UINT64(OW)*OH*16;
   auto dst=t.buffer(bytes,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
   auto rb=t.buffer(bytes,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
   t.srvTex(output,19);t.uav(dst,20);UINT dims[]={OW,OH};
   ffxDispatchDescUpscale current{};current.header.type=FFX_API_DISPATCH_DESC_TYPE_UPSCALE;
   current.commandList=t.l.Get();current.color=ffxApiGetResourceDX12(color.Get(),cs);
   current.depth=ffxApiGetResourceDX12(depth.Get(),zs);current.motionVectors=ffxApiGetResourceDX12(motion.Get(),ms);
   current.output=ffxApiGetResourceDX12(output.Get(),os);
   current.renderSize={W,H};current.upscaleSize={OW,OH};current.motionVectorScale={float(W),float(H)};
   // Include a genuinely changing raster jitter; all modes receive identical
   // inputs. The retired raw-history sampler must use previous minus current.
   current.jitterOffset=frame==1?FfxApiFloatCoords2D{-.25f,.125f}:FfxApiFloatCoords2D{.25f,-.375f};
   current.preExposure=1;current.frameTimeDelta=16.667f;current.reset=reset;
   current.cameraNear=.2f;current.cameraFar=6500.f;current.cameraFovAngleVertical=1.1693693f;
   // Exercise the exact SDK zero default, not an inferred physical game scale.
   current.viewSpaceToMetersFactor=mode=="zero"?0.f:1.f;
   const UINT flags=FFX_UPSCALE_ENABLE_HIGH_DYNAMIC_RANGE|FFX_UPSCALE_ENABLE_DEPTH_INVERTED|FFX_UPSCALE_ENABLE_AUTO_EXPOSURE;
   req(flags==41,"observed context flags");
   // Independent pixel-coordinate oracle: a static point shifts by +jitter
   // in the jittered raster; previous-current is its raw-history offset.
   auto previous=current;previous.jitterOffset={.25f,-.375f};
   float mx=0,my=0,jx=0,jy=0;
   req(Fsr316RawHistoryMotion(current,previous,flags,flags,mx,my,jx,jy)&&mx==float(W)&&my==float(H),"SDK signed scales");
   req(jx==(frame==1?.5f:0.f)&&jy==(frame==1?-.5f:0.f),"raw raster jitter oracle");
   auto signedMotion=current;signedMotion.motionVectorScale.y=-float(H);
   req(Fsr316RawHistoryMotion(signedMotion,previous,flags,flags,mx,my,jx,jy)&&my==-float(H),"preserve negative SDK scale");
   req(!Fsr316RawHistoryMotion(current,previous,flags|4,flags,mx,my,jx,jy),"jittered motion flags denied");
   auto invalidJitter=current;invalidJitter.jitterOffset.x=.75f;
   req(!Fsr316RawHistoryMotion(invalidJitter,previous,flags,flags,mx,my,jx,jy),"out-of-contract jitter denied");
   req(color->GetDesc().Format==10&&depth->GetDesc().Format==19&&motion->GetDesc().Format==34&&output->GetDesc().Format==10,"native formats");
   // Known fixture bindings and lifetimes, not assumed game evidence.
   t.bind(consumer,19,20);t.l->SetComputeRoot32BitConstants(2,2,dims,0);
   D3D12_ROOT_SIGNATURE_DESC empty{};ComPtr<ID3DBlob> sig,err;
   check(D3D12SerializeRootSignature(&empty,D3D_ROOT_SIGNATURE_VERSION_1,&sig,&err));
   ComPtr<ID3D12RootSignature> graphics;check(t.d->CreateRootSignature(0,sig->GetBufferPointer(),sig->GetBufferSize(),IID_PPV_ARGS(&graphics)));
   t.l->SetGraphicsRootSignature(graphics.Get());
   HostRestore restored,unsealed;
   HostRestore::Param layout[]={{HostRestore::Kind::Table,0,D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV,1},{HostRestore::Kind::Table,0,D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV,1},{HostRestore::Kind::Constants,2}};
   ID3D12DescriptorHeap* heaps[]={t.heap.Get()};
   req(restored.Begin(t.d.Get(),t.l.Get(),gen)&&restored.Pipeline(gen,consumer.ps.Get())&&restored.Heaps(gen,1,heaps),"restore setup");
   req(restored.Signature(gen,true,consumer.root.Get(),layout,3)&&restored.Signature(gen,false,graphics.Get(),nullptr,0),"restore signatures");
   req(restored.Address(gen,true,0,HostRestore::Kind::Table,t.gpu(19).ptr)&&restored.Address(gen,true,1,HostRestore::Kind::Table,t.gpu(20).ptr),"restore tables");
   req(restored.Constants(gen,true,2,0,2,dims)&&restored.Seal(gen,true),"restore seal");
   std::vector<ComPtr<IUnknown>> deps;
   for(auto* r:{output.Get(),dst.Get(),rb.Get()}){ComPtr<IUnknown> p=r;deps.push_back(p);}
   std::vector<HostRestore::TableLifetime> tables{
      {t.heap.Get(),t.gpu(19).ptr,1,true,{output}},
      {t.heap.Get(),t.gpu(20).ptr,1,true,{dst}}
   };
   const std::vector<HostRestore::BufferLifetime> buffers;
   req(restored.VerifyAlphaLifetime(t.l.Get(),gen,tables,buffers,deps),"exact owner table/resource lifetime");
   AlphaFrame permit{};permit.restore=&restored;permit.dependencies=&deps;permit.tableLifetimes=&tables;permit.bufferLifetimes=&buffers;
   permit.evidence={true,true,true,true,true,true,true,true,false,true};
   permit.generation=gen;permit.frame=frame;permit.flags=flags;
   permit.exactPlaneStates=permit.serializedOwner=permit.providerVerified=permit.profileVerified=true;
   permit.ownerCombinedRead=stateMode!="legacy";
   // Load percentage is fixture-provided; model elapsed time is always
   // derived from actual retired GPU queries, never supplied by the caller.
   permit.explicitProbe=active&&frame==0;
   permit.loadTrusted=(active||mode=="limit")&&frame>0;
   permit.loadFrame=mode=="limit"?0:(frame?frame-1:0);permit.gpuPercent=75;
   if(mode=="guard"){permit.explicitProbe=false;permit.loadTrusted=true;permit.gpuPercent=99;}
   if(mode=="limit"&&frame)req(session.LastCost().valid&&session.LastCost().Milliseconds()>2.0,"production-budget fixture requires real cost over 2ms");
   if(active){
      // Negative tests call an independent spy rather than recording extra
      // provider work. Each must preserve the original pointer exactly once.
      auto reject=[&](const ffxDispatchDescUpscale& input,const AlphaFrame& p,AlphaRoute expected){
        UINT calls=0;bool originalPtr=false;
        auto d=session.Dispatch(&ctx,&input.header,&p,[&](ffxContext*,const ffxDispatchDescHeader* h){
            calls++;originalPtr=h==&input.header;return FFX_API_RETURN_OK;},[](){},mode=="on"||mode=="limit"||mode=="zero");
        req(calls==1&&originalPtr&&!d.recorded&&!d.restored&&!d.fault&&d.route==expected,"negative single-call bypass");
      };
      auto missing=permit;missing.evidence.states=false;reject(current,missing,AlphaRoute::BypassUnproven);
      if(stateMode!="legacy"){missing=permit;missing.ownerCombinedRead=false;reject(current,missing,AlphaRoute::BypassUnsupported);}
      auto unsupported=current;unsupported.color.state=FFX_API_RESOURCE_STATE_COPY_SRC;reject(unsupported,permit,AlphaRoute::BypassUnsupported);
      missing=permit;missing.restore=&unsealed;reject(current,missing,AlphaRoute::BypassUnproven);
      missing=permit;missing.tableLifetimes=nullptr;reject(current,missing,AlphaRoute::BypassUnproven);
      missing=permit;missing.bufferLifetimes=nullptr;reject(current,missing,AlphaRoute::BypassUnproven);
      std::vector<HostRestore::BufferLifetime> badBuffers{{dst,dst->GetGPUVirtualAddress(),bytes+1,true}};
      missing=permit;missing.bufferLifetimes=&badBuffers;reject(current,missing,AlphaRoute::BypassUnproven);
      auto incomplete=tables;incomplete.pop_back();missing=permit;missing.tableLifetimes=&incomplete;
      reject(current,missing,AlphaRoute::BypassUnproven);
      incomplete=tables;incomplete[0].immutableUntilRetire=false;reject(current,missing,AlphaRoute::BypassUnproven);
      incomplete=tables;incomplete[0].count=2;reject(current,missing,AlphaRoute::BypassUnproven);
      incomplete=tables;incomplete[0].resources.clear();reject(current,missing,AlphaRoute::BypassUnproven);
      incomplete=tables;incomplete[0].resources={color};reject(current,missing,AlphaRoute::BypassUnproven);
      incomplete=tables;incomplete.push_back(tables[0]);reject(current,missing,AlphaRoute::BypassUnproven);
      missing=permit;missing.exactPlaneStates=false;reject(current,missing,AlphaRoute::BypassUnproven);
      auto bad=current;bad.viewSpaceToMetersFactor=-1;reject(bad,permit,AlphaRoute::BypassUnsupported);
      bad=current;bad.viewSpaceToMetersFactor=std::numeric_limits<float>::quiet_NaN();reject(bad,permit,AlphaRoute::BypassUnsupported);
      bad=current;bad.viewSpaceToMetersFactor=0;missing=permit;missing.providerVerified=false;reject(bad,missing,AlphaRoute::BypassUnproven);
      missing=permit;missing.explicitProbe=false;missing.loadTrusted=false;reject(current,missing,AlphaRoute::BypassBudget);
      if(frame){missing=permit;missing.gpuPercent=91;reject(current,missing,AlphaRoute::BypassBudget);
         missing=permit;missing.loadFrame=frame;reject(current,missing,AlphaRoute::BypassBudget);}
      req(!session.Busy(),"denied path changed ownership");
   }
   t.l->EndQuery(queries.Get(),D3D12_QUERY_TYPE_TIMESTAMP,0);
   UINT calls=0;bool descriptorOK=false;
   auto decision=session.Dispatch(&ctx,&current.header,&permit,[&](ffxContext* c,const ffxDispatchDescHeader* h){
     calls++;auto& x=*reinterpret_cast<const ffxDispatchDescUpscale*>(h);
     descriptorOK=active?(h!=&current.header&&x.color.resource!=current.color.resource&&x.color.description.format==current.color.description.format&&x.reset==current.reset&&x.depth.resource==current.depth.resource&&x.motionVectors.resource==current.motionVectors.resource&&x.output.resource==current.output.resource&&x.commandList==current.commandList):h==&current.header;
     req(x.depth.state==current.depth.state&&x.motionVectors.state==current.motionVectors.state&&x.output.state==current.output.state,"original provider resource state preserved");
     req(x.color.state==(active?FFX_API_RESOURCE_STATE_COMPUTE_READ:current.color.state),"corrected color state");
     req(x.viewSpaceToMetersFactor==current.viewSpaceToMetersFactor,"original world scale preserved in provider descriptor");
     req(x.jitterOffset.x==current.jitterOffset.x&&x.jitterOffset.y==current.jitterOffset.y&&
         x.motionVectorScale.x==current.motionVectorScale.x&&x.motionVectorScale.y==current.motionVectorScale.y,"original provider motion and jitter preserved");
     return provider.fn.Dispatch(c,h);
   },[&](){t.l->EndQuery(queries.Get(),D3D12_QUERY_TYPE_TIMESTAMP,1);},mode=="on"||mode=="limit"||mode=="zero");
   req(calls==1&&descriptorOK&&decision.result==FFX_API_RETURN_OK&&!decision.fault,"single original provider dispatch");
   if(active){
     req(decision.recorded&&decision.restored&&session.Busy()&&!session.Retire()&&!session.LastCost().valid,"active owner dispatch/restore");
     req(decision.route==((mode=="on"||mode=="limit"||mode=="zero")?AlphaRoute::Neural:AlphaRoute::Control),"active route");
   }else{
     req(!decision.recorded&&!decision.restored&&(mode=="limit"||!session.InitializationAttempted())&&!session.Busy(),"true bypass initialized model");
     req(decision.route==((mode=="guard"||mode=="limit")?AlphaRoute::BypassBudget:AlphaRoute::BypassDisabled),"bypass route");
   }
   t.l->EndQuery(queries.Get(),D3D12_QUERY_TYPE_TIMESTAMP,2);
   // Verify that the provider and model returned the borrowed sources to
   // the exact state declared by this actual owner. No stencil plane writes.
   auto checkSource=[&](const Res& r,uint32_t state,UINT subresource){
      D3D12_RESOURCE_BARRIER b{};b.Type=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;
      b.Transition.pResource=r.Get();b.Transition.Subresource=subresource;
      b.Transition.StateBefore=NativeModelReadState(state);b.Transition.StateAfter=D3D12_RESOURCE_STATE_COPY_SOURCE;
      t.l->ResourceBarrier(1,&b);std::swap(b.Transition.StateBefore,b.Transition.StateAfter);
      t.l->ResourceBarrier(1,&b);
   };
   checkSource(color,cs,D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES);
   checkSource(depth,zs,0);
   checkSource(motion,ms,D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES);
   t.l->ResolveQueryData(queries.Get(),D3D12_QUERY_TYPE_TIMESTAMP,0,3,timeRB.Get(),0);
   // Provider must return the original output state. The independent consumer
   // reads after the exact owner transition (D3D12 debug layer validates).
   t.transition(output,os==FFX_API_RESOURCE_STATE_UNORDERED_ACCESS?D3D12_RESOURCE_STATE_UNORDERED_ACCESS:NativeModelReadState(os),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
   // The active adapter has already restored host bindings. Bypass retains
   // the original owner restore path, without extra alpha bindings.
   if(!active)req(restored.Replay(t.l.Get(),gen),"original host binding restore");
   t.l->Dispatch((OW+7)/8,(OH+7)/8,1);
   t.transition(dst,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);t.l->CopyResource(rb.Get(),dst.Get());
   auto hr=t.l->Close();check(hr);
   if(active)req(session.Close(t.l.Get(),hr),"close receipt");
   ID3D12CommandList* batch[]={t.l.Get()};t.q->ExecuteCommandLists(1,batch);
   if(active)req(session.AfterExecute(t.q.Get(),1,batch),"actual submit receipt");
   check(t.q->Signal(t.fence.Get(),++t.signal));t.wait();
   if(active)req(!session.Retire(),"retirement before reset");
   t.save(rb,prefix+"-"+std::to_string(frame)+".f32");t.debugCheck();
   void* ptr=nullptr;D3D12_RANGE read{0,24},none{0,0};check(timeRB->Map(0,&read,&ptr));
   UINT64 ticks[3];std::memcpy(ticks,ptr,24);timeRB->Unmap(0,&none);
   req(ticks[0]<=ticks[1]&&ticks[1]<=ticks[2],"timestamp order");
   check(t.al->Reset());hr=t.l->Reset(t.al.Get(),nullptr);check(hr);
   if(active){
     req(session.Reset(t.l.Get(),hr)&&session.Retire()&&session.HistoryReady(frame)&&!session.Busy(),"reset/fence retirement");
   }
   const auto receipt=session.LastCost();
   if(active)req(receipt.valid&&receipt.frame==frame&&receipt.generation==gen&&receipt.frequency==frequency&&receipt.Milliseconds()>0,"exact retired model cost");
   std::cout<<"ALPHA_FRAME mode="<<mode<<" owner_states="<<stateMode<<" input_states="<<cs<<","<<zs<<","<<ms<<" output_state="<<os<<" frame="<<frame<<" reset="<<reset<<" native_formats=10,19,34,10 motion_flags=37 render="<<W<<"x"<<H<<" output="<<OW<<"x"<<OH
      <<" world_scale="<<current.viewSpaceToMetersFactor<<" jitter_x="<<current.jitterOffset.x<<" jitter_y="<<current.jitterOffset.y<<" model_ms="<<(ticks[1]-ticks[0])*1000.0/frequency<<" fsr_ms="<<(ticks[2]-ticks[1])*1000.0/frequency
      <<" scratch_reuses="<<session.ReusedScratch()<<" history_reuses="<<session.ReusedHistory()<<" retired=1 provider_calls="<<calls<<" model_recorded="<<decision.recorded<<" alpha_restored="<<decision.restored<<" model_initialized="<<session.InitializationAttempted()<<" cost_valid="<<receipt.valid<<" cost_frame="<<receipt.frame<<" cost_ms="<<receipt.Milliseconds()<<"\n";
   t.keep.clear();
 }
 check(t.l->Close());req(provider.fn.DestroyContext(&ctx,nullptr)==FFX_API_RETURN_OK,"destroy context");
 RemoveDllDirectory(cookie);std::cout<<"ALPHA_SEQUENCE_PASS mode="<<mode<<" frames=3 fixture_only=1 runtime_approved=0\n";return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}

int main(int argc,char** argv){
 // WARP software tests need a generous limit to exercise successive active
 // frames. The limit mode uses the exact production 2 ms limit.
 if(argc==8&&std::string(argv[7])=="limit")return run<2000>(argc,argv);
 return run<10000000>(argc,argv);
}
