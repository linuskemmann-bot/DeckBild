#include <windows.h>
#include <d3dcompiler.h>
#include <wrl/client.h>
#include <fstream>
#include <iostream>
using Microsoft::WRL::ComPtr;
int main(){
 const wchar_t* inputs[]={L"rgb-detail-infer.hlsl",L"rgb-detail-composite.hlsl"};
 const char* outputs[]={"build/rgb_detail_infer.dxbc","build/rgb_detail_composite.dxbc"};
 for(int i=0;i<2;i++){
  ComPtr<ID3DBlob> code,err;auto hr=D3DCompileFromFile(inputs[i],nullptr,D3D_COMPILE_STANDARD_FILE_INCLUDE,"main","cs_5_1",D3DCOMPILE_ENABLE_STRICTNESS|D3DCOMPILE_IEEE_STRICTNESS|D3DCOMPILE_OPTIMIZATION_LEVEL3,0,&code,&err);
  if(err)std::cerr.write(static_cast<char*>(err->GetBufferPointer()),err->GetBufferSize());
  if(FAILED(hr)||!code)return 1;
  std::ofstream out(outputs[i],std::ios::binary);out.write(static_cast<char*>(code->GetBufferPointer()),code->GetBufferSize());if(!out)return 2;
 }
 return 0;
}
