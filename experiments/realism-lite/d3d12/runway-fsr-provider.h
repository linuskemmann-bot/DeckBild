#pragma once
// Official SDK loader shared by isolated and direct GPU fixtures.
#include <ffx_api_loader.h>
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
 ffxContext create(ID3D12Device* d,UINT w,UINT h,UINT targetW=0,UINT targetH=0){
   req((targetW==0)==(targetH==0),"partial target extent");
   if(!targetW){targetW=w*2;targetH=h*2;}
   req(targetW>=w&&targetH>=h&&targetW<=16384&&targetH<=16384,"invalid provider target");
   ffxOverrideVersion v{};v.header.type=FFX_API_DESC_TYPE_OVERRIDE_VERSION;v.versionId=version;
   ffxCreateContextDescUpscaleVersion hv{};hv.header.type=FFX_API_CREATE_CONTEXT_DESC_TYPE_UPSCALE_VERSION;
   hv.version=FFX_UPSCALER_VERSION;hv.header.pNext=&v.header;
   ffxCreateBackendDX12Desc backend{};backend.header.type=FFX_API_CREATE_CONTEXT_DESC_TYPE_BACKEND_DX12;
   backend.header.pNext=&hv.header;backend.device=d;
   ffxCreateContextDescUpscale u{};u.header.type=FFX_API_CREATE_CONTEXT_DESC_TYPE_UPSCALE;
   u.header.pNext=&backend.header;u.flags=FFX_UPSCALE_ENABLE_HIGH_DYNAMIC_RANGE|FFX_UPSCALE_ENABLE_DEPTH_INVERTED|FFX_UPSCALE_ENABLE_AUTO_EXPOSURE;
   u.maxRenderSize={w,h};u.maxUpscaleSize={targetW,targetH};
   ffxContext c=nullptr;auto r=fn.CreateContext(&c,&u.header,nullptr);
   std::cout<<"create_rc="<<r<<"\n";
   req(r==FFX_API_RETURN_OK&&c,"actual FSR context creation rejected");
   ffxQueryGetProviderVersion q{};q.header.type=FFX_API_QUERY_DESC_TYPE_GET_PROVIDER_VERSION;
   req(fn.Query(&c,&q.header)==FFX_API_RETURN_OK&&q.versionId==version&&q.versionName&&std::string(q.versionName)==name,"provider identity mismatch");
   return c;
 }
};
