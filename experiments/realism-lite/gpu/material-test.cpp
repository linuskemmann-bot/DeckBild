// Standalone opt-in material protection verification, never touches game state.
#define main deckbild_spatial_test_main
#include "dispatch-test.cpp"
#undef main
#include <limits>
int main(int argc,char** argv){try{
 if(argc!=3)throw std::runtime_error("usage: material-test build fixture");
 std::string build=argv[1],dir=argv[2];Context c;constexpr uint32_t W=19,H=13,LW=7,LH=5;
 auto input=[&](const std::vector<float>& v,uint32_t w,uint32_t h){return std::pair{c.image(w,h,VK_FORMAT_R32G32B32A32_SFLOAT,VK_IMAGE_USAGE_SAMPLED_BIT|VK_IMAGE_USAGE_TRANSFER_DST_BIT),c.buffer(v.size()*4,VK_BUFFER_USAGE_TRANSFER_SRC_BIT,v.data())};};
 auto [full,fb]=input(read(dir+"/full.f32",W*H*4),W,H);auto [low,lb]=input(read(dir+"/low.f32",LW*LH*4),LW,LH);auto [mask,mb]=input(read(dir+"/mask.f32",W*H*4),W,H);
 std::vector<float> material(W*H*4,0);float values[]={0,.1f,.2f,.3f,.4f,.5f,1,-1,2,std::numeric_limits<float>::quiet_NaN(),std::numeric_limits<float>::infinity()};
 for(uint32_t y=0;y<H;y++)for(uint32_t x=0;x<W;x++)material[(y*W+x)*4]=values[(x+y)%11];
 auto [metal,mt]=input(material,W,H);auto [wrong,wt]=input(std::vector<float>(4,0),1,1);
 auto weights=read(build+"/model-v054.bin",375);auto wb=c.buffer(1500,VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,weights.data());
 auto residual=c.image(LW,LH,VK_FORMAT_R16G16B16A16_SFLOAT,VK_IMAGE_USAGE_STORAGE_BIT|VK_IMAGE_USAGE_SAMPLED_BIT);
 auto output=c.image(W,H,VK_FORMAT_R16G16B16A16_SFLOAT,VK_IMAGE_USAGE_STORAGE_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT);
 auto S=VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER,I=VK_DESCRIPTOR_TYPE_STORAGE_IMAGE,B=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
 VkFormatProperties fp{};for(auto fmt:{VK_FORMAT_R32G32B32A32_SFLOAT,VK_FORMAT_R16G16B16A16_SFLOAT}){vkGetPhysicalDeviceFormatProperties(c.gpu,fmt,&fp);if(!(fp.optimalTilingFeatures&VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT))throw std::runtime_error("linear filtering unsupported");}
 auto infer=c.pipeline(build+"/local-infer.spv",{S,B,I},8),baseline=c.pipeline(build+"/hybrid-composite.spv",{S,S,S,S,I},16),protectedPipe=c.pipeline(build+"/material-composite.spv",{S,S,S,S,I,S},20),wrongPipe=c.pipeline(build+"/material-composite.spv",{S,S,S,S,I,S},20);
 c.bindImage(infer,0,low);c.bindBuffer(infer,1,wb);c.bindImage(infer,2,residual,true);
 for(auto p:{baseline,protectedPipe,wrongPipe}){c.bindImage(p,0,full);c.bindImage(p,1,low,false,true);c.bindImage(p,2,residual,false,true);c.bindImage(p,3,mask);c.bindImage(p,4,output,true);}
 c.bindImage(protectedPipe,5,metal);c.bindImage(wrongPipe,5,wrong);
 std::array<Buffer,5> out;for(auto& b:out)b=c.buffer(W*H*8,VK_BUFFER_USAGE_TRANSFER_DST_BIT);
 VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};VK(vkBeginCommandBuffer(c.cmd,&begin));
 c.upload(full,fb);c.upload(low,lb);c.upload(mask,mb);c.upload(metal,mt);c.upload(wrong,wt);
 auto init=[&](Image x){c.barrier(x,VK_IMAGE_LAYOUT_UNDEFINED,VK_IMAGE_LAYOUT_GENERAL,0,VK_ACCESS_SHADER_WRITE_BIT,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);};
 init(residual);init(output);uint32_t enabled[2]={1,1};c.dispatch(infer,enabled,8,residual);
 c.barrier(residual,VK_IMAGE_LAYOUT_GENERAL,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,VK_ACCESS_SHADER_WRITE_BIT,VK_ACCESS_SHADER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);
 struct Settings{uint32_t on,sdr,mode;float strength;uint32_t confirmed;};
 for(size_t k=0;k<out.size();k++){
  if(k)c.barrier(output,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,VK_IMAGE_LAYOUT_GENERAL,VK_ACCESS_TRANSFER_READ_BIT,VK_ACCESS_SHADER_WRITE_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);
  Settings settings{1,1,2,1,k==2?0u:1u};if(k==4)settings.sdr=0;
  auto p=k==0?baseline:k==3?wrongPipe:protectedPipe;c.dispatch(p,&settings,k==0?16:20,output);
  c.barrier(output,VK_IMAGE_LAYOUT_GENERAL,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,VK_ACCESS_SHADER_WRITE_BIT,VK_ACCESS_TRANSFER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT);c.copyout(output,out[k]);
 }
 VkMemoryBarrier host{VK_STRUCTURE_TYPE_MEMORY_BARRIER};host.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;host.dstAccessMask=VK_ACCESS_HOST_READ_BIT;vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,1,&host,0,nullptr,0,nullptr);
 VK(vkEndCommandBuffer(c.cmd));VkSubmitInfo sub{VK_STRUCTURE_TYPE_SUBMIT_INFO};sub.commandBufferCount=1;sub.pCommandBuffers=&c.cmd;VK(vkQueueSubmit(c.queue,1,&sub,VK_NULL_HANDLE));VK(vkQueueWaitIdle(c.queue));
 for(size_t k=0;k<out.size();k++)c.save(out[k],dir+"/material-out"+std::to_string(k)+".f16");
 std::cout<<"material_cases_dispatched=5\n";return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
