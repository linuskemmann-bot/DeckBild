#pragma once
#include <vulkan/vulkan.h>
#include <cstdint>
#include <cmath>
#include <stdexcept>
#include <vector>

// Owned CI fixture only. Context owns every image, buffer and command pool.
// This slot retains the logical lease until its private submission fence completes.
// Poll never waits; teardown and the bounded fixture wait are NOT game-hook code.
class VulkanFixtureSlot {
    VkDevice dev_; VkQueue queue_; VkFence fence_{}; VkQueryPool queries_{};
    uint32_t bits_=0; double period_=0;
public:
    struct Receipt {
        const void* slot=nullptr;
        uint64_t submitted=0,retired=0,timing=0;
        double gpuMs=0;
        bool pending=false,signaled=false,retained=false,faulted=false,deviceLost=false;
    };
private:
    Receipt r_{};
    void Check(VkResult result) {
        if(result==VK_SUCCESS)return;
        r_.faulted=true;
        if(result==VK_ERROR_DEVICE_LOST)r_.deviceLost=true;
        throw std::runtime_error("Vulkan fixture slot failure");
    }
public:
    VulkanFixtureSlot(VkPhysicalDevice gpu,VkDevice dev,VkQueue queue,uint32_t family):dev_(dev),queue_(queue){
        r_.slot=this;
        uint32_t count=0;vkGetPhysicalDeviceQueueFamilyProperties(gpu,&count,nullptr);
        std::vector<VkQueueFamilyProperties> families(count);
        vkGetPhysicalDeviceQueueFamilyProperties(gpu,&count,families.data());
        if(family>=count)throw std::runtime_error("invalid queue family");
        bits_=families[family].timestampValidBits;
        VkPhysicalDeviceProperties props{};vkGetPhysicalDeviceProperties(gpu,&props);
        period_=props.limits.timestampPeriod;
        if(!bits_||bits_>64||!std::isfinite(period_)||period_<=0)throw std::runtime_error("fixture requires valid Vulkan timestamps");
        VkFenceCreateInfo fc{VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
        Check(vkCreateFence(dev_,&fc,nullptr,&fence_));
        try{
            VkQueryPoolCreateInfo qc{VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO};
            qc.queryType=VK_QUERY_TYPE_TIMESTAMP;qc.queryCount=2;
            Check(vkCreateQueryPool(dev_,&qc,nullptr,&queries_));
        }catch(...){vkDestroyFence(dev_,fence_,nullptr);throw;}
    }
    VulkanFixtureSlot(const VulkanFixtureSlot&)=delete;
    VulkanFixtureSlot& operator=(const VulkanFixtureSlot&)=delete;
    ~VulkanFixtureSlot(){
        if(r_.pending)vkDeviceWaitIdle(dev_); // fixture teardown only
        vkDestroyQueryPool(dev_,queries_,nullptr);vkDestroyFence(dev_,fence_,nullptr);
    }
    Receipt Evidence()const noexcept{return r_;}
    void RecordBegin(VkCommandBuffer cmd){
        if(r_.pending||r_.faulted)throw std::runtime_error("busy fixture slot");
        vkCmdResetQueryPool(cmd,queries_,0,2);
        vkCmdWriteTimestamp(cmd,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,queries_,0);
        vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,0,0,nullptr,0,nullptr,0,nullptr);
    }
    void RecordEnd(VkCommandBuffer cmd){
        vkCmdWriteTimestamp(cmd,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,queries_,1);
        vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT,0,0,nullptr,0,nullptr,0,nullptr);
    }
    void Submit(VkCommandBuffer cmd){
        if(r_.pending||r_.faulted||r_.submitted!=r_.retired||r_.submitted==UINT64_MAX)
            throw std::runtime_error("unsafe fixture reuse");
        Check(vkResetFences(dev_,1,&fence_));
        VkSubmitInfo sub{VK_STRUCTURE_TYPE_SUBMIT_INFO};sub.commandBufferCount=1;sub.pCommandBuffers=&cmd;
        Check(vkQueueSubmit(queue_,1,&sub,fence_));
        ++r_.submitted;r_.pending=r_.signaled=r_.retained=true;
    }
    bool Poll(){
        if(!r_.pending)return !r_.faulted;
        const auto status=vkGetFenceStatus(dev_,fence_);
        if(status==VK_NOT_READY)return false;
        Check(status);
        uint64_t values[4]{};
        const auto result=vkGetQueryPoolResults(dev_,queries_,0,2,sizeof(values),values,2*sizeof(uint64_t),
            VK_QUERY_RESULT_64_BIT|VK_QUERY_RESULT_WITH_AVAILABILITY_BIT);
        if(result!=VK_SUCCESS&&result!=VK_NOT_READY)Check(result);
        if(result==VK_SUCCESS&&values[1]&&values[3]){
            const uint64_t mask=bits_==64?UINT64_MAX:(uint64_t(1)<<bits_)-1;
            const double ms=double((values[2]-values[0])&mask)*period_/1e6;
            if(std::isfinite(ms)&&ms>0){r_.gpuMs=ms;r_.timing=r_.submitted;}
        }
        r_.retired=r_.submitted;r_.pending=r_.retained=false;
        return true;
    }
    void WaitFixture(){Check(vkWaitForFences(dev_,1,&fence_,VK_TRUE,30000000000ull));}
};
