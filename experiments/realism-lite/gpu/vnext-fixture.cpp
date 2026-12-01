// Real GPU dispatch on an owned Vulkan fixture, never a game hook.
#define main deckbild_spatial_test_main
#include "dispatch-test.cpp"
#undef main
int main(int argc,char** argv){try{
 if(argc!=4&&argc!=7)throw std::runtime_error("usage: vnext-fixture build fixtures mode [width height local]");
 std::string build=argv[1],dir=argv[2];int mode=std::stoi(argv[3]);
 if(mode<0||mode>4)throw std::runtime_error("bad mode");
 const bool local=argc==7&&std::string(argv[6])=="local";
 if(argc==7&&!local)throw std::runtime_error("unknown variant");
 uint32_t W=local?std::stoul(argv[4]):64,H=local?std::stoul(argv[5]):48;
 if(!W||!H||W>1920||H>1080||W%4||H%4)throw std::runtime_error("invalid extent");
 uint32_t LW=W/2,LH=H/2,CW=LW/2,CH=LH/2;
 Context c;
 auto input=[&](const std::string& n,uint32_t w,uint32_t h){
   auto v=read(dir+"/"+n+".f32",size_t(w)*h*4);
   return std::pair{c.image(w,h,VK_FORMAT_R32G32B32A32_SFLOAT,VK_IMAGE_USAGE_SAMPLED_BIT|VK_IMAGE_USAGE_TRANSFER_DST_BIT),c.buffer(v.size()*4,VK_BUFFER_USAGE_TRANSFER_SRC_BIT,v.data())};
 };
 auto [full,fb]=input("full",W,H);
 auto [low,lb]=input(mode==3?"low-invalid":"low",LW,LH);
 auto [mask,mb]=input(mode==4?"all-valid":"mask",W,H);
 size_t count=(local?388:644)-(mode==2?1:0);auto weights=read(dir+"/weights-"+std::to_string(count)+".f32",count);
 auto wb=c.buffer(count*4,VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,weights.data());
 auto stage=[&](uint32_t w,uint32_t h,VkFormat format){return c.image(w,h,format,VK_IMAGE_USAGE_STORAGE_BIT|VK_IMAGE_USAGE_SAMPLED_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT);};
 auto a=stage(CW,CH,VK_FORMAT_R32G32B32A32_SFLOAT),b=stage(CW,CH,VK_FORMAT_R32G32B32A32_SFLOAT);
 auto raw=stage(LW,LH,VK_FORMAT_R16G16B16A16_SFLOAT),out=stage(W,H,VK_FORMAT_R16G16B16A16_SFLOAT);
 auto rr=c.buffer(size_t(LW)*LH*8,VK_BUFFER_USAGE_TRANSFER_DST_BIT),rb=c.buffer(size_t(W)*H*8,VK_BUFFER_USAGE_TRANSFER_DST_BIT);
 auto S=VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER,I=VK_DESCRIPTOR_TYPE_STORAGE_IMAGE,B=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
 Pipe coarse{},infer{};
 if(local){
   infer=c.pipeline(build+(std::getenv("DECKBILD_VNEXT_VECTOR4")?"/vnext-local-detail-vector4.spv":"/vnext-local-detail.spv"),{S,B,I},8);
   c.bindImage(infer,0,low);c.bindBuffer(infer,1,wb);c.bindImage(infer,2,raw,true);
 }else{
   coarse=c.pipeline(build+"/vnext-context.spv",{S,B,I,I},8);
   infer=c.pipeline(build+"/vnext-infer.spv",{S,S,S,B,I},8);
   c.bindImage(coarse,0,low);c.bindBuffer(coarse,1,wb);c.bindImage(coarse,2,a,true);c.bindImage(coarse,3,b,true);
   c.bindImage(infer,0,low);c.bindImage(infer,1,a);c.bindImage(infer,2,b);c.bindBuffer(infer,3,wb);c.bindImage(infer,4,raw,true);
 }
 auto comp=c.pipeline(build+(std::getenv("DECKBILD_VNEXT_FAST_RGB")?"/vnext-composite-rgb-fast.spv":std::getenv("DECKBILD_VNEXT_TILED_RGB")?"/vnext-composite-rgb-tiled.spv":"/vnext-composite.spv"),{S,S,S,S,I},16);
 c.bindImage(comp,0,full);c.bindImage(comp,1,low);c.bindImage(comp,2,raw);c.bindImage(comp,3,mask);c.bindImage(comp,4,out,true);
 VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};VK(vkBeginCommandBuffer(c.cmd,&begin));
 c.upload(full,fb);c.upload(low,lb);c.upload(mask,mb);
 auto init=[&](Image x){c.barrier(x,VK_IMAGE_LAYOUT_UNDEFINED,VK_IMAGE_LAYOUT_GENERAL,0,VK_ACCESS_SHADER_WRITE_BIT,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);};
 auto sampled=[&](Image x){c.barrier(x,VK_IMAGE_LAYOUT_GENERAL,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,VK_ACCESS_SHADER_WRITE_BIT,VK_ACCESS_SHADER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);};
 for(auto x:{a,b,raw,out})init(x);
 uint32_t on=mode==1?0u:1u,settings[]={on,1};
 if(!local){c.dispatch(coarse,settings,8,a);sampled(a);sampled(b);}
 c.dispatch(infer,settings,8,raw);sampled(raw);
 struct Settings{uint32_t on,sdr,mode;float strength;};Settings cs{on,1,std::getenv("DECKBILD_RGB_TEXTURE_GUARD")?3u:2u,1.0f};
 c.dispatch(comp,&cs,16,out);
 c.barrier(raw,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,VK_ACCESS_SHADER_READ_BIT|VK_ACCESS_SHADER_WRITE_BIT,VK_ACCESS_TRANSFER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT);
 c.copyout(raw,rr);
 c.barrier(out,VK_IMAGE_LAYOUT_GENERAL,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,VK_ACCESS_SHADER_WRITE_BIT,VK_ACCESS_TRANSFER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT);
 c.copyout(out,rb);
 VkMemoryBarrier host{VK_STRUCTURE_TYPE_MEMORY_BARRIER};host.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;host.dstAccessMask=VK_ACCESS_HOST_READ_BIT;
 vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,1,&host,0,nullptr,0,nullptr);
 VK(vkEndCommandBuffer(c.cmd));VkSubmitInfo sub{VK_STRUCTURE_TYPE_SUBMIT_INFO};sub.commandBufferCount=1;sub.pCommandBuffers=&c.cmd;
 VK(vkQueueSubmit(c.queue,1,&sub,VK_NULL_HANDLE));VK(vkQueueWaitIdle(c.queue));
 c.save(rr,dir+"/raw-"+std::to_string(mode)+".f16");c.save(rb,dir+"/out-"+std::to_string(mode)+".f16");
 std::cout<<"vnext_case_dispatched="<<mode<<"\n";return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
