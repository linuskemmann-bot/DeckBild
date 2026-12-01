// Odd-size native inputs: color and geometry reduction -> inference -> temporal -> hybrid.
// Previous view depth comes from the actual previous reduced geometry image.
#define main deckbild_spatial_test_main
#include "dispatch-test.cpp"
#undef main
#include "native-chain-fence.h"
#include "../architecture/slot-completion-v1.h"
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
 VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
 auto init=[&](Image x){c.barrier(x,VK_IMAGE_LAYOUT_UNDEFINED,VK_IMAGE_LAYOUT_GENERAL,0,VK_ACCESS_SHADER_WRITE_BIT,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);};
 auto sampled=[&](Image x){c.barrier(x,VK_IMAGE_LAYOUT_GENERAL,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,VK_ACCESS_SHADER_WRITE_BIT,VK_ACCESS_SHADER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);};
 struct Temporal{uint32_t width,height,flags;float weight;};struct Composite{uint32_t on,sdr,mode;float strength;};
 uint32_t settings[2]={1,1};Composite comp{1,1,2,1};
 // All evidence below is for this owned synthetic CI fixture, not a game.
 namespace n=deckbild::neural;
 n::SessionGuard guard;n::SlotCompletion completion;VulkanFixtureSlot slot(c.gpu,c.dev,c.queue,c.family);
 if(!guard.Begin(1))throw std::runtime_error("fixture session start");
 for(uint64_t i=1;i<=120;i++)guard.Presented(1,i,true);
 n::Capabilities caps{};caps.verifiedBackend=caps.authorizedModel=caps.hardwareMeasured=caps.sdr=caps.sceneModel=caps.preUpscale=true;
 caps.maxModel={LW,LH};caps.peakBytes=64ull*1024*1024;
 n::Policy policy{};policy.mode=n::Mode::SceneModel;policy.explicitConsent=policy.runtimeApproved=policy.externalFGOff=true;
 policy.availableBytes=128ull*1024*1024;policy.correctionBudgetMs=4;policy.measuredP95Ms=1;
 for(int k=0;k<2;k++){
   n::Frame frame{};frame.session=1;frame.frame=121+k;frame.render=frame.input=frame.output={W,H};frame.model={LW,LH};
   frame.kind=n::FrameKind::Native;frame.stage=n::Stage::PreUpscaleScene;frame.encoding=n::Encoding::SdrCode;
   frame.encodingVerified=frame.ownershipVerified=frame.queueVerified=frame.statesVerified=frame.lifetimeVerified=frame.colorReadable=frame.preUIVerified=true;
   auto ticket=guard.Admit(frame,caps,policy);if(!ticket)throw std::runtime_error("fixture ticket denied");
   auto before=slot.Evidence();
   if(k)VK(vkResetCommandPool(c.dev,c.pool,0));
   VK(vkBeginCommandBuffer(c.cmd,&begin));
   if(!k){c.upload(full0,fb0);c.upload(full1,fb1);c.upload(mask,mb);c.upload(geo0,gb0);c.upload(geo1,gb1);c.upload(empty,eb);}
   slot.RecordBegin(c.cmd);
   init(lows[k]);init(raw[k]);init(history[k]);init(out[k]);init(geos[k]);uint32_t geoSettings[]={1,0,0};c.dispatch(reduceGeo[k],geoSettings,12,geos[k]);sampled(geos[k]);uint32_t reduce[3]={1,1,4};c.dispatch(down[k],reduce,12,lows[k]);sampled(lows[k]);c.dispatch(infer[k],settings,8,raw[k]);sampled(raw[k]);
   Temporal t{LW,LH,k?1u:3u,.65f};c.dispatch(temporal[k],&t,16,history[k]);sampled(history[k]);
   c.dispatch(composite[k],&comp,16,out[k]);slot.RecordEnd(c.cmd);
   VK(vkEndCommandBuffer(c.cmd));slot.Submit(c.cmd);
   const auto pending=slot.Evidence();
   if(!completion.Bind(guard,ticket,before,pending)||completion.Poll(guard,pending)||!guard.InFlight())
       throw std::runtime_error("Vulkan fixture pending receipt");
   if(!slot.Poll()){slot.WaitFixture();if(!slot.Poll())throw std::runtime_error("fixture fence did not retire");}
   const auto done=slot.Evidence();
   if(done.retired!=uint64_t(k+1)||done.timing!=done.retired||!completion.Poll(guard,done)||guard.InFlight()||
      completion.Poll(guard,done)||guard.Stopped())throw std::runtime_error("Vulkan fixture exact completion");
   std::cout<<"vulkan_fixture_frame="<<k<<" gpu_ms="<<done.gpuMs<<" exact_fence=1 fixture_policy=1\n";
 }
 // Diagnostics only, after BOTH separately fenced frames. No reuse while pending.
 VK(vkResetCommandPool(c.dev,c.pool,0));VK(vkBeginCommandBuffer(c.cmd,&begin));
 slot.RecordBegin(c.cmd);
 for(int k=0;k<2;k++){
   for(auto pair:{std::pair{lows[k],lowRead[k]},std::pair{raw[k],rawRead[k]},std::pair{history[k],historyRead[k]}}){c.barrier(pair.first,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,VK_ACCESS_SHADER_WRITE_BIT|VK_ACCESS_SHADER_READ_BIT,VK_ACCESS_TRANSFER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT);c.copyout(pair.first,pair.second);}
   c.barrier(geos[k],VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,VK_ACCESS_SHADER_WRITE_BIT|VK_ACCESS_SHADER_READ_BIT,VK_ACCESS_TRANSFER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT);c.copyout(geos[k],geoRead[k]);
   c.barrier(out[k],VK_IMAGE_LAYOUT_GENERAL,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,VK_ACCESS_SHADER_WRITE_BIT,VK_ACCESS_TRANSFER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT);c.copyout(out[k],finalRead[k]);
 }
 VkMemoryBarrier host{VK_STRUCTURE_TYPE_MEMORY_BARRIER};host.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;host.dstAccessMask=VK_ACCESS_HOST_READ_BIT;vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,1,&host,0,nullptr,0,nullptr);
 slot.RecordEnd(c.cmd);VK(vkEndCommandBuffer(c.cmd));slot.Submit(c.cmd);slot.WaitFixture();
 if(!slot.Poll())throw std::runtime_error("fixture diagnostic fence incomplete");
 for(int k=0;k<2;k++){auto suffix=std::to_string(k)+".f16";c.save(lowRead[k],dir+"/chain-low"+suffix);c.save(rawRead[k],dir+"/chain-raw"+suffix);c.save(historyRead[k],dir+"/chain-history"+suffix);c.save(finalRead[k],dir+"/chain-out"+suffix);c.save(geoRead[k],dir+"/chain-geo"+std::to_string(k)+".f32");}
 std::cout<<"vulkan_session_guard_fixture_verified=2\n";
 std::cout<<"native_chain_frames_dispatched=2\n";return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
