// Owned Vulkan fixture for mixed INT8 vs frozen FP32. Independent CPU
// reference checks packed arithmetic and safety on six cases. No game hook.
#define main deckbild_spatial_test_main
#include "dispatch-test.cpp"
#undef main
#include <limits>
static float half(uint16_t x){
 unsigned exponent=(x>>10)&31,m=x&1023;float value=0;
 if(exponent==31)value=m?std::numeric_limits<float>::quiet_NaN():std::numeric_limits<float>::infinity();
 else if(exponent==0)value=std::ldexp(float(m),-24);
 else value=std::ldexp(float(1024+m),int(exponent)-25);
 return x&0x8000?-value:value;
}
static float asfloat(uint32_t x){float y;std::memcpy(&y,&x,4);return y;}
static int byte(uint32_t w,int b){int x=int((w>>(8*b))&255u);return x>=128?x-256:x;}
int main(int argc,char** argv){try{
 if(argc!=2)throw std::runtime_error("usage: mixed-infer-test build");
 std::string build=argv[1];Context c;
 // 6 cases, two descriptor sets each; enlarge only the owned fixture pool.
 vkDestroyDescriptorPool(c.dev,c.descriptors,nullptr);c.descriptors=VK_NULL_HANDLE;
 VkDescriptorPoolSize ps[]={{VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER,32},{VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,32},{VK_DESCRIPTOR_TYPE_STORAGE_IMAGE,32}};
 VkDescriptorPoolCreateInfo dp{VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};dp.maxSets=32;dp.poolSizeCount=3;dp.pPoolSizes=ps;
 VK(vkCreateDescriptorPool(c.dev,&dp,nullptr,&c.descriptors));
 auto weights=read(build+"/model-v054.bin",375);auto wb=c.buffer(1500,VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,weights.data());
 auto packedRaw=read(build+"/model-v054-mixed.bin",147);std::array<uint32_t,147> packed{};
 std::memcpy(packed.data(),packedRaw.data(),588);auto mixed=c.buffer(588,VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,packed.data());
 auto S=VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER,I=VK_DESCRIPTOR_TYPE_STORAGE_IMAGE,B=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
 VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
 unsigned cases=0;double overallMax=0,overallCpu=0;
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
      auto pipe=c.pipeline(build+(k?(std::getenv("DECKBILD_DOT4_INFER")?"/local-infer-dot4.spv":"/local-infer-mixed.spv"):"/local-infer.spv"),{S,B,I},8);
      c.bindImage(pipe,0,input);c.bindBuffer(pipe,1,k?mixed:wb);c.bindImage(pipe,2,outputs[k],true);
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

    auto aa=static_cast<const uint16_t*>(a),bb=static_cast<const uint16_t*>(b);
    double maxErr=0,maxCpu=0,sum=0;size_t validPixels=0;bool ok=true;
    for(uint32_t y=0;y<H;y++)for(uint32_t x=0;x<W;x++){
      const size_t idx=(size_t(y)*W+x)*4;
      bool valid=mode!=4&&SW==W;int q[28]={};int n=0;
      if(valid)for(int dy=-1;dy<=1;dy++)for(int dx=-1;dx<=1;dx++){
        int ix=std::clamp(int(x)+dx,0,int(SW)-1),iy=std::clamp(int(y)+dy,0,int(H)-1);
        for(int k=0;k<3;k++){
          float v=data[(size_t(iy)*SW+ix)*4+k];
          if(!std::isfinite(v)||v<0||v>1){valid=false;q[n++]=0;}
          else q[n++]=int(std::nearbyint((v-.5f)*254.f));
        }
      }
      if(!valid){for(int k=0;k<4;k++)ok=ok&&(aa[idx+k]==0&&bb[idx+k]==0);continue;}
      ok=ok&&(aa[idx+3]==0x3c00&&bb[idx+3]==0x3c00);++validPixels;
      float target[]={asfloat(packed[144]),asfloat(packed[145]),asfloat(packed[146])};
      for(int j=0;j<12;j++){
        int acc=0;for(int z=0;z<28;z++)acc+=q[z]*byte(packed[j*7+z/4],z%4);
        float h=std::max(float(acc)*asfloat(packed[84+j])+asfloat(packed[96+j]),0.f);
        for(int k=0;k<3;k++)target[k]+=h*asfloat(packed[108+k*12+j]);
      }
      for(int k=0;k<3;k++){
        float f0=half(aa[idx+k]),f1=half(bb[idx+k]);
        ok=ok&&std::isfinite(f0)&&std::isfinite(f1);
        double e=std::abs(f0-f1),ce=std::abs(f1-std::clamp(target[k],-.15f,.15f));
        maxErr=std::max(maxErr,e);maxCpu=std::max(maxCpu,ce);sum+=e;
      }
    }
    vkUnmapMemory(c.dev,result[0].m);vkUnmapMemory(c.dev,result[1].m);
    if(!ok||maxCpu>.00025||maxErr>.015||(validPixels&&sum/(validPixels*3)>.003))
        throw std::runtime_error("mixed parity/safety failure case "+std::to_string(mode));
    overallMax=std::max(overallMax,maxErr);overallCpu=std::max(overallCpu,maxCpu);
    std::cout<<"mixed_case="<<mode<<" valid_pixels="<<validPixels<<" max_fp32_error="<<maxErr<<" max_cpu_error="<<maxCpu<<"\n";
    ++cases;
 }
 std::cout<<"mixed_inference_cases_passed="<<cases<<" max_fp32_error="<<overallMax<<" max_cpu_error="<<overallCpu<<"\n";return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
