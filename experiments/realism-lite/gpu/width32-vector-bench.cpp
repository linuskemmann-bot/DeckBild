// Bounded standalone Vulkan architecture sweep. No injection or gameplay.
#define main deckbild_spatial_test_main
#include "dispatch-test.cpp"
#undef main
int main(int argc,char** argv){try{
 if(argc!=9)throw std::runtime_error("usage: architecture-bench build weights.f32 width depth factor fixture-or-hardware on|off output-prefix");
 const std::string dir=argv[1],mode=argv[6],state=argv[7],outPath=argv[8];
 const uint32_t N=std::stoul(argv[3]),D=std::stoul(argv[4]),F=std::stoul(argv[5]);
 if(!((N==12&&D==1)||( (N==32||N==64)&&D==2))||(F!=2&&F!=4))throw std::runtime_error("unsupported architecture");
 if((mode!="fixture"&&mode!="hardware")||(state!="on"&&state!="off"))throw std::runtime_error("invalid mode");
 const bool hw=mode=="hardware",on=state=="on";
 if(hw&&!std::getenv("DECKBILD_REQUIRE_AMD_GPU"))throw std::runtime_error("physical device gate required");
 const uint32_t W=hw?1280:256,H=hw?800:160,LW=W/F,LH=H/F,warm=hw?5:1,samples=hw?20:4,frames=warm+samples,Q=4;
 const size_t count=28*N+(D==2?N*(N+1):0)+4*N+4;
 Context c;VkPhysicalDeviceProperties props{};vkGetPhysicalDeviceProperties(c.gpu,&props);
 if(hw&&(props.vendorID!=0x1002||(props.deviceType!=VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU&&props.deviceType!=VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU)))throw std::runtime_error("physical AMD required");
 std::vector<float> color(size_t(W)*H*4);
 // Binary-exact deterministic SDR fixture, some flat regions, no image capture.
 for(uint32_t y=0;y<H;y++)for(uint32_t x=0;x<W;x++){
   size_t i=(size_t(y)*W+x)*4;
   if(x<W/8&&y<H/8){color[i]=.25f;color[i+1]=.5f;color[i+2]=.75f;}
   else {color[i]=float(32+(x*7+y*3)%192)/256; color[i+1]=float(32+(x*3+y*5)%192)/256;color[i+2]=float(32+(x*5+y*11)%192)/256;}
   color[i+3]=.75f;
 }
 auto full=c.image(W,H,VK_FORMAT_R32G32B32A32_SFLOAT,VK_IMAGE_USAGE_SAMPLED_BIT|VK_IMAGE_USAGE_TRANSFER_DST_BIT);
 auto fb=c.buffer(color.size()*4,VK_BUFFER_USAGE_TRANSFER_SRC_BIT,color.data());
 auto weights=read(argv[2],count);for(float w:weights)if(!std::isfinite(w)||std::abs(w)>64.f)throw std::runtime_error("invalid weights");
 auto wb=c.buffer(weights.size()*4,VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,weights.data());
 auto stage=[&](uint32_t w,uint32_t h){return c.image(w,h,VK_FORMAT_R16G16B16A16_SFLOAT,VK_IMAGE_USAGE_STORAGE_BIT|VK_IMAGE_USAGE_SAMPLED_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT);};
 auto low=stage(LW,LH),raw=stage(LW,LH),out=stage(W,H);
 auto lr=c.buffer(size_t(LW)*LH*8,VK_BUFFER_USAGE_TRANSFER_DST_BIT),rr=c.buffer(size_t(LW)*LH*8,VK_BUFFER_USAGE_TRANSFER_DST_BIT),orr=c.buffer(size_t(W)*H*8,VK_BUFFER_USAGE_TRANSFER_DST_BIT);
 auto S=VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER,I=VK_DESCRIPTOR_TYPE_STORAGE_IMAGE,B=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
 auto down=c.pipeline(dir+"/downsample-fixed.spv",{S,I},12);
 const bool vector4=std::getenv("DECKBILD_ARCH_VECTOR4")!=nullptr;
 if(vector4&&(N!=32||D!=2))throw std::runtime_error("vector path needs width32/depth2");
 auto infer=c.pipeline(dir+(vector4?"/arch-infer-32-vector4.spv":"/arch-infer-"+std::to_string(N)+"-"+std::to_string(D)+".spv"),{S,B,I},8);
 auto comp=c.pipeline(dir+"/arch-composite.spv",{S,S,S,I},16);
 c.bindImage(down,0,full);c.bindImage(down,1,low,true);
 c.bindImage(infer,0,low);c.bindBuffer(infer,1,wb);c.bindImage(infer,2,raw,true);
 c.bindImage(comp,0,full);c.bindImage(comp,1,low);c.bindImage(comp,2,raw);c.bindImage(comp,3,out,true);
 uint32_t nf=0;vkGetPhysicalDeviceQueueFamilyProperties(c.gpu,&nf,nullptr);std::vector<VkQueueFamilyProperties> families(nf);vkGetPhysicalDeviceQueueFamilyProperties(c.gpu,&nf,families.data());
 const uint32_t bits=families[c.family].timestampValidBits;if(!bits||!std::isfinite(props.limits.timestampPeriod)||props.limits.timestampPeriod<=0)throw std::runtime_error("GPU timestamps unavailable");
 VkQueryPool qp{};VkQueryPoolCreateInfo qc{VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO};qc.queryType=VK_QUERY_TYPE_TIMESTAMP;qc.queryCount=Q*frames;VK(vkCreateQueryPool(c.dev,&qc,nullptr,&qp));
 VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};VK(vkBeginCommandBuffer(c.cmd,&begin));c.upload(full,fb);
 auto init=[&](Image x){c.barrier(x,VK_IMAGE_LAYOUT_UNDEFINED,VK_IMAGE_LAYOUT_GENERAL,0,VK_ACCESS_SHADER_WRITE_BIT,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);};
 for(auto x:{low,raw,out})init(x);
 auto submit=[&](){VK(vkEndCommandBuffer(c.cmd));VkSubmitInfo sub{VK_STRUCTURE_TYPE_SUBMIT_INFO};sub.commandBufferCount=1;sub.pCommandBuffers=&c.cmd;VK(vkQueueSubmit(c.queue,1,&sub,VK_NULL_HANDLE));VK(vkQueueWaitIdle(c.queue));};
 submit();
 auto sampled=[&](Image x){c.barrier(x,VK_IMAGE_LAYOUT_GENERAL,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,VK_ACCESS_SHADER_WRITE_BIT,VK_ACCESS_SHADER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);};
 auto rewrite=[&](Image x){c.barrier(x,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,VK_IMAGE_LAYOUT_GENERAL,VK_ACCESS_SHADER_READ_BIT,VK_ACCESS_SHADER_WRITE_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);};
 uint32_t ds[]={on?1u:0u,1,F},is[]={on?1u:0u,1};struct Settings{uint32_t enabled,sdr,factor;float strength;};Settings cs{on?1u:0u,1,F,1.f};
 VK(vkResetCommandPool(c.dev,c.pool,0));VK(vkBeginCommandBuffer(c.cmd,&begin));vkCmdResetQueryPool(c.cmd,qp,0,Q*frames);
 auto mark=[&](unsigned i,unsigned j){vkCmdWriteTimestamp(c.cmd,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,qp,Q*i+j);if(j<Q-1)vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,0,0,nullptr,0,nullptr,0,nullptr);};
 for(unsigned i=0;i<frames;i++){
    mark(i,0);
    if(i){rewrite(low);rewrite(raw);VkMemoryBarrier b{VK_STRUCTURE_TYPE_MEMORY_BARRIER};b.srcAccessMask=VK_ACCESS_SHADER_WRITE_BIT;b.dstAccessMask=VK_ACCESS_SHADER_WRITE_BIT;vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,0,1,&b,0,nullptr,0,nullptr);}
    c.dispatch(down,ds,12,low);sampled(low);mark(i,1);
    c.dispatch(infer,is,8,raw);sampled(raw);mark(i,2);
    c.dispatch(comp,&cs,16,out);mark(i,3);
 }
 auto copy=[&](Image x,Buffer b,VkImageLayout old,VkAccessFlags access){
    c.barrier(x,old,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,access,VK_ACCESS_TRANSFER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT);c.copyout(x,b);
 };
 copy(low,lr,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,VK_ACCESS_SHADER_READ_BIT|VK_ACCESS_SHADER_WRITE_BIT);
 copy(raw,rr,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,VK_ACCESS_SHADER_READ_BIT|VK_ACCESS_SHADER_WRITE_BIT);
 copy(out,orr,VK_IMAGE_LAYOUT_GENERAL,VK_ACCESS_SHADER_WRITE_BIT);
 VkMemoryBarrier host{VK_STRUCTURE_TYPE_MEMORY_BARRIER};host.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;host.dstAccessMask=VK_ACCESS_HOST_READ_BIT;vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,1,&host,0,nullptr,0,nullptr);submit();
 // All outputs checked finite, alpha preserved; disabled route checked exactly.
 void* ptr;VK(vkMapMemory(c.dev,orr.m,0,orr.n,0,&ptr));auto px=static_cast<uint16_t*>(ptr);
 for(size_t i=0;i<color.size();i++){
    if((px[i]&0x7c00)==0x7c00)throw std::runtime_error("nonfinite output");
    if(i%4==3&&px[i]!=0x3a00)throw std::runtime_error("alpha changed");
    if(!on){unsigned e=(px[i]>>10)&31,m=px[i]&1023;float v=e?std::ldexp(float(1024+m),int(e)-25):std::ldexp(float(m),-24);if(px[i]&0x8000)v=-v;if(v!=color[i])throw std::runtime_error("off not identity");}
 }
 vkUnmapMemory(c.dev,orr.m);
 if(!hw){c.save(lr,outPath+"-low.f16");c.save(rr,outPath+"-raw.f16");c.save(orr,outPath+"-out.f16");}
 std::vector<uint64_t> ts(Q*frames);VK(vkGetQueryPoolResults(c.dev,qp,0,Q*frames,ts.size()*sizeof(uint64_t),ts.data(),sizeof(uint64_t),VK_QUERY_RESULT_64_BIT|VK_QUERY_RESULT_WAIT_BIT));
 uint64_t bitmask=bits>=64?~uint64_t(0):(uint64_t(1)<<bits)-1;
 auto ms=[&](uint64_t a,uint64_t b){return double((b-a)&bitmask)*props.limits.timestampPeriod/1e6;};
 std::array<std::vector<double>,4> t;
 for(unsigned i=warm;i<frames;i++){for(unsigned j=0;j<3;j++)t[j].push_back(ms(ts[Q*i+j],ts[Q*i+j+1]));t[3].push_back(ms(ts[Q*i],ts[Q*i+3]));}
 VkDeviceSize owned=0;VkMemoryRequirements req{};for(auto x:c.images){vkGetImageMemoryRequirements(c.dev,x.i,&req);owned+=req.size;}for(auto b:c.buffers){vkGetBufferMemoryRequirements(c.dev,b.b,&req);owned+=req.size;}
 std::cout<<"architecture_bench_json={\"width\":"<<N<<",\"depth\":"<<D<<",\"factor\":"<<F<<",\"parameters\":"<<count<<",\"full\":["<<W<<","<<H<<"],\"vendor_id\":"<<props.vendorID<<",\"device_id\":"<<props.deviceID<<",\"device_type\":"<<props.deviceType<<",\"hardware_mode\":"<<(hw?"true":"false")<<",\"enabled\":"<<(on?"true":"false")<<",\"samples\":"<<samples<<",\"owned_buffer_image_allocation_bytes\":"<<owned;
 const char* names[]={"downsample","inference","composite","total"};
 for(unsigned j=0;j<4;j++){auto& v=t[j];std::sort(v.begin(),v.end());std::cout<<",\""<<names[j]<<"\":{\"median_ms\":"<<(v[(v.size()-1)/2]+v[v.size()/2])/2<<",\"p95_ms\":"<<v[size_t(std::ceil(.95*v.size()))-1]<<"}";}
 std::cout<<"}\n";
 vkDestroyQueryPool(c.dev,qp,nullptr);return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
