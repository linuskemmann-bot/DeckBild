// Four-stage image pipeline timestamp benchmark; synthetic inputs, no game hook.
#define main deckbild_spatial_test_main
#include "dispatch-test.cpp"
#undef main
int main(int argc,char** argv){try{
 if(argc!=3)throw std::runtime_error("usage: chain-bench build factor(2|4)");
 std::string build=argv[1];uint32_t factor=std::stoul(argv[2]);if(factor!=2&&factor!=4)throw std::runtime_error("unsupported factor");
 constexpr uint32_t W=1280,H=800;uint32_t LW=W/factor,LH=H/factor,N=LW*LH;Context c;
 std::vector<float> color(W*H*4),mask(W*H*4),g(N*4),z(N*4),zero(N*4);
 for(uint32_t y=0;y<H;y++)for(uint32_t x=0;x<W;x++){size_t i=(y*W+x)*4;float u=float(x)/(W-1),v=float(y)/(H-1);color[i]=.3f+.3f*u+.04f*std::sin(12*v);color[i+1]=.2f+.5f*v;color[i+2]=.4f+.1f*std::cos(10*u+v);color[i+3]=1;float m=(u-.5f)*(u-.5f)+(v-.5f)*(v-.5f)<.18f?1:0;for(int k=0;k<4;k++)mask[i+k]=m;}
 for(uint32_t y=0;y<LH;y++)for(uint32_t x=0;x<LW;x++){size_t i=(y*LW+x)*4;float u=float(x)/(LW-1),v=float(y)/(LH-1);bool obj=(u-.5f)*(u-.5f)+(v-.5f)*(v-.5f)<.18f;g[i]=g[i+1]=z[i]=obj?2:6;g[i+2]=obj?-.5f:0;}
 auto input=[&](auto& v,uint32_t w,uint32_t h){return std::pair{c.image(w,h,VK_FORMAT_R32G32B32A32_SFLOAT,VK_IMAGE_USAGE_SAMPLED_BIT|VK_IMAGE_USAGE_TRANSFER_DST_BIT),c.buffer(v.size()*4,VK_BUFFER_USAGE_TRANSFER_SRC_BIT,v.data())};};
 auto [full,fb]=input(color,W,H);auto [valid,mb]=input(mask,W,H);auto [geo,gb]=input(g,LW,LH);auto [depth,zb]=input(z,LW,LH);
 const bool dot4=std::getenv("DECKBILD_DOT4_INFER")!=nullptr;
 const bool scalar=std::getenv("DECKBILD_MIXED_INFER")!=nullptr;
 const bool mixed=dot4||scalar;
 const bool tiled=std::getenv("DECKBILD_TILED_INFER")!=nullptr;
 if((mixed&&tiled)||(dot4&&scalar))throw std::runtime_error("ambiguous inference mode");
 auto weights=read(build+(mixed?"/model-v054-mixed.bin":"/model-v054.bin"),mixed?147:375);
 auto wb=c.buffer(weights.size()*4,VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,weights.data());
 std::cout<<"inference_mode="<<(dot4?"mixed_int8_dot4":mixed?"mixed_int8_scalar":tiled?"tiled_fp32":"baseline_fp32")<<"\n";
 VkFormatProperties fp{};for(auto fmt:{VK_FORMAT_R32G32B32A32_SFLOAT,VK_FORMAT_R16G16B16A16_SFLOAT}){vkGetPhysicalDeviceFormatProperties(c.gpu,fmt,&fp);if(!(fp.optimalTilingFeatures&VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT))throw std::runtime_error("linear filtering unsupported");}
 auto stage=[&](uint32_t w,uint32_t h){return c.image(w,h,VK_FORMAT_R16G16B16A16_SFLOAT,VK_IMAGE_USAGE_STORAGE_BIT|VK_IMAGE_USAGE_SAMPLED_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT|VK_IMAGE_USAGE_TRANSFER_DST_BIT);};
 auto low=stage(LW,LH),raw=stage(LW,LH),out=stage(W,H);std::array<Image,2> hist{stage(LW,LH),stage(LW,LH)};
 std::vector<uint16_t> empty(N*4,0);auto eb=c.buffer(N*8,VK_BUFFER_USAGE_TRANSFER_SRC_BIT,empty.data());
 auto S=VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER,I=VK_DESCRIPTOR_TYPE_STORAGE_IMAGE,B=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
 const bool fixedDown=std::getenv("DECKBILD_FIXED_DOWNSAMPLE")!=nullptr;
 std::cout<<"downsample_mode="<<(fixedDown?"fixed_offsets":"baseline_loop")<<"\n";
 auto down=c.pipeline(build+(fixedDown?"/downsample-fixed.spv":"/downsample.spv"),{S,I},12),infer=c.pipeline(build+(dot4?"/local-infer-dot4.spv":mixed?"/local-infer-mixed.spv":tiled?"/local-infer-tiled.spv":"/local-infer.spv"),{S,B,I},8);
 c.bindImage(down,0,full);c.bindImage(down,1,low,true);c.bindImage(infer,0,low);c.bindBuffer(infer,1,wb);c.bindImage(infer,2,raw,true);
 std::array<Pipe,2> temporal,comp;
 const bool tiledComposite=std::getenv("DECKBILD_TILED_COMPOSITE")!=nullptr;
 std::cout<<"composition_mode="<<(tiledComposite?"shared_mask_tile":"baseline_hybrid")<<"\n";
 for(int k=0;k<2;k++){temporal[k]=c.pipeline(build+"/temporal-image.spv",{S,S,S,S,I},16);comp[k]=c.pipeline(build+(tiledComposite?"/hybrid-composite-tiled.spv":"/hybrid-composite.spv"),{S,S,S,S,I},16);
 c.bindImage(temporal[k],0,raw);c.bindImage(temporal[k],1,hist[1-k]);c.bindImage(temporal[k],2,geo);c.bindImage(temporal[k],3,depth);c.bindImage(temporal[k],4,hist[k],true);
 c.bindImage(comp[k],0,full);c.bindImage(comp[k],1,low,false,true);c.bindImage(comp[k],2,hist[k],false,true);c.bindImage(comp[k],3,valid);c.bindImage(comp[k],4,out,true);}
 uint32_t count=0;vkGetPhysicalDeviceQueueFamilyProperties(c.gpu,&count,nullptr);std::vector<VkQueueFamilyProperties> families(count);vkGetPhysicalDeviceQueueFamilyProperties(c.gpu,&count,families.data());uint32_t bits=families[c.family].timestampValidBits;if(!bits)throw std::runtime_error("No queue timestamp support");
 VkPhysicalDeviceProperties props{};vkGetPhysicalDeviceProperties(c.gpu,&props);
 #ifdef DECKBILD_SPLIT_TIMINGS
 constexpr uint32_t Q=7;
#else
 constexpr uint32_t Q=5;
#endif
 constexpr uint32_t warm=5,samples=30,frames=warm+samples;VkQueryPool qp{};VkQueryPoolCreateInfo qc{VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO};qc.queryType=VK_QUERY_TYPE_TIMESTAMP;qc.queryCount=Q*frames;VK(vkCreateQueryPool(c.dev,&qc,nullptr,&qp));
 auto readback=c.buffer(W*H*8,VK_BUFFER_USAGE_TRANSFER_DST_BIT);
 VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};VK(vkBeginCommandBuffer(c.cmd,&begin));
 c.upload(full,fb);c.upload(valid,mb);c.upload(geo,gb);c.upload(depth,zb);c.upload(hist[1],eb);
 auto init=[&](Image x){c.barrier(x,VK_IMAGE_LAYOUT_UNDEFINED,VK_IMAGE_LAYOUT_GENERAL,0,VK_ACCESS_SHADER_WRITE_BIT,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);};
 auto sampled=[&](Image x){c.barrier(x,VK_IMAGE_LAYOUT_GENERAL,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,VK_ACCESS_SHADER_WRITE_BIT,VK_ACCESS_SHADER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);};
 auto rewrite=[&](Image x){c.barrier(x,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,VK_IMAGE_LAYOUT_GENERAL,VK_ACCESS_SHADER_READ_BIT,VK_ACCESS_SHADER_WRITE_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);};
 init(low);init(raw);init(hist[0]);init(out);vkCmdResetQueryPool(c.cmd,qp,0,Q*frames);
 auto mark=[&](uint32_t i,uint32_t j){vkCmdWriteTimestamp(c.cmd,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,qp,Q*i+j);if(j<Q-1)vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,0,0,nullptr,0,nullptr,0,nullptr);};
 struct Temporal{uint32_t w,h,flags;float weight;};struct Composite{uint32_t on,sdr,mode;float strength;};
 uint32_t ds[]={1,1,factor},is[]={1,1};Composite cs{1,1,2,1};
 for(uint32_t i=0;i<frames;i++){uint32_t k=i%2;mark(i,0);
  if(i){rewrite(low);rewrite(raw);rewrite(hist[k]);VkMemoryBarrier b{VK_STRUCTURE_TYPE_MEMORY_BARRIER};b.srcAccessMask=VK_ACCESS_SHADER_WRITE_BIT;b.dstAccessMask=VK_ACCESS_SHADER_WRITE_BIT;vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,0,1,&b,0,nullptr,0,nullptr);}
  // Diagnostic build adds timestamps only, not additional explicit barriers.
  if constexpr(Q==7)vkCmdWriteTimestamp(c.cmd,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,qp,Q*i+1);
  c.dispatch(down,ds,12,low);
  if constexpr(Q==7)vkCmdWriteTimestamp(c.cmd,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,qp,Q*i+2);
  sampled(low);mark(i,Q-4);
  c.dispatch(infer,is,8,raw);sampled(raw);mark(i,Q-3);
  Temporal ts{LW,LH,i?1u:3u,.65f};c.dispatch(temporal[k],&ts,16,hist[k]);sampled(hist[k]);mark(i,Q-2);
  c.dispatch(comp[k],&cs,16,out);mark(i,Q-1);
 }
 c.barrier(out,VK_IMAGE_LAYOUT_GENERAL,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,VK_ACCESS_SHADER_WRITE_BIT,VK_ACCESS_TRANSFER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT);c.copyout(out,readback);
 VkMemoryBarrier host{VK_STRUCTURE_TYPE_MEMORY_BARRIER};host.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;host.dstAccessMask=VK_ACCESS_HOST_READ_BIT;vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,1,&host,0,nullptr,0,nullptr);
 VK(vkEndCommandBuffer(c.cmd));VkSubmitInfo sub{VK_STRUCTURE_TYPE_SUBMIT_INFO};sub.commandBufferCount=1;sub.pCommandBuffers=&c.cmd;VK(vkQueueSubmit(c.queue,1,&sub,VK_NULL_HANDLE));VK(vkQueueWaitIdle(c.queue));
 void* p;VK(vkMapMemory(c.dev,readback.m,0,readback.n,0,&p));auto px=static_cast<uint16_t*>(p);bool finite=true;for(size_t i=0;i<W*H*4;i++)finite=finite&&((px[i]&0x7c00)!=0x7c00);vkUnmapMemory(c.dev,readback.m);if(!finite)throw std::runtime_error("nonfinite final image");
 std::vector<uint64_t> ts(Q*frames);VK(vkGetQueryPoolResults(c.dev,qp,0,Q*frames,ts.size()*sizeof(uint64_t),ts.data(),sizeof(uint64_t),VK_QUERY_RESULT_64_BIT|VK_QUERY_RESULT_WAIT_BIT));vkDestroyQueryPool(c.dev,qp,nullptr);
 uint64_t bitmask=bits>=64?~uint64_t(0):(uint64_t(1)<<bits)-1;auto ms=[&](uint64_t a,uint64_t b){return double((b-a)&bitmask)*props.limits.timestampPeriod/1e6;};
 std::array<std::vector<double>,8> times;
 for(uint32_t i=warm;i<frames;i++){
  times[0].push_back(ms(ts[Q*i],ts[Q*i+Q-4]));
  for(uint32_t j=1;j<4;j++)times[j].push_back(ms(ts[Q*i+Q-5+j],ts[Q*i+Q-4+j]));
  times[4].push_back(ms(ts[Q*i],ts[Q*i+Q-1]));
  if constexpr(Q==7)for(uint32_t j=0;j<3;j++)times[5+j].push_back(ms(ts[Q*i+j],ts[Q*i+j+1]));
 }
 auto stats=[](std::vector<double> v){std::sort(v.begin(),v.end());std::cout<<"{\"median_ms\":"<<(v[14]+v[15])/2<<",\"p95_ms\":"<<v[28]<<",\"min_ms\":"<<v.front()<<",\"max_ms\":"<<v.back()<<"}";};
 std::cout<<"chain_benchmark_json={\"full\":["<<W<<","<<H<<"],\"low\":["<<LW<<","<<LH<<"],\"device_type\":"<<props.deviceType<<",\"warmup\":"<<warm<<",\"samples\":"<<samples;
 const char* names[]={"downsample_including_reuse_barriers","inference","temporal","hybrid","total"};for(int j=0;j<5;j++){std::cout<<",\""<<names[j]<<"\":";stats(times[j]);}if constexpr(Q==7){
  std::cout<<",\"diagnostic_reuse_barriers\":";stats(times[5]);
  std::cout<<",\"diagnostic_downsample_dispatch\":";stats(times[6]);
  std::cout<<",\"diagnostic_sample_transition\":";stats(times[7]);
 }std::cout<<"}\n";return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
