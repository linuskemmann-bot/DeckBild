"""Isolated development overlay for the observed 853x533 / 936x584 allocation.
The qualified native DLL, regular source tree and game dispatch remain untouched.
All edits are on the authenticated candidate's disposable fixture source.
"""
import json
from pathlib import Path
import prepare_warm_fixture as warm
from native_build import require,sha
ROOT=Path(__file__).resolve().parent
def change(path,edits):
    # Archived generated headers can contain legacy Windows comment bytes.
    # Work on bytes, retaining BOM/non-ASCII and the original newline convention.
    s=path.read_bytes()
    crlf=b"\r\n" in s
    if crlf:
        require(b"\n" not in s.replace(b"\r\n",b""),"mixed line endings "+path.name)
    for a,b in edits:
        aa=a.encode("ascii");bb=b.encode("ascii")
        if crlf:aa=aa.replace(b"\n",b"\r\n");bb=bb.replace(b"\n",b"\r\n")
        require(s.count(aa)==1,"padded overlay anchor "+path.name+" "+a[:80])
        s=s.replace(aa,bb)
    path.write_bytes(s)
def main():
    warm.PLAN=ROOT/"padded-build-plan.json";warm.main()
    d=Path("warm-build/candidate")
    names=["runway-ffx-input.h","runway-host-recorder.h","runway-alpha-session.h","alpha-device-format-fixture.cpp"]
    before={n:sha(d/n) for n in names}
    change(d/names[0],[
      ("UINT w,UINT h,DXGI_FORMAT f){","UINT w,UINT h,DXGI_FORMAT f,bool padded=false){"),
      ("a.Width==w&&a.Height==h&&a.Format==f","((!padded&&a.Width==w&&a.Height==h)||(padded&&w==853&&h==533&&a.Width==936&&a.Height==584))&&a.Format==f"),
      ("UINT w,UINT h,bool planar){","UINT w,UINT h,bool planar,bool padded=false){"),
      ("if(!planar)return Texture(d,r,w,h,DXGI_FORMAT_R32_FLOAT);","if(!planar)return !padded&&Texture(d,r,w,h,DXGI_FORMAT_R32_FLOAT);"),
      ("Texture(d,r,w,h,DXGI_FORMAT_R32G8X24_TYPELESS)&&","Texture(d,r,w,h,DXGI_FORMAT_R32G8X24_TYPELESS,padded)&&"),
      ("UINT w,UINT h,bool typedHalf){","UINT w,UINT h,bool typedHalf,bool padded=false){"),
      ("return Texture(d,r,w,h,typedHalf?DXGI_FORMAT_R16G16B16A16_FLOAT:DXGI_FORMAT_R32G32B32A32_FLOAT);","return Texture(d,r,w,h,typedHalf?DXGI_FORMAT_R16G16B16A16_FLOAT:DXGI_FORMAT_R32G32B32A32_FLOAT,padded);"),
      ("bool typedHalfMotion=false,bool planarDepth=false){","bool typedHalfMotion=false,bool planarDepth=false,bool padded=false){"),
      ("if(!ColorTexture(device,current.color,w,h,typedHalfColor)||\n !DepthTexture(device,current.depth,w,h,planarDepth)||\n !Texture(device,current.motionVectors,w,h,typedHalfMotion?DXGI_FORMAT_R16G16_FLOAT:DXGI_FORMAT_R32G32_FLOAT)||\n !ColorTexture(device,previous.color,w,h,typedHalfColor)||\n !DepthTexture(device,previous.depth,w,h,planarDepth))return false;",
       "if(padded&&(!typedHalfColor||!typedHalfMotion||!planarDepth||!sameHostList))return false;\n if(!ColorTexture(device,current.color,w,h,typedHalfColor,padded)||\n !DepthTexture(device,current.depth,w,h,planarDepth,padded)||\n !Texture(device,current.motionVectors,w,h,typedHalfMotion?DXGI_FORMAT_R16G16_FLOAT:DXGI_FORMAT_R32G32_FLOAT,padded)||\n !ColorTexture(device,previous.color,w,h,typedHalfColor,padded)||\n !DepthTexture(device,previous.depth,w,h,planarDepth,padded))return false;")
    ])
    change(d/names[1],[
      ("bool planarDepth=false,bool measureCost=false,bool fsr316Motion=false) noexcept{\n    const Route selected","bool planarDepth=false,bool measureCost=false,bool fsr316Motion=false,bool padded=false) noexcept{\n    const Route selected"),
      ("    try{\n       if(restore&&","    try{\n       if(padded&&(!ownedHistory||!lateBound||!poolPrivate||!typedHalf||!typedHalfMotion||!planarDepth||!restore))return false;\n       if(restore&&"),
      ("ColorTexture(d_.Get(),current.color,w,h,typedHalf)||\n             !DepthTexture(d_.Get(),current.depth,w,h,planarDepth)","ColorTexture(d_.Get(),current.color,w,h,typedHalf,padded)||\n             !DepthTexture(d_.Get(),current.depth,w,h,planarDepth,padded)"),
      ("ColorTexture(d_.Get(),previous_.descriptor.color,w,h,typedHalf)&&\n             DepthTexture(d_.Get(),previous_.descriptor.depth,w,h,planarDepth);","ColorTexture(d_.Get(),previous_.descriptor.color,w,h,typedHalf,padded)&&\n             DepthTexture(d_.Get(),previous_.descriptor.depth,w,h,planarDepth,padded);"),
      ("params,typedHalf,true,extendedRender,typedHalfMotion,planarDepth))","params,typedHalf,true,extendedRender,typedHalfMotion,planarDepth,padded))"),
      ("desc.Width=W;desc.Height=H;desc.DepthOrArraySize=1;desc.MipLevels=1;","desc.Width=padded?936:W;desc.Height=padded?584:H;desc.DepthOrArraySize=1;desc.MipLevels=1;"),
      ("next.color.description.width!=W||next.color.description.height!=H","next.color.description.width!=desc.Width||next.color.description.height!=desc.Height"),
      ("       record(list,s,params,corrected,poolPrivate);","       // Preserve the full backing allocation before composing only the active rectangle.\n       // Copy from the already owned color snapshot, not another game binding.\n       if(padded){\n          auto* src=pending_.color.Get();auto* dst=s.color.Get();\n          transition(list,src,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_SOURCE);\n          transition(list,dst,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_DEST);\n          list->CopyResource(dst,src);\n          transition(list,src,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);\n          transition(list,dst,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);\n       }\n       record(list,s,params,corrected,poolPrivate);"),
      ("bool planarDepth=false,bool measureCost=false,bool fsr316Motion=false) noexcept{\n    ffxDispatchDescUpscale empty{};","bool planarDepth=false,bool measureCost=false,bool fsr316Motion=false,bool padded=false) noexcept{\n    ffxDispatchDescUpscale empty{};"),
      ("privateRecovery,extendedRender,poolPrivate,typedHalfMotion,planarDepth,measureCost,fsr316Motion);","privateRecovery,extendedRender,poolPrivate,typedHalfMotion,planarDepth,measureCost,fsr316Motion,padded);")
    ])
    change(d/names[2],[
      ("bool exactPlaneStates=false,serializedOwner=false,providerVerified=false,profileVerified=false;","bool exactPlaneStates=false,serializedOwner=false,providerVerified=false,profileVerified=false;\n // Explicit fixture/owner proof of a top-left active rectangle; never inferred from size.\n bool paddedOriginVerified=false;"),
      ("    return d.Format==DXGI_FORMAT_R16G16B16A16_FLOAT&&UINT(m.Flags)==37;","    const UINT w=c.renderSize.width,h=c.renderSize.height;\n    if(!ColorTexture(device_.Get(),c.color,w,h,true,f.paddedOriginVerified)||\n       !DepthTexture(device_.Get(),c.depth,w,h,true,f.paddedOriginVerified)||\n       !Texture(device_.Get(),c.motionVectors,w,h,DXGI_FORMAT_R16G16_FLOAT,f.paddedOriginVerified))return false;\n    return d.Format==DXGI_FORMAT_R16G16B16A16_FLOAT&&UINT(m.Flags)==37;"),
      ("*f->dependencies,true,true,corrected,next,true,true,true,true,true,true,true))","*f->dependencies,true,true,corrected,next,true,true,true,true,true,true,true,f->paddedOriginVerified))")
    ])
    change(d/names[3],[
      ("static Res planarDepth(Fixture& t,UINT w,UINT h,UINT frame,ComPtr<ID3D12DescriptorHeap>& heap){","static Res planarDepth(Fixture& t,UINT w,UINT h,UINT frame,ComPtr<ID3D12DescriptorHeap>& heap,UINT activeW){"),
      ("D3D12_RECT right{LONG(w/2),0,LONG(w),LONG(h)};","D3D12_RECT right{LONG(activeW/2),0,LONG(w),LONG(h)};"),
      ('const bool warm=argc==9;req(!warm||(mode=="on"&&std::string(argv[8])=="24"),"warm fixture requires on and exactly 24 frames");','const bool padded=argc==9&&std::string(argv[8])=="padded";\n const bool warm=argc==9&&!padded;req(!warm||(mode=="on"&&std::string(argv[8])=="24"),"warm fixture requires on and exactly 24 frames");'),
      ('RenderPlan plan{};req(PlanRender(W,H,plan)&&PlanOutput(plan,OW,OH),"device extent");','RenderPlan plan{};req(PlanRender(W,H,plan)&&PlanOutput(plan,OW,OH),"device extent");\n req(!padded||(W==853&&H==533&&OW==1280&&OH==800),"padded profile");\n const UINT AW=padded?936:W,AH=padded?584:H;'),
      ("std::vector<float> rgba(size_t(W)*H*4);\n   for(UINT y=0;y<H;y++)for(UINT x=0;x<W;x++){\n     auto p=(size_t(y)*W+x)*4;","std::vector<float> rgba(size_t(AW)*AH*4);\n   for(UINT y=0;y<AH;y++)for(UINT x=0;x<AW;x++){\n     auto p=(size_t(y)*AW+x)*4;\n     if(x>=W||y>=H){rgba[p]=.5f;rgba[p+1]=.25f;rgba[p+2]=.125f;rgba[p+3]=1.f;continue;}"),
      ("auto color=t.tex(W,H,DXGI_FORMAT_R16G16B16A16_FLOAT,rgba,4);","auto color=t.tex(AW,AH,DXGI_FORMAT_R16G16B16A16_FLOAT,rgba,4);"),
      ("auto depth=planarDepth(t,W,H,frame,dsv),motion=motionTexture(t,W,H,reset);","auto depth=planarDepth(t,AW,AH,frame,dsv,W),motion=motionTexture(t,AW,AH,reset);"),
      ("   // Load percentage is fixture-provided;","   permit.paddedOriginVerified=padded;\n   // Load percentage is fixture-provided;"),
      ("      req(!session.Busy(),\"denied path changed ownership\");","      if(padded){missing=permit;missing.paddedOriginVerified=false;reject(current,missing,AlphaRoute::BypassUnsupported);}\n      req(!session.Busy(),\"denied path changed ownership\");"),
      ("   UINT calls=0;bool descriptorOK=false;\n   auto decision=","   UINT calls=0;bool descriptorOK=false;\n   Res paddingReadback;D3D12_PLACED_SUBRESOURCE_FOOTPRINT paddingFP{};UINT64 paddingBytes=0;\n   if(padded&&active){auto cd=color->GetDesc();t.d->GetCopyableFootprints(&cd,0,1,0,&paddingFP,nullptr,nullptr,&paddingBytes);paddingReadback=t.buffer(paddingBytes,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);}\n   auto decision="),
      ("     req(x.viewSpaceToMetersFactor==current.viewSpaceToMetersFactor","     req(x.color.description.width==AW&&x.color.description.height==AH,\"provider backing extent preserved\");\n     if(padded&&active){\n        auto* corrected=static_cast<ID3D12Resource*>(x.color.resource);req(corrected->GetDesc().Width==AW&&corrected->GetDesc().Height==AH,\"corrected allocation\");\n        Res hold=corrected;t.transition(hold,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_SOURCE);\n        D3D12_TEXTURE_COPY_LOCATION a{},b{};a.pResource=paddingReadback.Get();a.Type=D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;a.PlacedFootprint=paddingFP;b.pResource=corrected;b.Type=D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;\n        t.l->CopyTextureRegion(&a,0,0,0,&b,nullptr);\n        t.transition(hold,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);\n     }\n     req(x.viewSpaceToMetersFactor==current.viewSpaceToMetersFactor"),
      ("   t.save(rb,prefix+\"-\"+std::to_string(frame)+\".f32\");t.debugCheck();","   if(padded&&active){\n      void* p=nullptr;D3D12_RANGE readPadding{0,SIZE_T(paddingBytes)},nonePadding{0,0};check(paddingReadback->Map(0,&readPadding,&p));\n      UINT64 checked=0;const uint16_t sentinel[]={0x3800,0x3400,0x3000,0x3c00};\n      for(UINT y=0;y<AH;y++)for(UINT x=0;x<AW;x++)if(x>=W||y>=H){auto* at=static_cast<const char*>(p)+paddingFP.Offset+UINT64(y)*paddingFP.Footprint.RowPitch+8*x;req(std::memcmp(at,sentinel,8)==0,\"padding sentinel changed\");checked++;}\n      paddingReadback->Unmap(0,&nonePadding);req(checked==UINT64(AW)*AH-UINT64(W)*H,\"padding count\");\n      std::cout<<\"PADDED_REGION_PASS frame=\"<<frame<<\" pixels=\"<<checked<<\"\\n\";\n   }\n   t.save(rb,prefix+\"-\"+std::to_string(frame)+\".f32\");t.debugCheck();")
    ])
    e={"schema":"deckbild-padded-fixture-input-v1","logical":[853,533],"allocation":[936,584],"before":before,"after":{n:sha(d/n) for n in names},"fixture_only":True,"runtime_approved":False,"physical_game_approved":False}
    (Path("warm-build")/"padded-input.json").write_text(json.dumps(e,sort_keys=True,indent=2)+"\n")
    print("V2_PADDED_FIXTURE_PREPARED",flush=True)
if __name__=="__main__":main()
