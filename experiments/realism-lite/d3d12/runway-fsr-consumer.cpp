// Research executable only: actual AMD SDK FSR 3 dispatch, no game/proxy.
#define main deckbild_existing_fixture_main
#include "runway-ffx-fixture.cpp"
#undef main
#include <filesystem>
#include <ffx_api_loader.h>
namespace fs=std::filesystem;
#include "runway-fsr-provider.h"

int wmain(int argc,wchar_t** argv){try{
 req(argc==8||argc==9,"usage: fsr-consumer absolute-loader input.rgba depth.f32 motion.f32 output.f32 W H [6]");
 const UINT frames=argc==9?std::stoul(argv[8]):1;req(frames==1||frames==6,"invalid sequence length");
 const fs::path dll=argv[1];req(dll.is_absolute(),"absolute official loader path required");
 // No host environment overrides, no game installation, no fallback upscaler.
 SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
 auto cookie=AddDllDirectory(dll.parent_path().c_str());req(cookie!=nullptr,"SDK directory unavailable");
 Fixture t;Provider p(dll.c_str());
 if(!p.select(t.d.Get())){std::cout<<"actual_fsr_status=provider_unavailable\n";return 3;}
 const UINT w=std::stoul(argv[6]),h=std::stoul(argv[7]);req(w>=64&&h>=64&&w<=128&&h<=128,"fixture bounds");
 auto ctx=p.create(t.d.Get(),w,h);
 for(UINT frame=0;frame<frames;frame++){
 if(frame){check(t.al->Reset());check(t.l->Reset(t.al.Get(),nullptr));t.keep.clear();}
 auto name=[&](int i){auto s=fs::path(argv[i]).string();return frames==1?s:s+"-"+std::to_string(frame)+".f32";};
 auto load=[&](int i,size_t n){auto v=read(name(i),n);for(float x:v)req(std::isfinite(x),"nonfinite FSR input");return v;};
 auto color=t.tex(w,h,DXGI_FORMAT_R32G32B32A32_FLOAT,load(2,size_t(w)*h*4),4);
 auto depth=t.tex(w,h,DXGI_FORMAT_R32_FLOAT,load(3,size_t(w)*h),1);
 auto motion=t.tex(w,h,DXGI_FORMAT_R32G32_FLOAT,load(4,size_t(w)*h*2),2);
 D3D12_RESOURCE_DESC desc=color->GetDesc();desc.Width=w*2;desc.Height=h*2;desc.Flags=D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS;
 auto target=t.resource(desc,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
 auto readback=t.buffer(UINT64(w)*h*64,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
 auto packed=t.buffer(UINT64(w)*h*64,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
 auto consume=t.pipe(L"runway-texture-read.hlsl",1,1,2);
 t.srvTex(target,0);t.uav(packed,1);
 ffxDispatchDescUpscale d{};d.header.type=FFX_API_DISPATCH_DESC_TYPE_UPSCALE;d.commandList=t.l.Get();
 d.color=ffxApiGetResourceDX12(color.Get());d.depth=ffxApiGetResourceDX12(depth.Get());d.motionVectors=ffxApiGetResourceDX12(motion.Get());
 d.output=ffxApiGetResourceDX12(target.Get(),FFX_API_RESOURCE_STATE_UNORDERED_ACCESS);
 d.renderSize={w,h};d.upscaleSize={w*2,h*2};d.motionVectorScale={-2,2};d.jitterOffset={0,0};
 d.frameTimeDelta=16.667f;d.preExposure=2;d.reset=(frames==1||frame==0||frame==3);d.cameraNear=.1f;d.cameraFar=100;d.cameraFovAngleVertical=1;d.viewSpaceToMetersFactor=1;
 auto rc=p.fn.Dispatch(&ctx,&d.header);std::cout<<"dispatch_rc="<<rc<<"\n";
 if(rc!=FFX_API_RETURN_OK){std::cout<<"actual_fsr_status=dispatch_rejected\n";return 4;}
 // API restores the declared incoming states. Verify via debug layer.
 t.transition(target,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
 UINT dims[]={w*2,h*2};t.bind(consume,0,1);t.l->SetComputeRoot32BitConstants(2,2,dims,0);t.l->Dispatch((w*2+7)/8,(h*2+7)/8,1);
 t.transition(packed,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);t.l->CopyResource(readback.Get(),packed.Get());
 t.finish();t.save(readback,name(5));t.debugCheck();
 std::cout<<"actual_fsr_status=dispatched provider="<<p.name<<" id="<<p.version<<" fence="<<t.signal<<"\n";
 if(frames>1)std::cout<<"reference_sequence_frame="<<frame<<" reset="<<d.reset<<" fence="<<t.signal<<"\n";
 }
 req(p.fn.DestroyContext(&ctx,nullptr)==FFX_API_RETURN_OK,"context destroy failed");
 std::cout<<"reference_contexts=1 completed_frames="<<frames<<" final_fence="<<t.signal<<"\n";
 RemoveDllDirectory(cookie);return 0;
 }catch(const std::exception& e){std::cerr<<"actual_fsr_error="<<e.what()<<"\n";return 1;}}
