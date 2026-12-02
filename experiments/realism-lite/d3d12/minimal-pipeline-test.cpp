#include <windows.h>
#include <dxgi1_6.h>
#include <d3d12.h>
#include <d3d12sdklayers.h>
#include <iostream>
#include "pipeline-factory.h"
using Microsoft::WRL::ComPtr;
int main(){try{
 ComPtr<ID3D12Debug> debug;realism::Check(D3D12GetDebugInterface(IID_PPV_ARGS(&debug)));debug->EnableDebugLayer();
 ComPtr<IDXGIFactory4> factory;realism::Check(CreateDXGIFactory1(IID_PPV_ARGS(&factory)));
 ComPtr<IDXGIAdapter> warp;realism::Check(factory->EnumWarpAdapter(IID_PPV_ARGS(&warp)));
 ComPtr<ID3D12Device> dev;realism::Check(D3D12CreateDevice(warp.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&dev)));
 auto count=[](const realism::Pipelines& p){return int(bool(p.area))+int(bool(p.infer))+int(bool(p.composite))+int(bool(p.hdrArea))+int(bool(p.hdrComposite))+int(bool(p.presentationPreview))+int(bool(p.scrgbPresentation))+int(bool(p.pqArea))+int(bool(p.pqPresentation));};
 auto check=[&](const realism::Pipelines& p){if(count(p)!=3||!p.root||!p.weights||p.weights->GetDesc().Width!=1500)throw std::runtime_error("pipeline contract");};
 {auto p=realism::CreateAxialPresentationPipelines(dev.Get());check(p);if(!p.area||!p.infer||!p.presentationPreview)throw std::runtime_error("SDR route");}
 {auto p=realism::CreateHdrDirectPipelines(dev.Get(),false);check(p);if(!p.hdrArea||!p.infer||!p.scrgbPresentation)throw std::runtime_error("scRGB route");}
 {auto p=realism::CreateHdrDirectPipelines(dev.Get(),true);check(p);if(!p.pqArea||!p.infer||!p.pqPresentation)throw std::runtime_error("PQ route");}
 std::cout<<"minimal_pipelines_actual=1 SDR=3 scRGB=3 PQ=3 weights_unchanged=1\n";return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
