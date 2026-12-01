// Build-time only, same compiler and flags as WARP reference.
#include <windows.h>
#include <d3dcompiler.h>
#include <wrl/client.h>
#include <fstream>
#include <iostream>
#include <string>
using Microsoft::WRL::ComPtr;
int main(int argc,char** argv){
 const bool axial=argc==2&&std::string(argv[1])=="--axial";
 const bool hdr=argc==2&&std::string(argv[1])=="--hdr-fixture";
 const bool dual=argc==2&&std::string(argv[1])=="--dual-candidate";
 const bool directReference=argc==2&&std::string(argv[1])=="--hdr-direct-reference";
 const bool direct=dual||directReference||(argc==2&&std::string(argv[1])=="--hdr-direct");
 if(argc!=1&&!axial&&!hdr&&!direct)return 3;
 const wchar_t* sources[]={L"area.hlsl",L"infer.hlsl",L"composite.hlsl",L"hdr-area.hlsl",L"hdr-composite.hlsl",L"presentation-preview.hlsl",L"scrgb-presentation.hlsl",L"pq-model-area.hlsl",L"pq-model-presentation.hlsl",L"infer.hlsl",L"presentation-preview.hlsl",L"scrgb-presentation.hlsl",L"pq-model-presentation.hlsl",L"infer.hlsl",L"scrgb-presentation.hlsl",L"pq-model-presentation.hlsl"};
 const char* names[]={"area","infer","composite","hdr_area","hdr_composite","presentation_preview","scrgb_presentation","pq_model_area","pq_model_presentation","axial_infer","axial_presentation","hdr_fixture_scrgb","hdr_fixture_pq","hdr_direct_infer","hdr_direct_scrgb","hdr_direct_pq"};
 D3D_SHADER_MACRO candidate[]={{"REALISM_CANDIDATE_AXIAL","1"},{nullptr,nullptr}};
 D3D_SHADER_MACRO hdrFixture[]={{"REALISM_HDR_FIXTURE","1"},{nullptr,nullptr}};
 D3D_SHADER_MACRO directMacros[]={{"REALISM_HDR_DIRECT_GAIN","1"},{"REALISM_CANDIDATE_AXIAL","1"},{nullptr,nullptr}};
 D3D_SHADER_MACRO directReferenceMacros[]={{"REALISM_HDR_DIRECT_GAIN","1"},{"REALISM_CANDIDATE_AXIAL","1"},{"REALISM_DISABLE_HDR_TILE","1"},{nullptr,nullptr}};
 for(int i=0;i<(direct?16:hdr?13:axial?11:9);i++){
  if((hdr&&(i==9||i==10))||(direct&&i>=9&&i<13&&(!dual||i>=11)))continue;
  ComPtr<ID3DBlob> code,errors;
  auto hr=D3DCompileFromFile(sources[i],i>=13?(directReference?directReferenceMacros:directMacros):i>=11?hdrFixture:i>=9?candidate:nullptr,D3D_COMPILE_STANDARD_FILE_INCLUDE,"main","cs_5_1",
    D3DCOMPILE_ENABLE_STRICTNESS|D3DCOMPILE_IEEE_STRICTNESS|D3DCOMPILE_OPTIMIZATION_LEVEL3,0,&code,&errors);
  if(errors)std::cerr.write(static_cast<char*>(errors->GetBufferPointer()),errors->GetBufferSize());
  if(FAILED(hr)||!code)return 1;
  std::ofstream out(std::string("build/")+names[i]+".dxbc",std::ios::binary);
  out.write(static_cast<char*>(code->GetBufferPointer()),code->GetBufferSize());
  if(!out)return 2;
 }
 return 0;
}
