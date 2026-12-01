// Standalone Vulkan 1.1 compute test, not a game hook.
#include <vulkan/vulkan.h>
#include <array>
#include <vector>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <cstring>
#include <cstdint>
#include <string>
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdlib>
#define VK(call) do { VkResult r=(call); if(r!=VK_SUCCESS) throw std::runtime_error(std::string(#call)+": "+std::to_string(r)); } while(0)
struct Buffer { VkBuffer b{}; VkDeviceMemory m{}; VkDeviceSize n{}; };
struct Image { VkImage i{}; VkImageView v{}; VkDeviceMemory m{}; uint32_t w{},h{}; };
struct Pipe { VkDescriptorSetLayout ds{}; VkPipelineLayout layout{}; VkPipeline p{}; VkShaderModule shader{}; VkDescriptorSet set{}; };
struct Context {
 VkInstance inst{}; VkPhysicalDevice gpu{}; VkDevice dev{}; VkQueue queue{}; uint32_t family{}; VkCommandPool pool{}; VkCommandBuffer cmd{}; VkDescriptorPool descriptors{}; VkSampler sampler{},linearSampler{};
 std::vector<Buffer> buffers; std::vector<Image> images; std::vector<Pipe> pipes;
 Context(){
  VkApplicationInfo app{VK_STRUCTURE_TYPE_APPLICATION_INFO}; app.apiVersion=VK_API_VERSION_1_1;
  VkInstanceCreateInfo ci{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};ci.pApplicationInfo=&app;VK(vkCreateInstance(&ci,nullptr,&inst));
  uint32_t n=0;VK(vkEnumeratePhysicalDevices(inst,&n,nullptr));if(!n)throw std::runtime_error("No Vulkan device");std::vector<VkPhysicalDevice> gs(n);VK(vkEnumeratePhysicalDevices(inst,&n,gs.data()));
  bool found=false;bool requireAMD=std::getenv("DECKBILD_REQUIRE_AMD_GPU")!=nullptr;for(auto g:gs){VkPhysicalDeviceProperties candidate{};vkGetPhysicalDeviceProperties(g,&candidate);if(requireAMD&&(candidate.vendorID!=0x1002||(candidate.deviceType!=VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU&&candidate.deviceType!=VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU)))continue;uint32_t count=0;vkGetPhysicalDeviceQueueFamilyProperties(g,&count,nullptr);std::vector<VkQueueFamilyProperties> q(count);vkGetPhysicalDeviceQueueFamilyProperties(g,&count,q.data());VkPhysicalDeviceFeatures f{};vkGetPhysicalDeviceFeatures(g,&f);VkFormatProperties fmt{};vkGetPhysicalDeviceFormatProperties(g,VK_FORMAT_R16G16B16A16_SFLOAT,&fmt);if(!f.shaderStorageImageExtendedFormats || !(fmt.optimalTilingFeatures&VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT) || !(fmt.optimalTilingFeatures&VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT))continue;for(uint32_t i=0;i<count;i++)if(q[i].queueFlags&VK_QUEUE_COMPUTE_BIT){gpu=g;family=i;found=true;break;}if(found)break;}
  if(!found)throw std::runtime_error(requireAMD?"No compatible physical AMD Vulkan GPU; refusing software fallback":"No compatible compute device");
  VkPhysicalDeviceProperties props{};vkGetPhysicalDeviceProperties(gpu,&props);std::cout<<"device="<<props.deviceName<<" type="<<props.deviceType<<"\n";
  std::cout<<"device_identity="<<props.vendorID<<":"<<props.deviceID<<":"<<props.driverVersion<<":"<<props.apiVersion<<"\n";
  float priority=1;VkDeviceQueueCreateInfo qi{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO};qi.queueFamilyIndex=family;qi.queueCount=1;qi.pQueuePriorities=&priority;
  VkPhysicalDeviceFeatures f{};f.shaderStorageImageExtendedFormats=VK_TRUE;
  VkDeviceCreateInfo di{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO};di.queueCreateInfoCount=1;di.pQueueCreateInfos=&qi;di.pEnabledFeatures=&f;
  // Explicit opt-in; Vulkan 1.1 application uses the KHR device extension.
  VkPhysicalDeviceShaderIntegerDotProductFeaturesKHR dot{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_INTEGER_DOT_PRODUCT_FEATURES_KHR};
  const char* dotExtension=VK_KHR_SHADER_INTEGER_DOT_PRODUCT_EXTENSION_NAME;
  if(std::getenv("DECKBILD_DOT4_INFER")){
    uint32_t count=0;VK(vkEnumerateDeviceExtensionProperties(gpu,nullptr,&count,nullptr));
    std::vector<VkExtensionProperties> exts(count);VK(vkEnumerateDeviceExtensionProperties(gpu,nullptr,&count,exts.data()));
    bool supported=false;for(auto& ext:exts)if(!std::strcmp(ext.extensionName,dotExtension))supported=true;
    if(!supported)throw std::runtime_error("DOT4 extension unavailable");
    VkPhysicalDeviceFeatures2 features{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2};features.pNext=&dot;vkGetPhysicalDeviceFeatures2(gpu,&features);
    if(!dot.shaderIntegerDotProduct)throw std::runtime_error("DOT4 feature unavailable");
    VkPhysicalDeviceShaderIntegerDotProductPropertiesKHR propsDot{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_INTEGER_DOT_PRODUCT_PROPERTIES_KHR};
    VkPhysicalDeviceProperties2 props2{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2};props2.pNext=&propsDot;vkGetPhysicalDeviceProperties2(gpu,&props2);
    std::cout<<"dot4_signed_packed_accelerated="<<propsDot.integerDotProduct4x8BitPackedSignedAccelerated<<"\n";
    if(requireAMD&&!propsDot.integerDotProduct4x8BitPackedSignedAccelerated)throw std::runtime_error("hardware DOT4 acceleration not reported");
    di.enabledExtensionCount=1;di.ppEnabledExtensionNames=&dotExtension;di.pNext=&dot;
  }
  VK(vkCreateDevice(gpu,&di,nullptr,&dev));vkGetDeviceQueue(dev,family,0,&queue);
  VkCommandPoolCreateInfo pc{VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO};pc.queueFamilyIndex=family;VK(vkCreateCommandPool(dev,&pc,nullptr,&pool));VkCommandBufferAllocateInfo ca{VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO};ca.commandPool=pool;ca.level=VK_COMMAND_BUFFER_LEVEL_PRIMARY;ca.commandBufferCount=1;VK(vkAllocateCommandBuffers(dev,&ca,&cmd));
  VkDescriptorPoolSize ps[]={{VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER,24},{VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,8},{VK_DESCRIPTOR_TYPE_STORAGE_IMAGE,8}};VkDescriptorPoolCreateInfo dp{VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};dp.maxSets=8;dp.poolSizeCount=3;dp.pPoolSizes=ps;VK(vkCreateDescriptorPool(dev,&dp,nullptr,&descriptors));
  VkSamplerCreateInfo si{VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO};si.magFilter=si.minFilter=VK_FILTER_NEAREST;si.mipmapMode=VK_SAMPLER_MIPMAP_MODE_NEAREST;si.addressModeU=si.addressModeV=si.addressModeW=VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;si.maxLod=0;VK(vkCreateSampler(dev,&si,nullptr,&sampler));
  si.magFilter=si.minFilter=VK_FILTER_LINEAR;VK(vkCreateSampler(dev,&si,nullptr,&linearSampler));
 }
 uint32_t memory(uint32_t bits,VkMemoryPropertyFlags flags){VkPhysicalDeviceMemoryProperties p{};vkGetPhysicalDeviceMemoryProperties(gpu,&p);for(uint32_t i=0;i<p.memoryTypeCount;i++)if((bits&(1u<<i))&&(p.memoryTypes[i].propertyFlags&flags)==flags)return i;throw std::runtime_error("No matching memory");}
 Buffer buffer(VkDeviceSize n,VkBufferUsageFlags usage,const void* initial=nullptr){Buffer b{};b.n=n;VkBufferCreateInfo ci{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};ci.size=n;ci.usage=usage;ci.sharingMode=VK_SHARING_MODE_EXCLUSIVE;VK(vkCreateBuffer(dev,&ci,nullptr,&b.b));VkMemoryRequirements r{};vkGetBufferMemoryRequirements(dev,b.b,&r);VkMemoryAllocateInfo a{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};a.allocationSize=r.size;a.memoryTypeIndex=memory(r.memoryTypeBits,VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);VK(vkAllocateMemory(dev,&a,nullptr,&b.m));VK(vkBindBufferMemory(dev,b.b,b.m,0));if(initial){void* p;VK(vkMapMemory(dev,b.m,0,n,0,&p));memcpy(p,initial,n);vkUnmapMemory(dev,b.m);}buffers.push_back(b);return b;}
 Image image(uint32_t w,uint32_t h,VkFormat format,VkImageUsageFlags usage){Image x{};x.w=w;x.h=h;VkImageCreateInfo ci{VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO};ci.imageType=VK_IMAGE_TYPE_2D;ci.format=format;ci.extent={w,h,1};ci.mipLevels=ci.arrayLayers=1;ci.samples=VK_SAMPLE_COUNT_1_BIT;ci.tiling=VK_IMAGE_TILING_OPTIMAL;ci.usage=usage;ci.sharingMode=VK_SHARING_MODE_EXCLUSIVE;VK(vkCreateImage(dev,&ci,nullptr,&x.i));VkMemoryRequirements r{};vkGetImageMemoryRequirements(dev,x.i,&r);VkMemoryAllocateInfo a{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};a.allocationSize=r.size;a.memoryTypeIndex=memory(r.memoryTypeBits,VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);VK(vkAllocateMemory(dev,&a,nullptr,&x.m));VK(vkBindImageMemory(dev,x.i,x.m,0));VkImageViewCreateInfo vi{VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO};vi.image=x.i;vi.viewType=VK_IMAGE_VIEW_TYPE_2D;vi.format=format;vi.subresourceRange={VK_IMAGE_ASPECT_COLOR_BIT,0,1,0,1};VK(vkCreateImageView(dev,&vi,nullptr,&x.v));images.push_back(x);return x;}
 void barrier(Image x,VkImageLayout old,VkImageLayout next,VkAccessFlags src,VkAccessFlags dst,VkPipelineStageFlags ss,VkPipelineStageFlags ds){VkImageMemoryBarrier b{VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER};b.srcAccessMask=src;b.dstAccessMask=dst;b.oldLayout=old;b.newLayout=next;b.srcQueueFamilyIndex=b.dstQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED;b.image=x.i;b.subresourceRange={VK_IMAGE_ASPECT_COLOR_BIT,0,1,0,1};vkCmdPipelineBarrier(cmd,ss,ds,0,0,nullptr,0,nullptr,1,&b);}
 VkBufferImageCopy region(Image x){VkBufferImageCopy r{};r.imageSubresource={VK_IMAGE_ASPECT_COLOR_BIT,0,0,1};r.imageExtent={x.w,x.h,1};return r;}
 void upload(Image x,Buffer b){barrier(x,VK_IMAGE_LAYOUT_UNDEFINED,VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,0,VK_ACCESS_TRANSFER_WRITE_BIT,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT);auto r=region(x);vkCmdCopyBufferToImage(cmd,b.b,x.i,VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,1,&r);barrier(x,VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,VK_ACCESS_TRANSFER_WRITE_BIT,VK_ACCESS_SHADER_READ_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);}
 void copyout(Image x,Buffer b){auto r=region(x);vkCmdCopyImageToBuffer(cmd,x.i,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,b.b,1,&r);}
 Pipe pipeline(const std::string& path,std::vector<VkDescriptorType> types,uint32_t push){Pipe p{};std::ifstream f(path,std::ios::binary|std::ios::ate);if(!f)throw std::runtime_error("Cannot read "+path);auto n=f.tellg();if(n<=0||n%4)throw std::runtime_error("Bad SPIR-V");std::vector<uint32_t> code(size_t(n)/4);f.seekg(0);f.read(reinterpret_cast<char*>(code.data()),n);VkShaderModuleCreateInfo sm{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};sm.codeSize=size_t(n);sm.pCode=code.data();VK(vkCreateShaderModule(dev,&sm,nullptr,&p.shader));std::vector<VkDescriptorSetLayoutBinding> bs;for(uint32_t i=0;i<types.size();i++)bs.push_back({i,types[i],1,VK_SHADER_STAGE_COMPUTE_BIT,nullptr});VkDescriptorSetLayoutCreateInfo dl{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO};dl.bindingCount=uint32_t(bs.size());dl.pBindings=bs.data();VK(vkCreateDescriptorSetLayout(dev,&dl,nullptr,&p.ds));VkPushConstantRange range{VK_SHADER_STAGE_COMPUTE_BIT,0,push};VkPipelineLayoutCreateInfo pl{VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};pl.setLayoutCount=1;pl.pSetLayouts=&p.ds;pl.pushConstantRangeCount=1;pl.pPushConstantRanges=&range;VK(vkCreatePipelineLayout(dev,&pl,nullptr,&p.layout));VkComputePipelineCreateInfo cp{VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO};cp.layout=p.layout;cp.stage={VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO};cp.stage.stage=VK_SHADER_STAGE_COMPUTE_BIT;cp.stage.module=p.shader;cp.stage.pName="main";VK(vkCreateComputePipelines(dev,VK_NULL_HANDLE,1,&cp,nullptr,&p.p));VkDescriptorSetAllocateInfo da{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO};da.descriptorPool=descriptors;da.descriptorSetCount=1;da.pSetLayouts=&p.ds;VK(vkAllocateDescriptorSets(dev,&da,&p.set));pipes.push_back(p);return p;}
 void bindImage(Pipe p,uint32_t binding,Image x,bool storage=false,bool linear=false){VkDescriptorImageInfo ii{storage?VK_NULL_HANDLE:(linear?linearSampler:sampler),x.v,storage?VK_IMAGE_LAYOUT_GENERAL:VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL};VkWriteDescriptorSet w{VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET};w.dstSet=p.set;w.dstBinding=binding;w.descriptorCount=1;w.descriptorType=storage?VK_DESCRIPTOR_TYPE_STORAGE_IMAGE:VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER;w.pImageInfo=&ii;vkUpdateDescriptorSets(dev,1,&w,0,nullptr);}
 void bindBuffer(Pipe p,uint32_t binding,Buffer b){VkDescriptorBufferInfo bi{b.b,0,b.n};VkWriteDescriptorSet w{VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET};w.dstSet=p.set;w.dstBinding=binding;w.descriptorCount=1;w.descriptorType=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;w.pBufferInfo=&bi;vkUpdateDescriptorSets(dev,1,&w,0,nullptr);}
 void dispatch(Pipe p,const void* settings,uint32_t bytes,Image x){vkCmdBindPipeline(cmd,VK_PIPELINE_BIND_POINT_COMPUTE,p.p);vkCmdBindDescriptorSets(cmd,VK_PIPELINE_BIND_POINT_COMPUTE,p.layout,0,1,&p.set,0,nullptr);vkCmdPushConstants(cmd,p.layout,VK_SHADER_STAGE_COMPUTE_BIT,0,bytes,settings);vkCmdDispatch(cmd,(x.w+7)/8,(x.h+7)/8,1);}
 void save(Buffer b,const std::string& name){void* p;VK(vkMapMemory(dev,b.m,0,b.n,0,&p));std::ofstream f(name,std::ios::binary);f.write(static_cast<const char*>(p),b.n);vkUnmapMemory(dev,b.m);if(!f)throw std::runtime_error("write failed "+name);}
 ~Context(){if(dev){vkDeviceWaitIdle(dev);for(auto p:pipes){vkDestroyPipeline(dev,p.p,nullptr);vkDestroyPipelineLayout(dev,p.layout,nullptr);vkDestroyShaderModule(dev,p.shader,nullptr);}vkDestroyDescriptorPool(dev,descriptors,nullptr);for(auto p:pipes)vkDestroyDescriptorSetLayout(dev,p.ds,nullptr);vkDestroySampler(dev,linearSampler,nullptr);vkDestroySampler(dev,sampler,nullptr);vkDestroyCommandPool(dev,pool,nullptr);for(auto x:images){vkDestroyImageView(dev,x.v,nullptr);vkDestroyImage(dev,x.i,nullptr);vkFreeMemory(dev,x.m,nullptr);}for(auto b:buffers){vkDestroyBuffer(dev,b.b,nullptr);vkFreeMemory(dev,b.m,nullptr);}vkDestroyDevice(dev,nullptr);}if(inst)vkDestroyInstance(inst,nullptr);}
};
std::vector<float> read(const std::string& p,size_t count){std::ifstream f(p,std::ios::binary|std::ios::ate);if(!f||f.tellg()!=std::streamoff(count*4))throw std::runtime_error("bad input "+p);std::vector<float> v(count);f.seekg(0);f.read(reinterpret_cast<char*>(v.data()),count*4);return v;}
int main(int argc,char** argv){try{
 if(argc!=3&&argc!=7)throw std::runtime_error("usage: dispatch-test build fixture [full-width full-height low-width low-height]");
 std::string build=argv[1],dir=argv[2];Context c;
 bool bench=argc==7;
 uint32_t W=19,H=13,LW=7,LH=5;
 if(bench){auto dim=[](const char* s){unsigned long n=std::stoul(s);if(n<1||n>1920)throw std::runtime_error("Invalid benchmark dimension");return uint32_t(n);};W=dim(argv[3]);H=dim(argv[4]);LW=dim(argv[5]);LH=dim(argv[6]);if(LW>W||LH>H)throw std::runtime_error("Low resolution exceeds full size");}
 auto input=[&](const std::string& name,uint32_t w,uint32_t h){auto v=read(dir+"/"+name+".f32",w*h*4);return std::pair{c.image(w,h,VK_FORMAT_R32G32B32A32_SFLOAT,VK_IMAGE_USAGE_SAMPLED_BIT|VK_IMAGE_USAGE_TRANSFER_DST_BIT),c.buffer(v.size()*4,VK_BUFFER_USAGE_TRANSFER_SRC_BIT,v.data())};};
 auto [full,fb]=input("full",W,H);auto [low,lb]=input("low",LW,LH);auto [mask,mb]=input("mask",W,H);
 auto weights=read(build+"/model-v054.bin",375);auto wb=c.buffer(1500,VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,weights.data());
 auto residual=c.image(LW,LH,VK_FORMAT_R16G16B16A16_SFLOAT,VK_IMAGE_USAGE_STORAGE_BIT|VK_IMAGE_USAGE_SAMPLED_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT);
 auto output=c.image(W,H,VK_FORMAT_R16G16B16A16_SFLOAT,VK_IMAGE_USAGE_STORAGE_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT);
 auto rb=c.buffer(LW*LH*8,VK_BUFFER_USAGE_TRANSFER_DST_BIT);std::array<Buffer,5> results;for(auto& b:results)b=c.buffer(W*H*8,VK_BUFFER_USAGE_TRANSFER_DST_BIT);
 auto S=VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER,I=VK_DESCRIPTOR_TYPE_STORAGE_IMAGE,B=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
 bool tiledComposite=std::getenv("DECKBILD_TILED_COMPOSITE")!=nullptr;
 bool hybrid=tiledComposite||std::getenv("DECKBILD_HYBRID_COMPOSITE")!=nullptr;
 bool fast=hybrid||std::getenv("DECKBILD_FAST_COMPOSITE")!=nullptr;
 if(fast){for(auto format:{VK_FORMAT_R32G32B32A32_SFLOAT,VK_FORMAT_R16G16B16A16_SFLOAT}){VkFormatProperties fp{};vkGetPhysicalDeviceFormatProperties(c.gpu,format,&fp);if(!(fp.optimalTilingFeatures&VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT))throw std::runtime_error("Fast mode requires linear filter support");}}
 auto infer=c.pipeline(build+"/local-infer.spv",{S,B,I},8),comp=c.pipeline(build+(tiledComposite?"/hybrid-composite-tiled.spv":hybrid?"/hybrid-composite.spv":fast?"/fast-composite.spv":"/guided-composite.spv"),{S,S,S,S,I},16);
 c.bindImage(infer,0,low);c.bindBuffer(infer,1,wb);c.bindImage(infer,2,residual,true);
 c.bindImage(comp,0,full);c.bindImage(comp,1,low,false,fast);c.bindImage(comp,2,residual,false,fast);c.bindImage(comp,3,mask);c.bindImage(comp,4,output,true);
 VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};VK(vkBeginCommandBuffer(c.cmd,&begin));
 c.upload(full,fb);c.upload(low,lb);c.upload(mask,mb);
 auto init=[&](Image x){c.barrier(x,VK_IMAGE_LAYOUT_UNDEFINED,VK_IMAGE_LAYOUT_GENERAL,0,VK_ACCESS_SHADER_WRITE_BIT,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);};
 init(residual);init(output);uint32_t enabled[2]={1,1};c.dispatch(infer,enabled,8,residual);
 c.barrier(residual,VK_IMAGE_LAYOUT_GENERAL,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,VK_ACCESS_SHADER_WRITE_BIT,VK_ACCESS_TRANSFER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT);c.copyout(residual,rb);
 c.barrier(residual,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,VK_ACCESS_TRANSFER_READ_BIT,VK_ACCESS_SHADER_READ_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);
 struct Settings{uint32_t on,sdr,mode;float strength;};
 Settings settings[]={{1,1,1,1},{1,1,2,1},{0,1,1,1},{1,0,1,1},{1,1,0,1}};
 for(size_t i=0;i<results.size();i++){if(i)c.barrier(output,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,VK_IMAGE_LAYOUT_GENERAL,VK_ACCESS_TRANSFER_READ_BIT,VK_ACCESS_SHADER_WRITE_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);c.dispatch(comp,&settings[i],16,output);c.barrier(output,VK_IMAGE_LAYOUT_GENERAL,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,VK_ACCESS_SHADER_WRITE_BIT,VK_ACCESS_TRANSFER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT);c.copyout(output,results[i]);}
 VkMemoryBarrier host{VK_STRUCTURE_TYPE_MEMORY_BARRIER};host.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;host.dstAccessMask=VK_ACCESS_HOST_READ_BIT;vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,1,&host,0,nullptr,0,nullptr);VK(vkEndCommandBuffer(c.cmd));
 VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO};submit.commandBufferCount=1;submit.pCommandBuffers=&c.cmd;auto start=std::chrono::steady_clock::now();VK(vkQueueSubmit(c.queue,1,&submit,VK_NULL_HANDLE));VK(vkQueueWaitIdle(c.queue));std::cout<<"batch_wall_ms_including_transfers="<<std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count()<<"\n";
 if(!bench){c.save(rb,dir+"/residual.f16");for(size_t i=0;i<results.size();i++)c.save(results[i],dir+"/out"+std::to_string(i)+".f16");return 0;}
 uint32_t count=0;vkGetPhysicalDeviceQueueFamilyProperties(c.gpu,&count,nullptr);std::vector<VkQueueFamilyProperties> families(count);vkGetPhysicalDeviceQueueFamilyProperties(c.gpu,&count,families.data());
 uint32_t bits=families[c.family].timestampValidBits;if(!bits)throw std::runtime_error("Selected queue does not support timestamps");
 VkPhysicalDeviceProperties props{};vkGetPhysicalDeviceProperties(c.gpu,&props);
 constexpr uint32_t warm=5, samples=30, frames=warm+samples;
 VkQueryPool qp{};VkQueryPoolCreateInfo qc{VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO};qc.queryType=VK_QUERY_TYPE_TIMESTAMP;qc.queryCount=3*frames;VK(vkCreateQueryPool(c.dev,&qc,nullptr,&qp));
 VK(vkResetCommandPool(c.dev,c.pool,0));VK(vkBeginCommandBuffer(c.cmd,&begin));
 vkCmdResetQueryPool(c.cmd,qp,0,3*frames);
 c.barrier(output,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,VK_IMAGE_LAYOUT_GENERAL,VK_ACCESS_TRANSFER_READ_BIT,VK_ACCESS_SHADER_WRITE_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);
 for(uint32_t i=0;i<frames;i++){
   c.barrier(residual,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,VK_IMAGE_LAYOUT_GENERAL,VK_ACCESS_SHADER_READ_BIT,VK_ACCESS_SHADER_WRITE_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);
   if(i){VkMemoryBarrier b{VK_STRUCTURE_TYPE_MEMORY_BARRIER};b.srcAccessMask=VK_ACCESS_SHADER_WRITE_BIT;b.dstAccessMask=VK_ACCESS_SHADER_WRITE_BIT;vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,0,1,&b,0,nullptr,0,nullptr);}
   // BOTTOM_OF_PIPE timestamps delimit serialized work; no uploads/readback in measured region.
   vkCmdWriteTimestamp(c.cmd,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,qp,3*i);
   vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,0,0,nullptr,0,nullptr,0,nullptr);
   c.dispatch(infer,enabled,8,residual);
   vkCmdWriteTimestamp(c.cmd,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,qp,3*i+1);
   vkCmdPipelineBarrier(c.cmd,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,0,0,nullptr,0,nullptr,0,nullptr);
   c.barrier(residual,VK_IMAGE_LAYOUT_GENERAL,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,VK_ACCESS_SHADER_WRITE_BIT,VK_ACCESS_SHADER_READ_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT);
   c.dispatch(comp,&settings[1],16,output);
   vkCmdWriteTimestamp(c.cmd,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,qp,3*i+2);
 }
 VK(vkEndCommandBuffer(c.cmd));VK(vkQueueSubmit(c.queue,1,&submit,VK_NULL_HANDLE));VK(vkQueueWaitIdle(c.queue));
 std::vector<uint64_t> ts(3*frames);VK(vkGetQueryPoolResults(c.dev,qp,0,3*frames,ts.size()*sizeof(uint64_t),ts.data(),sizeof(uint64_t),VK_QUERY_RESULT_64_BIT|VK_QUERY_RESULT_WAIT_BIT));vkDestroyQueryPool(c.dev,qp,nullptr);
 uint64_t maskbits=bits>=64?~uint64_t(0):(uint64_t(1)<<bits)-1;
 auto ms=[&](uint64_t a,uint64_t b){return double((b-a)&maskbits)*props.limits.timestampPeriod/1e6;};
 std::vector<double> infer_ms,comp_ms,total_ms;for(uint32_t i=warm;i<frames;i++){auto a=ms(ts[3*i],ts[3*i+1]),b=ms(ts[3*i+1],ts[3*i+2]);infer_ms.push_back(a);comp_ms.push_back(b);total_ms.push_back(a+b);}
 auto stats=[](std::vector<double> v){std::sort(v.begin(),v.end());std::cout<<"{\"median_ms\":"<<(v[14]+v[15])/2<<",\"p95_ms\":"<<v[28]<<",\"min_ms\":"<<v[0]<<",\"max_ms\":"<<v.back()<<"}";};
 std::cout<<"benchmark_json={\"full\":["<<W<<","<<H<<"],\"low\":["<<LW<<","<<LH<<"],\"warmup\":"<<warm<<",\"samples\":"<<samples<<",\"device_type\":"<<props.deviceType<<",\"inference\":";stats(infer_ms);std::cout<<",\"composite_including_barrier\":";stats(comp_ms);std::cout<<",\"total\":";stats(total_ms);std::cout<<"}\n";
 return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
