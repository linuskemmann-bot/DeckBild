"""Actual R32_TYPELESS depth-stencil allocation and typed R32_FLOAT shader view.
Keep the original FFX descriptor and use whole-resource compatible copies.
All inputs are synthetic; no game ownership or actual game format claim.
"""
from pathlib import Path
import sys
src,dst=map(Path,sys.argv[1:])
s=src.read_text(encoding="utf-8")
def rep(a,b):
    global s
    if s.count(a)!=1:raise ValueError("depth fixture anchor "+a[:80])
    s=s.replace(a,b)
rep(' D3D12_CPU_DESCRIPTOR_HANDLE cpu(UINT n)', ''' Res depthTex(UINT W,UINT H,const std::vector<float>& data){
  // Upload the exact same FP32 depth values as the original test, then copy
  // the complete subresource to a real depth-stencil-capable allocation.
  auto source=tex(W,H,DXGI_FORMAT_R32_FLOAT,data,1);
  auto desc=source->GetDesc();desc.Format=DXGI_FORMAT_R32_TYPELESS;
  desc.Flags=D3D12_RESOURCE_FLAG_ALLOW_DEPTH_STENCIL;
  auto depth=resource(desc,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_COPY_DEST);
  transition(source,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_SOURCE);
  l->CopyResource(depth.Get(),source.Get());
  transition(source,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
  transition(depth,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
  keep.push_back(source);return depth;
 }
 D3D12_CPU_DESCRIPTOR_HANDLE cpu(UINT n)''')
rep('stage("upload_depth");auto depth=t.tex(W,H,DXGI_FORMAT_R32_FLOAT,read(in+"-depth.f32",pixels),1);',
'''stage("upload_depth");auto depth=t.depthTex(W,H,read(in+"-depth.f32",pixels));
 req(depth->GetDesc().Format==DXGI_FORMAT_R32_TYPELESS&&(depth->GetDesc().Flags&D3D12_RESOURCE_FLAG_ALLOW_DEPTH_STENCIL),"actual typeless depth allocation");
 std::cout<<"typeless_depth=39 shader_view=41\\n";''')
rep('e,f,flags,true,-2,2,.25f,-.5f,v);','e,f,flags,true,-2,2,.25f,-.5f,v,false,false,false,false,true);')
rep('    alpha.measureCost=true;','''    alpha.measureCost=true;alpha.typedDepthView=true;
    req(!DepthTexture(t.d.Get(),current.depth,W,H,false)&&DepthTexture(t.d.Get(),current.depth,W,H,true),"typeless depth view proof required");
    std::cout<<"typed_depth_default_denied=1\\n";''')
rep('desc->output.resource==current.output.resource&&desc->commandList==current.commandList&&desc->reset==current.reset&&',
'''desc->output.resource==current.output.resource&&desc->commandList==current.commandList&&desc->reset==current.reset&&
             desc->depth.resource==current.depth.resource&&desc->depth.description.format==current.depth.description.format&&''')
dst.write_text(s,encoding="utf-8")
