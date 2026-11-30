// Test exact reduction factors and fail-closed invalid inputs through inference.
#define main deckbild_spatial_test_main
#include "dispatch-test.cpp"
#undef main
#include <limits>
int main(int argc,char** argv){try{
 if(argc!=3)throw std::runtime_error("usage: downsample-test build output-dir");
 std::string build=argv[1],dir=argv[2];Context c;constexpr uint32_t W=16,H=12;
 std::vector<float> colors(W*H*4);
 for(uint32_t y=0;y<H;y++)for(uint32_t x=0;x<W;x++){size_t i=(y*W+x)*4;colors[i]=float(x)/W;colors[i+1]=float(y)/H;colors[i+2]=float((x+3*y)%13)/13;colors[i+3]=1;}
 auto broken=colors;broken[(5*W+5)*4]=std::numeric_limits<float>::quiet_NaN();broken[(10*W+14)*4+1]=1.25f;
 auto input=[&](auto& v){return std::pair{c.image(W,H,VK_FORMAT_R32G32B32A32_SFLOAT,VK_IMAGE_USAGE_SAMPLED_BIT|VK_IMAGE_USAGE_TRANSFER_DST_BIT),c.buffer(v.size()*4,VK_BUFFER_USAGE_TRANSFER_SRC_BIT,v.data())};};
 auto [full,fb]=input(colors);auto [bad,bb]=input(broken);
 auto weights=read(build+"/model-v054.bin",375);auto wb=c.buffer(1500,VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,weights.data());
 auto S=VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER,I=VK_DESCRIPTOR_TYPE_STORAGE_IMAGE,B=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
 // Reuse two descriptor sets across serial submissions; no update while in flight.
 auto down=c.pipeline(build+"/downsample.spv",{S,I},12),first=c.pipeline(build+"/downsample-fixed2.spv",{S,I},12),second=c.pipeline(build+"/downsample-fixed2.spv",{S,I},12),infer=c.pipeline(build+"/local-infer.spv",{S,B,I},8);
 struct Case{uint32_t factor,on,sdr,lw,lh;bool broken;};
 Case cases[]={{2,1,1,8,6,false},{4,1,1,4,3,false},{3,1,1,4,3,false},{4,0,1,4,3,false},{4,1,0,4,3,false},{4,1,1,5,3,false},{2,1,1,8,6,true},{4,1,1,4,3,true}};
 for(size_t k=0;k<8;k++){
  auto t=cases[k];auto img=[&](){return c.image(t.lw,t.lh,VK_FORMAT_R16G16B16A16_SFLOAT,VK_IMAGE_USAGE_STORAGE_BIT|VK_IMAGE_USAGE_SAMPLED_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT);};
  auto low=img(),raw=img(),mid=c.image(W/2,H/2,VK_FORMAT_R16G16B16A16_SFLOAT,VK_IMAGE_USAGE_STORAGE_BIT|VK_IMAGE_USAGE_SAMPLED_BIT);auto lb=c.buffer(t.lw*t.lh*8,VK_BUFFER_USAGE_TRANSFER_DST_BIT),rb=c.buffer(t.lw*t.lh*8,VK_BUFFER_USAGE_TRANSFER_DST_BIT);
  c.bindImage(first,0,t.broken?bad:full);c.bindImage(first,1,mid,true);c.bindImage(second,0,mid);c.bindImage(second,1,low,true);
  c.bindImage(down,0,t.broken?bad:full);c.bindImage(down,1,low,true);c.bindImage(infer,0,low);c.bindBuffer(infer,1,wb);c.bindImage(infer,2,raw,true);
  VK(vkResetCommandPool(c.dev,c.pool,0));VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};VK(vkBeginCommandBuffer(c.cmd,&begin));
  if(!k){c.upload(full,fb);c.upload(bad,bb);}
  for(auto a:{low,raw,mid})c.barrier(a,VK_IMAGE_LAYOUT_UNDEFINED,VK_IMAGE_LAYOUT_GENERAL,0,VK_ACCESS_SHADER_WRITE_BIT,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);
  uint32_t ds[]={t.on,t.sdr,t.factor},is[]={1,1};if(t.factor==4){uint32_t half[]={t.on,t.sdr,2};c.dispatch(first,half,12,mid);c.barrier(mid,VK_IMAGE_LAYOUT_GENERAL,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,VK_ACCESS_SHADER_WRITE_BIT,VK_ACCESS_SHADER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);c.dispatch(second,half,12,low);}else c.dispatch(down,ds,12,low);
  c.barrier(low,VK_IMAGE_LAYOUT_GENERAL,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,VK_ACCESS_SHADER_WRITE_BIT,VK_ACCESS_SHADER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);c.dispatch(infer,is,8,raw);
  c.barrier(low,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,VK_ACCESS_SHADER_READ_BIT|VK_ACCESS_SHADER_WRITE_BIT,VK_ACCESS_TRANSFER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT);c.copyout(low,lb);
  c.barrier(raw,VK_IMAGE_LAYOUT_GENERAL,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,VK_ACCESS_SHADER_WRITE_BIT,VK_ACCESS_TRANSFER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT);c.copyout(raw,rb);
  VkMemoryBarrier host{VK_STRUCTURE_TYPE_MEMORY_BARRIER};host.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;host.dstAccessMask=VK_ACCESS_HOST_READ_BIT;vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,1,&host,0,nullptr,0,nullptr);
  VK(vkEndCommandBuffer(c.cmd));VkSubmitInfo sub{VK_STRUCTURE_TYPE_SUBMIT_INFO};sub.commandBufferCount=1;sub.pCommandBuffers=&c.cmd;VK(vkQueueSubmit(c.queue,1,&sub,VK_NULL_HANDLE));VK(vkQueueWaitIdle(c.queue));
  c.save(lb,dir+"/down-"+std::to_string(k)+".f16");c.save(rb,dir+"/raw-"+std::to_string(k)+".f16");
 }
 std::cout<<"downsample_cases_dispatched=8\n";return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
