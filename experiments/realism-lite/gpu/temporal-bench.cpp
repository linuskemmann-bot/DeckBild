// Standalone temporal pass benchmark, independent of spatial pipeline.
#define main deckbild_spatial_test_main
#include "dispatch-test.cpp"
#undef main
int main(int argc,char** argv){try{
 if(argc!=4)throw std::runtime_error("usage: temporal-bench build width height");
 auto dimension=[](const char* s){unsigned long v=std::stoul(s);if(v<1||v>1920)throw std::runtime_error("invalid dimension");return uint32_t(v);};
 uint32_t W=dimension(argv[2]),H=dimension(argv[3]),N=W*H;Context c;using V=std::array<float,4>;
 struct Settings{uint32_t width,height,flags;float weight;};Settings cfg{W,H,1,.65f};
 std::vector<V> cur(N),prev(N),geo(N);std::vector<float> z(N);
 for(uint32_t y=0;y<H;y++)for(uint32_t x=0;x<W;x++){uint32_t i=y*W+x;float u=float(x)/W,v=float(y)/H;bool obj=(u-.5f)*(u-.5f)+(v-.5f)*(v-.5f)<.18f;float d=obj?2:6;float t=.02f+.009f*std::sin(u*15+v*9);cur[i]={t,t,t,1};prev[i]={t+.003f,t+.003f,t+.003f,1};geo[i]={d,d,obj?-.5f:0.f,0};z[i]=d;}
 auto make=[&](auto& v){return c.buffer(v.size()*sizeof(v[0]),VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,v.data());};
 auto cb=make(cur),pb=make(prev),gb=make(geo),zb=make(z);auto ob=c.buffer(N*sizeof(V),VK_BUFFER_USAGE_STORAGE_BUFFER_BIT);
 auto p=c.pipeline(std::string(argv[1])+"/temporal-residual.spv",std::vector<VkDescriptorType>(5,VK_DESCRIPTOR_TYPE_STORAGE_BUFFER),16);
 c.bindBuffer(p,0,cb);c.bindBuffer(p,1,pb);c.bindBuffer(p,2,gb);c.bindBuffer(p,3,zb);c.bindBuffer(p,4,ob);
 uint32_t count=0;vkGetPhysicalDeviceQueueFamilyProperties(c.gpu,&count,nullptr);std::vector<VkQueueFamilyProperties> families(count);vkGetPhysicalDeviceQueueFamilyProperties(c.gpu,&count,families.data());uint32_t bits=families[c.family].timestampValidBits;if(!bits)throw std::runtime_error("No queue timestamp support");
 VkPhysicalDeviceProperties props{};vkGetPhysicalDeviceProperties(c.gpu,&props);
 constexpr uint32_t warm=5,samples=30,frames=warm+samples;VkQueryPool qp{};VkQueryPoolCreateInfo qc{VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO};qc.queryType=VK_QUERY_TYPE_TIMESTAMP;qc.queryCount=2*frames;VK(vkCreateQueryPool(c.dev,&qc,nullptr,&qp));
 VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};VK(vkBeginCommandBuffer(c.cmd,&begin));vkCmdResetQueryPool(c.cmd,qp,0,2*frames);
 VkMemoryBarrier host{VK_STRUCTURE_TYPE_MEMORY_BARRIER};host.srcAccessMask=VK_ACCESS_HOST_WRITE_BIT;host.dstAccessMask=VK_ACCESS_SHADER_READ_BIT;vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_HOST_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,0,1,&host,0,nullptr,0,nullptr);
 Image dims{};dims.w=W;dims.h=H;
 for(uint32_t i=0;i<frames;i++){
  if(i){VkMemoryBarrier b{VK_STRUCTURE_TYPE_MEMORY_BARRIER};b.srcAccessMask=VK_ACCESS_SHADER_WRITE_BIT;b.dstAccessMask=VK_ACCESS_SHADER_WRITE_BIT;vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,0,1,&b,0,nullptr,0,nullptr);}
  vkCmdWriteTimestamp(c.cmd,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,qp,2*i);
  vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,0,0,nullptr,0,nullptr,0,nullptr);
  c.dispatch(p,&cfg,16,dims);
  vkCmdWriteTimestamp(c.cmd,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,qp,2*i+1);
 }
 VK(vkEndCommandBuffer(c.cmd));VkSubmitInfo sub{VK_STRUCTURE_TYPE_SUBMIT_INFO};sub.commandBufferCount=1;sub.pCommandBuffers=&c.cmd;VK(vkQueueSubmit(c.queue,1,&sub,VK_NULL_HANDLE));VK(vkQueueWaitIdle(c.queue));
 std::vector<uint64_t> ts(2*frames);VK(vkGetQueryPoolResults(c.dev,qp,0,2*frames,ts.size()*sizeof(uint64_t),ts.data(),sizeof(uint64_t),VK_QUERY_RESULT_64_BIT|VK_QUERY_RESULT_WAIT_BIT));vkDestroyQueryPool(c.dev,qp,nullptr);
 uint64_t mask=bits>=64?~uint64_t(0):(uint64_t(1)<<bits)-1;std::vector<double> times;
 for(uint32_t i=warm;i<frames;i++)times.push_back(double((ts[2*i+1]-ts[2*i])&mask)*props.limits.timestampPeriod/1e6);
 std::sort(times.begin(),times.end());std::cout<<"temporal_benchmark_json={\"width\":"<<W<<",\"height\":"<<H<<",\"device_type\":"<<props.deviceType<<",\"warmup\":"<<warm<<",\"samples\":"<<samples<<",\"buffer_bytes\":"<<uint64_t(N)*68<<",\"median_ms\":"<<(times[14]+times[15])/2<<",\"p95_ms\":"<<times[28]<<",\"min_ms\":"<<times.front()<<",\"max_ms\":"<<times.back()<<"}\n";return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
