// Owned WARP fixture comparing the exact old two-pass shaders to the
// fused final texture pass. No game code or changes to released binaries.
#define main runway_fixture_main
#include "runway-ffx-fixture.cpp"
#undef main
#include <cmath>
#include <limits>
#include <iomanip>
static std::vector<float> readback(Fixture& t,Res r){
 void* p=nullptr;D3D12_RANGE range{0,SIZE_T(r->GetDesc().Width)};
 check(r->Map(0,&range,&p));std::vector<float> data(range.End/4);
 std::memcpy(data.data(),p,range.End);D3D12_RANGE no{0,0};r->Unmap(0,&no);return data;
}
static void run(UINT W,UINT H){
 Fixture t;const UINT pixels=W*H,lw=W/2,lh=H/2,lp=lw*lh,offset=lp*11,dep=lp*16;
 std::vector<float> raw(pixels*4),pack(offset+pixels*4),values(dep+lp*3);
 for(UINT i=0;i<pixels;i++){
   for(UINT c=0;c<3;c++){
     raw[i*4+c]=.15f+float((i*3+c*11)%101)*.015f;
     pack[offset+i*3+c]=.08f+float((i*7+c*17)%91)*.01f;
   }
   raw[i*4+3]=float(i%29)/28.f;
   pack[offset+pixels*3+i]=i%7?1.f:0.f;
   if(i%11==0)pack[offset+i*3]=1.f;
   if(i%13==0)for(UINT c=0;c<3;c++)pack[offset+i*3+c]=.001f;
   if(i%17==0)raw[i*4]=-0.1f;
 }
 for(UINT i=0;i<lp*3;i++)values[dep+i]=float(int((i*13)%31)-15)*.006f;
 auto color=t.tex(W,H,DXGI_FORMAT_R32G32B32A32_FLOAT,raw,4);
 auto upload=[&](const std::vector<float>& data){
   auto r=t.buffer(data.size()*4,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
   void* p=nullptr;D3D12_RANGE no{0,0};check(r->Map(0,&no,&p));std::memcpy(p,data.data(),data.size()*4);r->Unmap(0,nullptr);return r;
 };
 auto features=upload(pack),k=upload(std::vector<float>(1107));
 auto scratch=t.buffer(values.size()*4,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_COPY_DEST,true);
 auto initial=upload(values);t.l->CopyResource(scratch.Get(),initial.Get());
 t.transition(scratch,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
 auto rgb=t.buffer(UINT64(pixels)*12,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
 auto desc=color->GetDesc();desc.Flags=D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS;
 auto baseline=t.resource(desc,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
 auto fused=t.resource(desc,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
 auto copy=t.buffer(UINT64(pixels)*16,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
 auto baseRB=t.buffer(UINT64(pixels)*16,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
 auto fusedRB=t.buffer(UINT64(pixels)*16,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
 auto cnn=t.pipe(L"runway-cnn.hlsl",2,2,12),compose=t.pipe(L"runway-linear-texture.hlsl",3,1,5);
 auto combined=t.pipe(L"runway-fused-linear.hlsl",3,1,5),consumer=t.pipe(L"runway-texture-read.hlsl",1,1,2);
 t.srvBuf(features,0);t.srvBuf(k,1);t.uav(scratch,2);t.uav(rgb,3);
 t.srvTex(color,4);t.srvBuf(features,5);t.srvBuf(rgb,6);t.uavTex(baseline,7);
 t.srvTex(color,8);t.srvBuf(features,9);t.srvBuf(scratch,10);t.uavTex(fused,11);
 t.srvTex(baseline,12);t.srvTex(fused,13);t.uav(copy,14);
 UINT dims[]={W,H};
 auto saveTexture=[&](Res texture,UINT srv,Res rb){
   t.transition(texture,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
   t.bind(consumer,srv,14);t.l->SetComputeRoot32BitConstants(2,2,dims,0);t.l->Dispatch((W+7)/8,(H+7)/8,1);
   t.transition(copy,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);
   t.l->CopyResource(rb.Get(),copy.Get());t.transition(copy,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
   t.transition(texture,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
 };
 struct Constants{UINT w,h,off,on;float exposure;};
 static_assert(sizeof(Constants)==20);
 double worst=0;UINT changed=0,protectedCount=0;
 for(unsigned trial=0;trial<4;trial++){
   if(trial){check(t.al->Reset());check(t.l->Reset(t.al.Get(),nullptr));}
   UINT on=trial==1?0:1;float exposure=trial==2?0.f:trial==3?std::numeric_limits<float>::quiet_NaN():2.f;
   UINT c[]={4,W,H,11,16,2,dep,1,0,0,on,2};
   t.bind(cnn,0,2);t.l->SetComputeRoot32BitConstants(2,12,c,0);t.l->Dispatch((pixels*3+127)/128,1,1);
   t.transition(rgb,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
   Constants bc{W,H,offset,on,exposure};
   t.bind(compose,4,7);t.l->SetComputeRoot32BitConstants(2,5,&bc,0);t.l->Dispatch((W+7)/8,(H+7)/8,1);
   t.transition(scratch,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
   Constants fc{W,H,dep,on,exposure};
   t.bind(combined,8,11);t.l->SetComputeRoot32BitConstants(2,5,&fc,0);t.l->Dispatch((W+7)/8,(H+7)/8,1);
   saveTexture(baseline,12,baseRB);saveTexture(fused,13,fusedRB);
   t.transition(scratch,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
   t.transition(rgb,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
   t.finish();auto a=readback(t,baseRB),b=readback(t,fusedRB);
   for(UINT i=0;i<pixels;i++){
     req(a[4*i+3]==raw[4*i+3]&&b[4*i+3]==raw[4*i+3],"alpha");
     bool protectedPixel=trial!=0||pack[offset+pixels*3+i]==0||raw[4*i]<0||
       pack[offset+3*i]>=.98f||i%13==0;
     if(!trial&&protectedPixel)++protectedCount;
     bool diff=false;
     for(UINT j=0;j<3;j++){
       UINT n=4*i+j;req(std::isfinite(a[n])&&std::isfinite(b[n]),"nonfinite output");
       worst=(std::max)(worst,double(std::abs(a[n]-b[n])));
       req(std::abs(a[n]-b[n])<2e-5f,"fused parity");
       if(protectedPixel)req(a[n]==raw[n]&&b[n]==raw[n],"protected exact");
       diff|=b[n]!=raw[n];
     }
     if(!trial&&diff)++changed;
   }
 }
 t.debugCheck();req(changed>0&&protectedCount>0,"nonvacuous");
 std::cout<<std::setprecision(10)<<"FUSED_CASE {\"width\":"<<W<<",\"height\":"<<H<<",\"max_error\":"<<worst
 <<",\"changed_pixels\":"<<changed<<",\"protected_pixels\":"<<protectedCount<<",\"logical_intermediate_bytes_removed\":"<<UINT64(pixels)*12<<",\"dispatches_removed\":1,\"off_exact\":true,\"invalid_exposure_exact\":true,\"alpha_exact\":true}\n";
}
int main(){try{run(32,24);run(31,23);run(127,65);run(112,108);run(80,45);
 std::puts("PASS: actual WARP fused and original final shaders, odd extents, exact bypass/protection/alpha, no full RGB intermediate required in fused route");return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
