// Owned native D3D12 presentation controller, real copyback and retirement.
// Baseline and research executables are compiled from the same source.
// Never load a game DLL or inject anything.
#include <windows.h>
#include <d3d12.h>
#include <d3d12sdklayers.h>
#define main deckbild_dispatch_main
#include "dispatch.cpp"
#undef main
int main(int argc,char** argv){try{
 if(argc!=4)throw std::runtime_error("usage: rgb-detail-fixture dir cases prefix");
 const std::string dir=argv[1],prefix=argv[3];unsigned count=std::stoul(argv[2]);
 if(!count||count>32)throw std::runtime_error("case count");
 constexpr UINT w=256,h=160;
 ComPtr<ID3D12Debug> debug;
 if(FAILED(D3D12GetDebugInterface(IID_PPV_ARGS(&debug))))throw std::runtime_error("debug layer unavailable");
 debug->EnableDebugLayer();Test t;
 ComPtr<ID3D12InfoQueue> info;OK(t.dev.As(&info));info->ClearStoredMessages();
 for(unsigned i=0;i<count;i++){
    std::vector<unsigned char> bytes(w*h*4);
    std::ifstream in(dir+"/source-"+std::to_string(i)+".rgba8",std::ios::binary);
    in.read(reinterpret_cast<char*>(bytes.data()),bytes.size());
    if(!in||in.peek()!=EOF)throw std::runtime_error("RGBA8 input size");
    auto src=t.tex(w,h,DXGI_FORMAT_R8G8B8A8_UNORM,D3D12_RESOURCE_STATE_PRESENT,false);
    auto up=t.transfer(src,true),rb=t.transfer(src,false);
    void* ptr=nullptr;D3D12_RANGE none{0,0};OK(up.buf->Map(0,&none,&ptr));
    for(UINT y=0;y<h;y++)memcpy(static_cast<char*>(ptr)+up.fp.Offset+UINT64(y)*up.fp.Footprint.RowPitch,bytes.data()+size_t(y)*w*4,w*4);
    up.buf->Unmap(0,nullptr);
#if defined(REALISM_RGB_DETAIL_RESEARCH)
    if(i==0){
      const auto desc=src->GetDesc();
      if(!realism::ShadowRecord::RgbDetailSelected(desc,true))throw std::runtime_error("RGB route missing");
      auto odd=desc;odd.Width+=1;
      if(realism::ShadowRecord::RgbDetailSelected(odd,true)||realism::ShadowRecord::RgbDetailSelected(desc,false))throw std::runtime_error("RGB route leaked");
      auto pipeline=realism::CreateRgbDetailPresentationPipelines(t.dev.Get());
      if(!pipeline.root||!pipeline.area||!pipeline.infer||!pipeline.presentationPreview||!pipeline.weights||
         pipeline.composite||pipeline.hdrArea||pipeline.hdrComposite||pipeline.scrgbPresentation||pipeline.pqArea||pipeline.pqPresentation)
        throw std::runtime_error("RGB pipeline allocation contract");
      realism::PresentationRing ring(t.queue.Get(),desc,false,false,true,true,false,false,true);
      if(ring.SlotCount()!=1)throw std::runtime_error("RGB must use one slot");
      std::cout<<"rgb_minimal_pipeline=1 rgb_single_slot=1 rgb_route_isolated=1\n";
    }
#endif
    realism::PresentationQueue preview(t.queue.Get(),src->GetDesc(),false,false,true,true);
    auto upload=[&](){
      OK(t.alloc->Reset());OK(t.cmd->Reset(t.alloc.Get(),nullptr));
      t.transition(src,D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_DEST);t.copy(src,up,true);
      t.transition(src,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_PRESENT);t.finish();
    };
    auto read=[&](const std::string& name){
      OK(t.alloc->Reset());OK(t.cmd->Reset(t.alloc.Get(),nullptr));
      t.transition(src,D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_SOURCE);t.copy(src,rb,false);
      t.transition(src,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_PRESENT);t.finish();
      t.save(rb,dir+"/"+prefix+"-"+name+"-"+std::to_string(i)+".rgba8");
    };
    upload();
    realism::PresentationPermit permit{false,true,true,true,true,true,true,1.f};
    if(preview.Submit(src.Get(),permit)!=realism::PresentationResult::Bypass)throw std::runtime_error("disable");
    read("off");
    permit.enabled=true;
    for(int repeat=0;repeat<2;repeat++){
      if(repeat)upload();
      if(preview.Submit(src.Get(),permit)!=realism::PresentationResult::Submitted)throw std::runtime_error("submit");
      read(repeat?"repeat":"on");
      if(!preview.Retire()||preview.Failed()||preview.Pending())throw std::runtime_error("retire");
    }
#if defined(REALISM_RGB_DETAIL_RESEARCH)
    // Separate owned diagnostic pass on original source. No readback added
    // to the actual presentation controller or shipping code.
    upload();
    realism::ShadowRecord stages(t.dev.Get(),src->GetDesc(),true,false,false,true);
    Res low=stages.Low(),raw=stages.Residual(),out=stages.Preview();
    auto lr=t.transfer(low,false),rr=t.transfer(raw,false),pr=t.transfer(out,false);
    OK(t.alloc->Reset());OK(t.cmd->Reset(t.alloc.Get(),nullptr));
    if(!stages.Record(t.cmd.Get(),src.Get(),true,true,1.f))throw std::runtime_error("diagnostic record");
    auto capture=[&](Res r,const Test::Transfer& tr){
        t.transition(r,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_SOURCE);
        t.copy(r,tr,false);
        t.transition(r,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    };
    capture(low,lr);capture(raw,rr);capture(out,pr);t.finish();
    const auto suffix="-"+std::to_string(i);
    t.save(lr,dir+"/detail-low"+suffix+".rgba16f");
    t.save(rr,dir+"/detail-raw"+suffix+".rgba16f");
    t.save(pr,dir+"/detail-stage"+suffix+".rgba8");
#endif
    upload();permit.sdrCodeVerified=false;permit.scrgbCodeVerified=true;
    if(preview.Submit(src.Get(),permit)!=realism::PresentationResult::Bypass)throw std::runtime_error("wrong encoding");
    read("denied");
    UINT64 serial=0;double ms=0;if(!preview.LastGpuTime(serial,ms)||serial!=2||!std::isfinite(ms))throw std::runtime_error("timing");
    std::cout<<"rgb_detail_copyback "<<prefix<<" case="<<i<<" serial="<<serial<<" software_ms="<<ms<<"\n";
 }
 for(UINT64 i=0;i<info->GetNumStoredMessages();i++){
    SIZE_T size=0;OK(info->GetMessage(i,nullptr,&size));std::vector<unsigned char> b(size);
    auto* msg=reinterpret_cast<D3D12_MESSAGE*>(b.data());OK(info->GetMessage(i,msg,&size));
    if(msg->Severity==D3D12_MESSAGE_SEVERITY_ERROR||msg->Severity==D3D12_MESSAGE_SEVERITY_CORRUPTION){
       std::cerr<<msg->pDescription<<"\n";throw std::runtime_error("D3D12 validation");
    }
 }
 std::cout<<"rgb_detail_actual_queue_cases="<<count<<" explicit_opt_in=1 repeated_retirement=1\n";return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
