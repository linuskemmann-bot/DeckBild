// Reuse standalone Vulkan test context, no game integration.
#define main deckbild_spatial_test_main
#include "dispatch-test.cpp"
#undef main
#include <limits>
int main(int argc,char** argv){try{
 if(argc!=2)throw std::runtime_error("usage: temporal-test build");
 Context c;constexpr uint32_t W=7,H=5,N=W*H;using V=std::array<float,4>;
 struct Settings{uint32_t width,height,flags;float weight;};
 std::vector<V> cur(N,{.02f,.02f,.02f,1}),prev(N,{.024f,.024f,.024f,1}),geo(N,{2,2,0,0});std::vector<float> z(N,2);
 constexpr uint32_t center=2*W+3;float nan=std::numeric_limits<float>::quiet_NaN();
 auto make=[&](auto& v){return c.buffer(v.size()*sizeof(v[0]),VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,v.data());};
 auto cb=make(cur),pb=make(prev),gb=make(geo),zb=make(z);auto ob=c.buffer(N*sizeof(V),VK_BUFFER_USAGE_STORAGE_BUFFER_BIT);
 auto p=c.pipeline(std::string(argv[1])+"/temporal-residual.spv",std::vector<VkDescriptorType>(5,VK_DESCRIPTOR_TYPE_STORAGE_BUFFER),16);
 c.bindBuffer(p,0,cb);c.bindBuffer(p,1,pb);c.bindBuffer(p,2,gb);c.bindBuffer(p,3,zb);c.bindBuffer(p,4,ob);
 auto upload=[&](Buffer b,const auto& v){void* ptr;VK(vkMapMemory(c.dev,b.m,0,b.n,0,&ptr));memcpy(ptr,v.data(),b.n);vkUnmapMemory(c.dev,b.m);};
 auto execute=[&](uint32_t flags,float weight){
   upload(cb,cur);upload(pb,prev);upload(gb,geo);upload(zb,z);
   VK(vkResetCommandPool(c.dev,c.pool,0));VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};VK(vkBeginCommandBuffer(c.cmd,&begin));
   VkMemoryBarrier before{VK_STRUCTURE_TYPE_MEMORY_BARRIER};before.srcAccessMask=VK_ACCESS_HOST_WRITE_BIT;before.dstAccessMask=VK_ACCESS_SHADER_READ_BIT;vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_HOST_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,0,1,&before,0,nullptr,0,nullptr);
   Settings set{W,H,flags,weight};Image dimensions{};dimensions.w=W;dimensions.h=H;c.dispatch(p,&set,16,dimensions);
   VkMemoryBarrier after{VK_STRUCTURE_TYPE_MEMORY_BARRIER};after.srcAccessMask=VK_ACCESS_SHADER_WRITE_BIT;after.dstAccessMask=VK_ACCESS_HOST_READ_BIT;vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,1,&after,0,nullptr,0,nullptr);
   VK(vkEndCommandBuffer(c.cmd));VkSubmitInfo sub{VK_STRUCTURE_TYPE_SUBMIT_INFO};sub.commandBufferCount=1;sub.pCommandBuffers=&c.cmd;VK(vkQueueSubmit(c.queue,1,&sub,VK_NULL_HANDLE));VK(vkQueueWaitIdle(c.queue));
   std::vector<V> out(N);void* ptr;VK(vkMapMemory(c.dev,ob.m,0,ob.n,0,&ptr));memcpy(out.data(),ptr,ob.n);vkUnmapMemory(c.dev,ob.m);
   for(auto a:out)for(float v:a)if(!std::isfinite(v))throw std::runtime_error("nonfinite temporal output");return out;
 };
 int passed=0;auto reset=[&](){cur.assign(N,{.02f,.02f,.02f,1});prev.assign(N,{.024f,.024f,.024f,1});geo.assign(N,{2,2,0,0});z.assign(N,2);};
 auto check=[&](const char* name,float expected,uint32_t flags=1,float weight=.65f){auto out=execute(flags,weight);if(std::abs(out[center][0]-expected)>2e-6f)throw std::runtime_error(std::string(name)+" got "+std::to_string(out[center][0])+" expected "+std::to_string(expected));++passed;reset();};
 check("static blend",.02f+.65f*.95f*.004f);
 check("unconfirmed",.02f,0);check("reset",.02f,3);check("generated",.02f,5);check("zero weight",.02f,1,0);check("nan weight",.02f,1,nan);
 z[center]=5;check("depth mismatch",.02f);geo[center][1]=5;z[center]=5;check("expected previous depth",.02f+.65f*.95f*.004f);
 geo[center][2]=100;check("offscreen",.02f);geo[center][2]=nan;check("invalid motion",.02f);
 prev[center][3]=0;check("invalid history",.02f);prev[center][0]=nan;check("nonfinite history",.02f);
 cur[center][3]=0;check("invalid current",0);cur[center][0]=nan;check("nonfinite current",0);
 prev.assign(N,{.14f,.14f,.14f,1});check("large disagreement",.02f);
 prev.assign(N,{.02f,.02f,.02f,1});prev[center+1][0]=.024f;geo[center][2]=1;check("integer motion",.02f+.65f*.95f*.004f);
 prev.assign(N,{.02f,.02f,.02f,1});prev[center+1][0]=.024f;geo[center][2]=.5f;check("fractional motion",.02f+.65f*.975f*.002f);
 geo[center][2]=.5f;prev[center+1][3]=0;check("partial invalid taps",.02f);
 std::cout<<"temporal_gpu_cases_passed="<<passed<<"\n";return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
