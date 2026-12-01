// Owned 800p fixture. Compare scalar and grouped FP32 inference.
// GPU timestamps, no injection, no claim of Steam Deck performance.
#define main deckbild_spatial_test_main
#include "dispatch-test.cpp"
#undef main
int main(int argc,char** argv){try{
 if(argc!=5)throw std::runtime_error("usage: nr-axial-bench build base.f32 axial.f32 width");
 uint32_t N=std::stoul(argv[4]);if(N!=6&&N!=8&&N!=12)throw std::runtime_error("unsupported width");
 std::string build=argv[1];Context c;
 constexpr uint32_t W=1280,H=800,LW=640,LH=400,warm=5,samples=20,frames=warm+samples,Q=4;
 std::vector<float> color(size_t(W)*H*4),mask(color.size(),1.f);
 for(uint32_t y=0;y<H;y++)for(uint32_t x=0;x<W;x++){
   size_t i=(size_t(y)*W+x)*4;float u=float(x)/(W-1),v=float(y)/(H-1);
   color[i]=.3f+.3f*u+.04f*std::sin(140*v);color[i+1]=.2f+.5f*v+.025f*std::cos(190*u);color[i+2]=.4f+.1f*std::cos(110*u+13*v);color[i+3]=.75f;
 }
 auto input=[&](auto& v){return std::pair{c.image(W,H,VK_FORMAT_R32G32B32A32_SFLOAT,VK_IMAGE_USAGE_SAMPLED_BIT|VK_IMAGE_USAGE_TRANSFER_DST_BIT),c.buffer(v.size()*4,VK_BUFFER_USAGE_TRANSFER_SRC_BIT,v.data())};};
 auto [full,fb]=input(color);auto [valid,mb]=input(mask);
 auto weights=read(argv[2],388);auto wb=c.buffer(weights.size()*4,VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,weights.data());
 auto aw=read(argv[3],17*N+4);auto ab=c.buffer(aw.size()*4,VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,aw.data());
 auto stage=[&](uint32_t w,uint32_t h){return c.image(w,h,VK_FORMAT_R16G16B16A16_SFLOAT,VK_IMAGE_USAGE_STORAGE_BIT|VK_IMAGE_USAGE_SAMPLED_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT);};
 auto low=stage(LW,LH),raw=stage(LW,LH),out=stage(W,H);
 auto readback=c.buffer(size_t(W)*H*8,VK_BUFFER_USAGE_TRANSFER_DST_BIT);
 auto S=VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER,I=VK_DESCRIPTOR_TYPE_STORAGE_IMAGE,B=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
 auto down=c.pipeline(build+"/downsample-fixed.spv",{S,I},12);
 auto comp=c.pipeline(build+"/vnext-composite.spv",{S,S,S,S,I},16);
 auto infer=c.pipeline(build+"/vnext-local-detail.spv",{S,B,I},8);
 auto axial=c.pipeline(build+"/nr-axial.spv",{S,B,I},20);
 c.bindImage(down,0,full);c.bindImage(down,1,low,true);
 c.bindImage(infer,0,low);c.bindBuffer(infer,1,wb);c.bindImage(infer,2,raw,true);
 c.bindImage(comp,0,full);c.bindImage(comp,1,low);c.bindImage(comp,2,raw);c.bindImage(comp,3,valid);c.bindImage(comp,4,out,true);
 c.bindImage(axial,0,full);c.bindBuffer(axial,1,ab);c.bindImage(axial,2,out,true);
 uint32_t count=0;vkGetPhysicalDeviceQueueFamilyProperties(c.gpu,&count,nullptr);std::vector<VkQueueFamilyProperties> families(count);vkGetPhysicalDeviceQueueFamilyProperties(c.gpu,&count,families.data());
 uint32_t bits=families[c.family].timestampValidBits;if(!bits)throw std::runtime_error("timestamps unavailable");
 VkPhysicalDeviceProperties props{};vkGetPhysicalDeviceProperties(c.gpu,&props);
 VkQueryPool qp{};VkQueryPoolCreateInfo qc{VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO};qc.queryType=VK_QUERY_TYPE_TIMESTAMP;qc.queryCount=Q*frames;VK(vkCreateQueryPool(c.dev,&qc,nullptr,&qp));
 VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
 VK(vkBeginCommandBuffer(c.cmd,&begin));c.upload(full,fb);c.upload(valid,mb);
 auto init=[&](Image x){c.barrier(x,VK_IMAGE_LAYOUT_UNDEFINED,VK_IMAGE_LAYOUT_GENERAL,0,VK_ACCESS_SHADER_WRITE_BIT,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);};
 for(auto x:{low,raw,out})init(x);
 auto submit=[&](){VK(vkEndCommandBuffer(c.cmd));VkSubmitInfo sub{VK_STRUCTURE_TYPE_SUBMIT_INFO};sub.commandBufferCount=1;sub.pCommandBuffers=&c.cmd;VK(vkQueueSubmit(c.queue,1,&sub,VK_NULL_HANDLE));VK(vkQueueWaitIdle(c.queue));};
 submit();
 auto sampled=[&](Image x){c.barrier(x,VK_IMAGE_LAYOUT_GENERAL,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,VK_ACCESS_SHADER_WRITE_BIT,VK_ACCESS_SHADER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);};
 auto rewrite=[&](Image x){c.barrier(x,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,VK_IMAGE_LAYOUT_GENERAL,VK_ACCESS_SHADER_READ_BIT,VK_ACCESS_SHADER_WRITE_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);};
 auto writeBarrier=[&](){VkMemoryBarrier b{VK_STRUCTURE_TYPE_MEMORY_BARRIER};b.srcAccessMask=VK_ACCESS_SHADER_WRITE_BIT;b.dstAccessMask=VK_ACCESS_SHADER_WRITE_BIT;vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,0,1,&b,0,nullptr,0,nullptr);};
 std::vector<uint16_t> reference;
 auto decode=[](uint16_t x){unsigned e=(x>>10)&31,m=x&1023;float v=e?std::ldexp(float(1024+m),int(e)-25):std::ldexp(float(m),-24);return x&0x8000?-v:v;};
 uint32_t ds[]={1,1,2},is[]={1,1};struct Settings{uint32_t on,sdr,mode;float strength;};Settings cs{1,1,3,1};
 struct AxialSettings{uint32_t on,sdr,width;float tone,structure;};AxialSettings as{1,1,N,1,1};
 bool chainWritten=false;
 // ABBA order limits drift; same inputs and output format.
 for(unsigned rep=0;rep<4;rep++){
   unsigned mode=rep==1||rep==2;
   VK(vkResetCommandPool(c.dev,c.pool,0));VK(vkBeginCommandBuffer(c.cmd,&begin));vkCmdResetQueryPool(c.cmd,qp,0,Q*frames);
   auto mark=[&](unsigned i,unsigned j){vkCmdWriteTimestamp(c.cmd,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,qp,Q*i+j);if(j<Q-1)vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,0,0,nullptr,0,nullptr,0,nullptr);};
   for(unsigned i=0;i<frames;i++){
      mark(i,0);
      if(rep||i)writeBarrier();
      if(mode){
         mark(i,1);mark(i,2);
         c.dispatch(axial,&as,20,out);mark(i,3);
      }else{
         if(chainWritten){rewrite(low);rewrite(raw);}
         c.dispatch(down,ds,12,low);sampled(low);mark(i,1);
         c.dispatch(infer,is,8,raw);sampled(raw);mark(i,2);
         c.dispatch(comp,&cs,16,out);mark(i,3);chainWritten=true;
      }
   }
   c.barrier(out,VK_IMAGE_LAYOUT_GENERAL,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,VK_ACCESS_SHADER_WRITE_BIT,VK_ACCESS_TRANSFER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT);
   c.copyout(out,readback);
   c.barrier(out,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,VK_IMAGE_LAYOUT_GENERAL,VK_ACCESS_TRANSFER_READ_BIT,VK_ACCESS_SHADER_WRITE_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);
   VkMemoryBarrier host{VK_STRUCTURE_TYPE_MEMORY_BARRIER};host.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;host.dstAccessMask=VK_ACCESS_HOST_READ_BIT;vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,1,&host,0,nullptr,0,nullptr);submit();
   void* ptr;VK(vkMapMemory(c.dev,readback.m,0,readback.n,0,&ptr));auto px=static_cast<uint16_t*>(ptr);std::vector<uint16_t> values(px,px+size_t(W)*H*4);vkUnmapMemory(c.dev,readback.m);
   double maxError=0;for(size_t i=0;i<values.size();i++){if((values[i]&0x7c00)==0x7c00)throw std::runtime_error("nonfinite output");if(i%4==3&&values[i]!=0x3a00)throw std::runtime_error("alpha changed");if(rep)maxError=std::max(maxError,double(std::abs(decode(values[i])-decode(reference[i]))));}
   if(!rep)reference=values;
   // The models are different; no cross-model output equality is expected.
   if(!mode&&rep&&maxError!=0.)throw std::runtime_error("baseline not repeatable");
   std::vector<uint64_t> ts(Q*frames);VK(vkGetQueryPoolResults(c.dev,qp,0,Q*frames,ts.size()*sizeof(uint64_t),ts.data(),sizeof(uint64_t),VK_QUERY_RESULT_64_BIT|VK_QUERY_RESULT_WAIT_BIT));
   uint64_t bitmask=bits>=64?~uint64_t(0):(uint64_t(1)<<bits)-1;
   auto ms=[&](uint64_t a,uint64_t b){return double((b-a)&bitmask)*props.limits.timestampPeriod/1e6;};
   std::array<std::vector<double>,4> t;
   for(unsigned i=warm;i<frames;i++){for(unsigned j=0;j<3;j++)t[j].push_back(ms(ts[Q*i+j],ts[Q*i+j+1]));t[3].push_back(ms(ts[Q*i],ts[Q*i+3]));}
   std::cout<<"nr_axial_bench_json={\"mode\":\""<<(mode?"one_pass":"three_pass")<<"\",\"width\":"<<N<<",\"run\":"<<rep<<",\"device_type\":"<<props.deviceType<<",\"samples\":"<<samples<<",\"different_model_max_output_delta\":"<<maxError;
   const char* names[]={"downsample","inference","composite","total"};
   for(unsigned j=0;j<4;j++){auto& v=t[j];std::sort(v.begin(),v.end());std::cout<<",\""<<names[j]<<"\":{\"median_ms\":"<<(v[9]+v[10])/2<<",\"p95_ms\":"<<v[18]<<"}";}
   std::cout<<"}\n";
 }
 vkDestroyQueryPool(c.dev,qp,nullptr);return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
