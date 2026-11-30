// Geometry reducer readback; no game or actual FSR resource access.
#define main deckbild_spatial_test_main
#include "dispatch-test.cpp"
#undef main
#include <limits>
int main(int argc,char** argv){try{
 if(argc!=3)throw std::runtime_error("usage: geometry-reduce-test build output-dir");
 std::string build=argv[1],dir=argv[2];Context c;constexpr uint32_t W=17,H=13;
 std::vector<float> base(W*H*4);
 for(uint32_t y=0;y<H;y++)for(uint32_t x=0;x<W;x++){size_t i=(y*W+x)*4;base[i]=2+.001f*x;base[i+1]=2.1f+.001f*y;base[i+2]=2;base[i+3]=-1;}
 auto edge=base;for(uint32_t y=0;y<H;y++)for(uint32_t x=8;x<W;x++){size_t i=(y*W+x)*4;edge[i]+=4;edge[i+1]+=4;}
 auto motion=base;for(uint32_t y=0;y<H;y++)for(uint32_t x=8;x<W;x++)motion[(y*W+x)*4+2]=-3;
 auto broken=base;broken[(5*W+5)*4]=std::numeric_limits<float>::quiet_NaN();broken[(10*W+14)*4+1]=0;
 auto input=[&](auto& v){return std::pair{c.image(W,H,VK_FORMAT_R32G32B32A32_SFLOAT,VK_IMAGE_USAGE_SAMPLED_BIT|VK_IMAGE_USAGE_TRANSFER_DST_BIT),c.buffer(v.size()*4,VK_BUFFER_USAGE_TRANSFER_SRC_BIT,v.data())};};
 auto [plain,pb]=input(base);auto [edges,eb]=input(edge);auto [moves,mb]=input(motion);auto [bad,bb]=input(broken);
 std::array<Image,4> sources{plain,edges,moves,bad};
 auto S=VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER,I=VK_DESCRIPTOR_TYPE_STORAGE_IMAGE;
 auto reduce=c.pipeline(build+"/geometry-reduce.spv",{S,I},12);
 struct Case{uint32_t source,confirmed,reset,lw,lh;};
 Case cases[]={{0,1,0,9,7},{0,1,0,5,4},{1,1,0,5,4},{2,1,0,5,4},{3,1,0,5,4},{0,0,0,5,4},{0,1,1,5,4},{0,1,0,4,4}};
 for(size_t k=0;k<8;k++){
  auto t=cases[k];auto out=c.image(t.lw,t.lh,VK_FORMAT_R32G32B32A32_SFLOAT,VK_IMAGE_USAGE_STORAGE_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT);
  auto ob=c.buffer(t.lw*t.lh*16,VK_BUFFER_USAGE_TRANSFER_DST_BIT);
  c.bindImage(reduce,0,sources[t.source]);c.bindImage(reduce,1,out,true);
  VK(vkResetCommandPool(c.dev,c.pool,0));VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};VK(vkBeginCommandBuffer(c.cmd,&begin));
  if(!k){c.upload(plain,pb);c.upload(edges,eb);c.upload(moves,mb);c.upload(bad,bb);}
  c.barrier(out,VK_IMAGE_LAYOUT_UNDEFINED,VK_IMAGE_LAYOUT_GENERAL,0,VK_ACCESS_SHADER_WRITE_BIT,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);
  uint32_t args[]={t.confirmed,t.reset,0};c.dispatch(reduce,args,12,out);
  c.barrier(out,VK_IMAGE_LAYOUT_GENERAL,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,VK_ACCESS_SHADER_WRITE_BIT,VK_ACCESS_TRANSFER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT);c.copyout(out,ob);
  VkMemoryBarrier host{VK_STRUCTURE_TYPE_MEMORY_BARRIER};host.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;host.dstAccessMask=VK_ACCESS_HOST_READ_BIT;vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,1,&host,0,nullptr,0,nullptr);
  VK(vkEndCommandBuffer(c.cmd));VkSubmitInfo sub{VK_STRUCTURE_TYPE_SUBMIT_INFO};sub.commandBufferCount=1;sub.pCommandBuffers=&c.cmd;VK(vkQueueSubmit(c.queue,1,&sub,VK_NULL_HANDLE));VK(vkQueueWaitIdle(c.queue));
  c.save(ob,dir+"/geo-"+std::to_string(k)+".f32");
 }
 std::cout<<"geometry_cases_dispatched=8\n";return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
