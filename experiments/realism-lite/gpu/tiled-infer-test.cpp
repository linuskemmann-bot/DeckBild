// Owned Vulkan fixture: unchanged model and arithmetic, compare exact FP16
// storage for normal, odd, tiny, edge and invalid samples. No game injection.
#define main deckbild_spatial_test_main
#include "dispatch-test.cpp"
#undef main
#include <limits>
int main(int argc,char** argv){try{
 if(argc!=2)throw std::runtime_error("usage: tiled-infer-test build");
 std::string build=argv[1];Context c;
 // 6 cases, two descriptor sets each; enlarge only the owned fixture pool.
 vkDestroyDescriptorPool(c.dev,c.descriptors,nullptr);c.descriptors=VK_NULL_HANDLE;
 VkDescriptorPoolSize ps[]={{VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER,32},{VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,32},{VK_DESCRIPTOR_TYPE_STORAGE_IMAGE,32}};
 VkDescriptorPoolCreateInfo dp{VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};dp.maxSets=32;dp.poolSizeCount=3;dp.pPoolSizes=ps;
 VK(vkCreateDescriptorPool(c.dev,&dp,nullptr,&c.descriptors));
 auto weights=read(build+"/model-v054.bin",375);auto wb=c.buffer(1500,VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,weights.data());
 auto S=VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER,I=VK_DESCRIPTOR_TYPE_STORAGE_IMAGE,B=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
 VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
 unsigned cases=0;
 for(unsigned mode=0;mode<6;mode++){
    uint32_t W=mode==0?1:mode==1?16:19,H=mode==0?1:mode==1?16:13;
    uint32_t SW=mode==5?W-1:W;
    std::vector<float> data(size_t(SW)*H*4);
    for(uint32_t y=0;y<H;y++)for(uint32_t x=0;x<SW;x++){
      auto i=(size_t(y)*SW+x)*4;
      data[i]=float((x*13+y*7)%97)/96.f;
      data[i+1]=float((x*5+y*19)%89)/88.f;
      data[i+2]=float((x+y*17)%71)/70.f;data[i+3]=1;
    }
    if(mode==3){data[0]=std::numeric_limits<float>::quiet_NaN();data[(size_t(H-1)*SW+SW-1)*4+1]=1.25f;}
    auto input=c.image(SW,H,VK_FORMAT_R32G32B32A32_SFLOAT,VK_IMAGE_USAGE_SAMPLED_BIT|VK_IMAGE_USAGE_TRANSFER_DST_BIT);
    auto upload=c.buffer(data.size()*4,VK_BUFFER_USAGE_TRANSFER_SRC_BIT,data.data());
    std::array<Image,2> outputs;std::array<Buffer,2> result;
    VK(vkResetCommandPool(c.dev,c.pool,0));VK(vkBeginCommandBuffer(c.cmd,&begin));c.upload(input,upload);
    uint32_t settings[]={mode==4?0u:1u,1u};
    for(int k=0;k<2;k++){
      outputs[k]=c.image(W,H,VK_FORMAT_R16G16B16A16_SFLOAT,VK_IMAGE_USAGE_STORAGE_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT);
      result[k]=c.buffer(size_t(W)*H*8,VK_BUFFER_USAGE_TRANSFER_DST_BIT);
      auto pipe=c.pipeline(build+(k?"/local-infer-tiled.spv":"/local-infer.spv"),{S,B,I},8);
      c.bindImage(pipe,0,input);c.bindBuffer(pipe,1,wb);c.bindImage(pipe,2,outputs[k],true);
      c.barrier(outputs[k],VK_IMAGE_LAYOUT_UNDEFINED,VK_IMAGE_LAYOUT_GENERAL,0,VK_ACCESS_SHADER_WRITE_BIT,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);
      c.dispatch(pipe,settings,8,outputs[k]);
      c.barrier(outputs[k],VK_IMAGE_LAYOUT_GENERAL,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,VK_ACCESS_SHADER_WRITE_BIT,VK_ACCESS_TRANSFER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT);
      c.copyout(outputs[k],result[k]);
    }
    VkMemoryBarrier host{VK_STRUCTURE_TYPE_MEMORY_BARRIER};host.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;host.dstAccessMask=VK_ACCESS_HOST_READ_BIT;
    vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,1,&host,0,nullptr,0,nullptr);
    VK(vkEndCommandBuffer(c.cmd));VkSubmitInfo sub{VK_STRUCTURE_TYPE_SUBMIT_INFO};sub.commandBufferCount=1;sub.pCommandBuffers=&c.cmd;
    VK(vkQueueSubmit(c.queue,1,&sub,VK_NULL_HANDLE));VK(vkQueueWaitIdle(c.queue));
    void *a=nullptr,*b=nullptr;VK(vkMapMemory(c.dev,result[0].m,0,result[0].n,0,&a));VK(vkMapMemory(c.dev,result[1].m,0,result[1].n,0,&b));
    bool identical=std::memcmp(a,b,size_t(result[0].n))==0;
    vkUnmapMemory(c.dev,result[0].m);vkUnmapMemory(c.dev,result[1].m);
    if(!identical)throw std::runtime_error("tiled output differs from baseline case "+std::to_string(mode));
    ++cases;
 }
 std::cout<<"tiled_inference_exact_cases="<<cases<<"\n";return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
