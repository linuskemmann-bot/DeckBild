#define main deckbild_spatial_test_main
#include "dispatch-test.cpp"
#undef main
int main(int argc,char** argv){try{
 if(argc!=7)throw std::runtime_error("usage: axial-fixture build dir width height hidden mode");
 std::string build=argv[1],dir=argv[2];
 uint32_t W=std::stoul(argv[3]),H=std::stoul(argv[4]),N=std::stoul(argv[5]);int mode=std::stoi(argv[6]);
 if(!W||!H||W>1920||H>1080||(N!=6&&N!=8&&N!=12)||mode<0||mode>7)throw std::runtime_error("invalid arguments");
 Context c;auto S=VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER,I=VK_DESCRIPTOR_TYPE_STORAGE_IMAGE,B=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
 auto full=read(dir+(mode==3?"/invalid.f32":"/full.f32"),size_t(W)*H*4);
 auto weights=read(dir+(mode==2?"/weights-short.f32":"/weights.f32"),17*N+4-(mode==2?1:0));
 auto fb=c.buffer(full.size()*4,VK_BUFFER_USAGE_TRANSFER_SRC_BIT,full.data());
 auto wb=c.buffer(weights.size()*4,VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,weights.data());
 auto src=c.image(W,H,VK_FORMAT_R32G32B32A32_SFLOAT,VK_IMAGE_USAGE_SAMPLED_BIT|VK_IMAGE_USAGE_TRANSFER_DST_BIT);
 auto out=c.image(W,H,VK_FORMAT_R16G16B16A16_SFLOAT,VK_IMAGE_USAGE_STORAGE_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT);
 auto rb=c.buffer(size_t(W)*H*8,VK_BUFFER_USAGE_TRANSFER_DST_BIT);
 auto p=c.pipeline(build+"/nr-axial.spv",{S,B,I},20);
 c.bindImage(p,0,src);c.bindBuffer(p,1,wb);c.bindImage(p,2,out,true);
 struct Settings{uint32_t on,sdr,width;float tone,structure;};
 Settings settings{mode==1?0u:1u,mode==7?0u:1u,N,(mode==5||mode==6)?0.f:1.f,(mode==4||mode==6)?0.f:1.f};
 VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};VK(vkBeginCommandBuffer(c.cmd,&begin));
 c.upload(src,fb);c.barrier(out,VK_IMAGE_LAYOUT_UNDEFINED,VK_IMAGE_LAYOUT_GENERAL,0,VK_ACCESS_SHADER_WRITE_BIT,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);
 c.dispatch(p,&settings,20,out);
 c.barrier(out,VK_IMAGE_LAYOUT_GENERAL,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,VK_ACCESS_SHADER_WRITE_BIT,VK_ACCESS_TRANSFER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT);
 c.copyout(out,rb);VkMemoryBarrier host{VK_STRUCTURE_TYPE_MEMORY_BARRIER};host.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;host.dstAccessMask=VK_ACCESS_HOST_READ_BIT;
 vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,1,&host,0,nullptr,0,nullptr);
 VK(vkEndCommandBuffer(c.cmd));VkSubmitInfo sub{VK_STRUCTURE_TYPE_SUBMIT_INFO};sub.commandBufferCount=1;sub.pCommandBuffers=&c.cmd;
 VK(vkQueueSubmit(c.queue,1,&sub,VK_NULL_HANDLE));VK(vkQueueWaitIdle(c.queue));
 c.save(rb,dir+"/out-"+std::to_string(mode)+".f16");
 std::cout<<"nr_axial_dispatched="<<mode<<" width="<<N<<"\n";return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
