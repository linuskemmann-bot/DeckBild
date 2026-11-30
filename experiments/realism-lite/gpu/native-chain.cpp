// Odd-size native inputs: color and geometry reduction -> inference -> temporal -> hybrid.
// Previous view depth comes from the actual previous reduced geometry image.
#define main deckbild_spatial_test_main
#include "dispatch-test.cpp"
#undef main
int main(int argc,char** argv){try{
 if(argc!=3)throw std::runtime_error("usage: integrated-test build fixture");
 std::string build=argv[1],dir=argv[2];Context c;constexpr uint32_t W=27,H=19,LW=7,LH=5,N=LW*LH;
 auto input=[&](const std::vector<float>& v,uint32_t w,uint32_t h){return std::pair{c.image(w,h,VK_FORMAT_R32G32B32A32_SFLOAT,VK_IMAGE_USAGE_SAMPLED_BIT|VK_IMAGE_USAGE_TRANSFER_DST_BIT),c.buffer(v.size()*4,VK_BUFFER_USAGE_TRANSFER_SRC_BIT,v.data())};};
 auto [full0,fb0]=input(read(dir+"/full0.f32",W*H*4),W,H);auto [full1,fb1]=input(read(dir+"/full1.f32",W*H*4),W,H);
 auto [mask,mb]=input(read(dir+"/mask.f32",W*H*4),W,H);

 auto [geo0,gb0]=input(read(dir+"/geo0.f32",W*H*4),W,H);
 auto [geo1,gb1]=input(read(dir+"/geo1.f32",W*H*4),W,H);
 std::vector<float> zeros(N*4,0);
 auto [empty,eb]=input(zeros,LW,LH);
 auto weights=read(build+"/model-v054.bin",375);auto wb=c.buffer(1500,VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,weights.data());
 VkFormatProperties fp{};for(auto fmt:{VK_FORMAT_R32G32B32A32_SFLOAT,VK_FORMAT_R16G16B16A16_SFLOAT}){vkGetPhysicalDeviceFormatProperties(c.gpu,fmt,&fp);if(!(fp.optimalTilingFeatures&VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT))throw std::runtime_error("linear filtering unsupported");}
 auto stage=[&](uint32_t w,uint32_t h){return c.image(w,h,VK_FORMAT_R16G16B16A16_SFLOAT,VK_IMAGE_USAGE_STORAGE_BIT|VK_IMAGE_USAGE_SAMPLED_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT);};
 std::array<Image,2> fulls{full0,full1},lows{stage(LW,LH),stage(LW,LH)},raw{stage(LW,LH),stage(LW,LH)},history{stage(LW,LH),stage(LW,LH)},out{stage(W,H),stage(W,H)};
 auto geoStage=[&](){return c.image(LW,LH,VK_FORMAT_R32G32B32A32_SFLOAT,VK_IMAGE_USAGE_STORAGE_BIT|VK_IMAGE_USAGE_SAMPLED_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT);};
 std::array<Image,2> nativeGeo{geo0,geo1},geos{geoStage(),geoStage()};
 auto S=VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER,I=VK_DESCRIPTOR_TYPE_STORAGE_IMAGE,B=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
 std::array<Pipe,2> down,reduceGeo,infer,temporal,composite;std::array<Buffer,2> finalRead,historyRead,rawRead,lowRead,geoRead;
 for(int k=0;k<2;k++){
   down[k]=c.pipeline(build+"/downsample-area.spv",{S,I},12);c.bindImage(down[k],0,fulls[k]);c.bindImage(down[k],1,lows[k],true);
   lowRead[k]=c.buffer(N*8,VK_BUFFER_USAGE_TRANSFER_DST_BIT);
   geoRead[k]=c.buffer(N*16,VK_BUFFER_USAGE_TRANSFER_DST_BIT);
   reduceGeo[k]=c.pipeline(build+"/geometry-reduce.spv",{S,I},12);
   c.bindImage(reduceGeo[k],0,nativeGeo[k]);c.bindImage(reduceGeo[k],1,geos[k],true);
   infer[k]=c.pipeline(build+"/local-infer.spv",{S,B,I},8);temporal[k]=c.pipeline(build+"/temporal-image.spv",{S,S,S,S,I},16);composite[k]=c.pipeline(build+"/hybrid-composite.spv",{S,S,S,S,I},16);
   c.bindImage(infer[k],0,lows[k]);c.bindBuffer(infer[k],1,wb);c.bindImage(infer[k],2,raw[k],true);
   c.bindImage(temporal[k],0,raw[k]);c.bindImage(temporal[k],1,k?history[0]:empty);c.bindImage(temporal[k],2,geos[k]);c.bindImage(temporal[k],3,k?geos[0]:empty);c.bindImage(temporal[k],4,history[k],true);
   c.bindImage(composite[k],0,fulls[k]);c.bindImage(composite[k],1,lows[k],false,true);c.bindImage(composite[k],2,history[k],false,true);c.bindImage(composite[k],3,mask);c.bindImage(composite[k],4,out[k],true);
   finalRead[k]=c.buffer(W*H*8,VK_BUFFER_USAGE_TRANSFER_DST_BIT);historyRead[k]=c.buffer(N*8,VK_BUFFER_USAGE_TRANSFER_DST_BIT);rawRead[k]=c.buffer(N*8,VK_BUFFER_USAGE_TRANSFER_DST_BIT);
 }
 VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};VK(vkBeginCommandBuffer(c.cmd,&begin));
 c.upload(full0,fb0);c.upload(full1,fb1);c.upload(mask,mb);c.upload(geo0,gb0);c.upload(geo1,gb1);c.upload(empty,eb);
 auto init=[&](Image x){c.barrier(x,VK_IMAGE_LAYOUT_UNDEFINED,VK_IMAGE_LAYOUT_GENERAL,0,VK_ACCESS_SHADER_WRITE_BIT,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);};
 auto sampled=[&](Image x){c.barrier(x,VK_IMAGE_LAYOUT_GENERAL,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,VK_ACCESS_SHADER_WRITE_BIT,VK_ACCESS_SHADER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);};
 struct Temporal{uint32_t width,height,flags;float weight;};struct Composite{uint32_t on,sdr,mode;float strength;};
 uint32_t settings[2]={1,1};Composite comp{1,1,2,1};
 for(int k=0;k<2;k++){
   init(lows[k]);init(raw[k]);init(history[k]);init(out[k]);init(geos[k]);uint32_t geoSettings[]={1,0,0};c.dispatch(reduceGeo[k],geoSettings,12,geos[k]);sampled(geos[k]);uint32_t reduce[3]={1,1,4};c.dispatch(down[k],reduce,12,lows[k]);sampled(lows[k]);c.dispatch(infer[k],settings,8,raw[k]);sampled(raw[k]);
   Temporal t{LW,LH,k?1u:3u,.65f};c.dispatch(temporal[k],&t,16,history[k]);sampled(history[k]);
   c.dispatch(composite[k],&comp,16,out[k]);
 }
 // Diagnostics only, after BOTH frames and all three passes completed.
 for(int k=0;k<2;k++){
   for(auto pair:{std::pair{lows[k],lowRead[k]},std::pair{raw[k],rawRead[k]},std::pair{history[k],historyRead[k]}}){c.barrier(pair.first,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,VK_ACCESS_SHADER_WRITE_BIT|VK_ACCESS_SHADER_READ_BIT,VK_ACCESS_TRANSFER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT);c.copyout(pair.first,pair.second);}
   c.barrier(geos[k],VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,VK_ACCESS_SHADER_WRITE_BIT|VK_ACCESS_SHADER_READ_BIT,VK_ACCESS_TRANSFER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT);c.copyout(geos[k],geoRead[k]);
   c.barrier(out[k],VK_IMAGE_LAYOUT_GENERAL,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,VK_ACCESS_SHADER_WRITE_BIT,VK_ACCESS_TRANSFER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT);c.copyout(out[k],finalRead[k]);
 }
 VkMemoryBarrier host{VK_STRUCTURE_TYPE_MEMORY_BARRIER};host.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;host.dstAccessMask=VK_ACCESS_HOST_READ_BIT;vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,1,&host,0,nullptr,0,nullptr);
 VK(vkEndCommandBuffer(c.cmd));VkSubmitInfo sub{VK_STRUCTURE_TYPE_SUBMIT_INFO};sub.commandBufferCount=1;sub.pCommandBuffers=&c.cmd;VK(vkQueueSubmit(c.queue,1,&sub,VK_NULL_HANDLE));VK(vkQueueWaitIdle(c.queue));
 for(int k=0;k<2;k++){auto suffix=std::to_string(k)+".f16";c.save(lowRead[k],dir+"/chain-low"+suffix);c.save(rawRead[k],dir+"/chain-raw"+suffix);c.save(historyRead[k],dir+"/chain-history"+suffix);c.save(finalRead[k],dir+"/chain-out"+suffix);c.save(geoRead[k],dir+"/chain-geo"+std::to_string(k)+".f32");}
 std::cout<<"native_chain_frames_dispatched=2\n";return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
