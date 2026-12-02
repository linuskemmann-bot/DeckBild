// Research executable only: actual AMD SDK FSR 3 dispatch, no game/proxy.
#define main deckbild_existing_fixture_main
#include "runway-ffx-fixture.cpp"
#undef main
#include <filesystem>
#include <ffx_api_loader.h>
namespace fs=std::filesystem;
struct Provider {
 HMODULE module=nullptr;
 ffxFunctions fn{};
 UINT64 version=0;
 std::string name;
 explicit Provider(const wchar_t* dll){
   module=LoadLibraryExW(dll,nullptr,LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR|LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
   req(module!=nullptr,"official loader could not be loaded");
   ffxLoadFunctions(&fn,module);
   req(fn.CreateContext&&fn.DestroyContext&&fn.Query&&fn.Dispatch,"official API exports missing");
 }
 ~Provider(){if(module)FreeLibrary(module);}
 bool select(ID3D12Device* d){
   uint64_t count=0;ffxQueryDescGetVersions q{};q.header.type=FFX_API_QUERY_DESC_TYPE_GET_VERSIONS;
   q.createDescType=FFX_API_CREATE_CONTEXT_DESC_TYPE_UPSCALE;q.device=d;q.outputCount=&count;
   auto r=fn.Query(nullptr,&q.header);std::cout<<"version_query_rc="<<r<<" count="<<count<<"\n";
   if(r!=FFX_API_RETURN_OK||!count||count>64)return false;
   std::vector<uint64_t> ids(count);std::vector<const char*> names(count);
   const auto capacity=count;q.versionIds=ids.data();q.versionNames=names.data();
   r=fn.Query(nullptr,&q.header);req(r==FFX_API_RETURN_OK&&count<=capacity,"version enumeration failed");
   for(size_t i=0;i<count;i++){
     if(!names[i]||!ids[i])continue;
     std::cout<<"available_provider="<<names[i]<<" id="<<ids[i]<<"\n";
     if(std::string(names[i])=="3.1.6"){version=ids[i];name=names[i];}
   }
   return version!=0;
 }
 ffxContext create(ID3D12Device* d,UINT w,UINT h){
   ffxOverrideVersion v{};v.header.type=FFX_API_DESC_TYPE_OVERRIDE_VERSION;v.versionId=version;
   ffxCreateContextDescUpscaleVersion hv{};hv.header.type=FFX_API_CREATE_CONTEXT_DESC_TYPE_UPSCALE_VERSION;
   hv.version=FFX_UPSCALER_VERSION;hv.header.pNext=&v.header;
   ffxCreateBackendDX12Desc backend{};backend.header.type=FFX_API_CREATE_CONTEXT_DESC_TYPE_BACKEND_DX12;
   backend.header.pNext=&hv.header;backend.device=d;
   ffxCreateContextDescUpscale u{};u.header.type=FFX_API_CREATE_CONTEXT_DESC_TYPE_UPSCALE;
   u.header.pNext=&backend.header;u.flags=FFX_UPSCALE_ENABLE_HIGH_DYNAMIC_RANGE|FFX_UPSCALE_ENABLE_DEPTH_INVERTED|FFX_UPSCALE_ENABLE_AUTO_EXPOSURE;
   u.maxRenderSize={w,h};u.maxUpscaleSize={w*2,h*2};
   ffxContext c=nullptr;auto r=fn.CreateContext(&c,&u.header,nullptr);
   std::cout<<"create_rc="<<r<<"\n";
   req(r==FFX_API_RETURN_OK&&c,"actual FSR context creation rejected");
   ffxQueryGetProviderVersion q{};q.header.type=FFX_API_QUERY_DESC_TYPE_GET_PROVIDER_VERSION;
   req(fn.Query(&c,&q.header)==FFX_API_RETURN_OK&&q.versionId==version&&q.versionName&&std::string(q.versionName)==name,"provider identity mismatch");
   return c;
 }
};
int wmain(int argc,wchar_t** argv){try{
 req(argc==8,"usage: fsr-consumer absolute-loader input.rgba depth.f32 motion.f32 output.f32 W H");
 const fs::path dll=argv[1];req(dll.is_absolute(),"absolute official loader path required");
 // No host environment overrides, no game installation, no fallback upscaler.
 SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
 auto cookie=AddDllDirectory(dll.parent_path().c_str());req(cookie!=nullptr,"SDK directory unavailable");
 Fixture t;Provider p(dll.c_str());
 if(!p.select(t.d.Get())){std::cout<<"actual_fsr_status=provider_unavailable\n";return 3;}
 const UINT w=std::stoul(argv[6]),h=std::stoul(argv[7]);req(w>=64&&h>=64&&w<=128&&h<=128,"fixture bounds");
 auto load=[&](int i,size_t n){auto v=read(fs::path(argv[i]).string(),n);for(float x:v)req(std::isfinite(x),"nonfinite FSR input");return v;};
 auto color=t.tex(w,h,DXGI_FORMAT_R32G32B32A32_FLOAT,load(2,size_t(w)*h*4),4);
 auto depth=t.tex(w,h,DXGI_FORMAT_R32_FLOAT,load(3,size_t(w)*h),1);
 auto motion=t.tex(w,h,DXGI_FORMAT_R32G32_FLOAT,load(4,size_t(w)*h*2),2);
 D3D12_RESOURCE_DESC desc=color->GetDesc();desc.Width=w*2;desc.Height=h*2;desc.Flags=D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS;
 auto target=t.resource(desc,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
 auto readback=t.buffer(UINT64(w)*h*64,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
 auto packed=t.buffer(UINT64(w)*h*64,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
 auto consume=t.pipe(L"runway-texture-read.hlsl",1,1,2);
 t.srvTex(target,0);t.uav(packed,1);
 auto ctx=p.create(t.d.Get(),w,h);
 ffxDispatchDescUpscale d{};d.header.type=FFX_API_DISPATCH_DESC_TYPE_UPSCALE;d.commandList=t.l.Get();
 d.color=ffxApiGetResourceDX12(color.Get());d.depth=ffxApiGetResourceDX12(depth.Get());d.motionVectors=ffxApiGetResourceDX12(motion.Get());
 d.output=ffxApiGetResourceDX12(target.Get(),FFX_API_RESOURCE_STATE_UNORDERED_ACCESS);
 d.renderSize={w,h};d.upscaleSize={w*2,h*2};d.motionVectorScale={-2,2};d.jitterOffset={0,0};
 d.frameTimeDelta=16.667f;d.preExposure=2;d.reset=true;d.cameraNear=.1f;d.cameraFar=100;d.cameraFovAngleVertical=1;d.viewSpaceToMetersFactor=1;
 auto rc=p.fn.Dispatch(&ctx,&d.header);std::cout<<"dispatch_rc="<<rc<<"\n";
 if(rc!=FFX_API_RETURN_OK){std::cout<<"actual_fsr_status=dispatch_rejected\n";return 4;}
 // API restores the declared incoming states. Verify via debug layer.
 t.transition(target,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
 UINT dims[]={w*2,h*2};t.bind(consume,0,1);t.l->SetComputeRoot32BitConstants(2,2,dims,0);t.l->Dispatch((w*2+7)/8,(h*2+7)/8,1);
 t.transition(packed,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);t.l->CopyResource(readback.Get(),packed.Get());
 t.finish();t.save(readback,fs::path(argv[5]).string());t.debugCheck();
 req(p.fn.DestroyContext(&ctx,nullptr)==FFX_API_RETURN_OK,"context destroy failed");
 std::cout<<"actual_fsr_status=dispatched provider="<<p.name<<" id="<<p.version<<" fence="<<t.signal<<"\n";
 RemoveDllDirectory(cookie);return 0;
 }catch(const std::exception& e){std::cerr<<"actual_fsr_error="<<e.what()<<"\n";return 1;}}
