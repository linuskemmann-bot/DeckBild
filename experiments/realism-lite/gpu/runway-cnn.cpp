// Standalone common scene CNN Vulkan reference; no game modification.
#define main deckbild_old_dispatch
#include "dispatch-test.cpp"
#undef main
int main(int argc,char** argv){try{
 if(argc!=11&&argc!=13&&argc!=14)throw std::runtime_error("usage: scene-cnn shader input weights output W H channels width blocks factor [dilation1 dilation2 [guard]]");
 const std::string shader=argv[1],out=argv[4];
 uint32_t W=std::stoul(argv[5]),H=std::stoul(argv[6]),Ch=std::stoul(argv[7]),N=std::stoul(argv[8]),B=std::stoul(argv[9]),F=std::stoul(argv[10]);
 if(W<4||H<4||W>1280||H>800||(Ch!=3&&Ch!=11)||(N!=16&&N!=32)||B<1||B>3||(F!=2&&F!=4))throw std::runtime_error("unsupported shape");
 uint32_t d1=argc>=13?std::stoul(argv[11]):1,d2=argc>=13?std::stoul(argv[12]):1;
 if((argc>=13&&B!=2)||d1<1||d1>8||d2<1||d2>8)throw std::runtime_error("unsupported dilation");
 uint32_t guard=argc==14?std::stoul(argv[13]):0;
 if(guard>4||(guard&&Ch!=11)||(guard==4&&(N!=16||B!=2||F!=2)))throw std::runtime_error("unsupported guard");
 const bool compact=guard>=2,pixelCompose=guard>=3,fused=guard==4;
 const uint32_t planes=compact?2:3;
 uint32_t full=W*H,lp=(W/F)*(H/F),size=lp*N;
 uint32_t count=N*Ch+N+B*(N*9+N+N*N+N)+3*N+3;
 uint64_t bytes=4ull*(uint64_t(full)*(Ch+6)+count+uint64_t(planes)*size);
 if(bytes>128ull*1024*1024)throw std::runtime_error("owned memory cap");
 auto x=read(argv[2],size_t(full)*(Ch+3)),k=read(argv[3],count);
 for(float v:x)if(!std::isfinite(v))throw std::runtime_error("bad input");
 for(float v:k)if(!std::isfinite(v)||std::abs(v)>64)throw std::runtime_error("bad weight");
 Context c;auto S=VK_BUFFER_USAGE_STORAGE_BUFFER_BIT;auto D=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
 auto input=c.buffer(x.size()*4,S,x.data()),weights=c.buffer(k.size()*4,S,k.data()),scratch=c.buffer(size_t(size)*planes*4,S),result=c.buffer(size_t(full)*12,S);
 auto p=c.pipeline(shader,{D,D,D,D},48);c.bindBuffer(p,0,input);c.bindBuffer(p,1,weights);c.bindBuffer(p,2,scratch);c.bindBuffer(p,3,result);
 VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
 auto sync=[&](){VkMemoryBarrier b{VK_STRUCTURE_TYPE_MEMORY_BARRIER};b.srcAccessMask=VK_ACCESS_SHADER_WRITE_BIT;b.dstAccessMask=VK_ACCESS_SHADER_READ_BIT|VK_ACCESS_SHADER_WRITE_BIT;vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,0,1,&b,0,nullptr,0,nullptr);};
 auto dispatch=[&](uint32_t mode,uint32_t src,uint32_t aux,uint32_t dst,uint32_t offset,uint32_t enabled,uint32_t n){
   uint32_t args[]={mode,W,H,Ch,N,F,src,aux,dst,offset,enabled,0};
   vkCmdBindPipeline(c.cmd,VK_PIPELINE_BIND_POINT_COMPUTE,p.p);vkCmdBindDescriptorSets(c.cmd,VK_PIPELINE_BIND_POINT_COMPUTE,p.layout,0,1,&p.set,0,nullptr);vkCmdPushConstants(c.cmd,p.layout,VK_SHADER_STAGE_COMPUTE_BIT,0,48,args);vkCmdDispatch(c.cmd,(n+127)/128,1,1);
 };
 // Opt-in standalone timestamp benchmark, not an in-game timing claim.
 const bool timing=std::getenv("DECKBILD_CNN_TIMING")!=nullptr;
 VkQueryPool qp{};uint32_t bits=0;float period=0;
 if(timing){
   uint32_t n=0;vkGetPhysicalDeviceQueueFamilyProperties(c.gpu,&n,nullptr);
   std::vector<VkQueueFamilyProperties> families(n);vkGetPhysicalDeviceQueueFamilyProperties(c.gpu,&n,families.data());
   bits=families.at(c.family).timestampValidBits;
   VkPhysicalDeviceProperties props{};vkGetPhysicalDeviceProperties(c.gpu,&props);period=props.limits.timestampPeriod;
   if(!bits||bits>64||!std::isfinite(period)||period<=0)throw std::runtime_error("invalid timestamp support");
   VkQueryPoolCreateInfo qc{VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO};qc.queryType=VK_QUERY_TYPE_TIMESTAMP;qc.queryCount=2;
   VK(vkCreateQueryPool(c.dev,&qc,nullptr,&qp));
 }
 auto execute=[&](bool on,bool save=true){
   VK(vkResetCommandPool(c.dev,c.pool,0));VK(vkBeginCommandBuffer(c.cmd,&begin));
   if(timing){vkCmdResetQueryPool(c.cmd,qp,0,2);vkCmdWriteTimestamp(c.cmd,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,qp,0);}
   uint32_t active=0,other=fused?size:compact?0:size*2,depth=size,off=0;
   if(on){
     dispatch(0,0,0,active,off,1,size);sync();off+=N*Ch+N;
     for(uint32_t b=0;b<B;b++){
       if(fused){
         dispatch(6,active,b==0?d1:d2,other,off,1,size);sync();
         off+=N*9+N+N*N+N;
       }else{
         dispatch(1,active,b==0?d1:d2,depth,off,1,size);sync();off+=N*9+N;
         dispatch(2,active,depth,other,off,1,size);sync();off+=N*N+N;
       }
       std::swap(active,other);
     }
     if(fused&&active==depth)throw std::runtime_error("fused head aliases active plane");
     dispatch(3,active,0,depth,off,1,lp*3);sync();off+=3*N+3;
     if(off!=count)throw std::runtime_error("weight ABI");
   }
   dispatch(pixelCompose?5:4,depth,guard?1:0,0,0,on?1:0,full*(pixelCompose?1:3));
   if(timing)vkCmdWriteTimestamp(c.cmd,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,qp,1);
   VkMemoryBarrier host{VK_STRUCTURE_TYPE_MEMORY_BARRIER};host.srcAccessMask=VK_ACCESS_SHADER_WRITE_BIT;host.dstAccessMask=VK_ACCESS_HOST_READ_BIT;vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,1,&host,0,nullptr,0,nullptr);
   VK(vkEndCommandBuffer(c.cmd));VkSubmitInfo sub{VK_STRUCTURE_TYPE_SUBMIT_INFO};sub.commandBufferCount=1;sub.pCommandBuffers=&c.cmd;VK(vkQueueSubmit(c.queue,1,&sub,VK_NULL_HANDLE));VK(vkQueueWaitIdle(c.queue));
   if(save)c.save(result,out+(on?"-on.f32":"-off.f32"));
   double ms=0;
   if(timing){
     uint64_t ts[2]{};VK(vkGetQueryPoolResults(c.dev,qp,0,2,sizeof(ts),ts,sizeof(uint64_t),VK_QUERY_RESULT_64_BIT|VK_QUERY_RESULT_WAIT_BIT));
     uint64_t mask=bits==64?~uint64_t(0):(uint64_t(1)<<bits)-1;
     ms=double((ts[1]-ts[0])&mask)*period/1e6;
     if(!std::isfinite(ms)||ms<=0)throw std::runtime_error("invalid GPU timestamp interval");
   }
   return ms;
 };
 execute(true);execute(false);
 if(timing){
   for(int i=0;i<3;i++)execute(true,false);
   for(int i=0;i<20;i++)std::cout<<"cnn_timing_ms="<<execute(true,false)<<"\n";
   vkDestroyQueryPool(c.dev,qp,nullptr);
 }
 std::cout<<"scene_cnn_dispatch=passed parameters="<<count<<" logical_buffer_bytes="<<bytes<<" active_dispatches="<<(fused?B+3:2*B+3)<<" scratch_planes="<<planes<<" compose_invocations="<<full*(pixelCompose?1:3)<<" dimensions="<<W<<"x"<<H<<"\n";return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
