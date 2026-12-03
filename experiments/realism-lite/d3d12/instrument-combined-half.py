"""Exercise combined typed FP16 scene color/motion on exact alpha dispatch seam.
Only the generated disposable fixture is changed, not the game/provider.
"""
from pathlib import Path
import sys
src,dst=map(Path,sys.argv[1:])
s=src.read_text(encoding="utf-8")
def rep(a,b):
    global s
    if s.count(a)!=1:raise ValueError("unexpected source anchor "+a[:100])
    s=s.replace(a,b)
rep('#include <windows.h>','#include <windows.h>\n#include <DirectXPackedVector.h>')
rep('req(rowBytes==UINT64(W)*channels*4&&rows==H,"texture row");',
'''   const bool half=fmt==DXGI_FORMAT_R16G16_FLOAT||fmt==DXGI_FORMAT_R16G16B16A16_FLOAT;
   req(!half||channels==(fmt==DXGI_FORMAT_R16G16_FLOAT?2u:4u),"half texture channel count");
   req(rowBytes==UINT64(W)*channels*(half?2u:4u)&&rows==H,"texture row");''')
rep('for(UINT y=0;y<H;y++)std::memcpy((char*)p+fp.Offset+UINT64(y)*fp.Footprint.RowPitch,data.data()+size_t(y)*W*channels,rowBytes);',
'''   for(UINT y=0;y<H;y++){
     auto* row=(char*)p+fp.Offset+UINT64(y)*fp.Footprint.RowPitch;
     const auto* source=data.data()+size_t(y)*W*channels;
     if(half){
       for(UINT i=0;i<W*channels;i++){
         const auto value=DirectX::PackedVector::XMConvertFloatToHalf(source[i]);
         std::memcpy(row+size_t(i)*2,&value,2);
       }
     }else std::memcpy(row,source,rowBytes);
   }''')
rep(' req(W>=4&&H>=4&&W<=128&&H<=128,"fixture bounds");',
''' char halfFlag[8]{};
 const bool halfIO=GetEnvironmentVariableA("DECKBILD_TEST_HALF_IO",halfFlag,8)==1&&halfFlag[0]=='1';
 req(!halfIO||((sameList||directBypass)&&frames==6),"half IO sequence only");
 const auto colorFormat=halfIO?DXGI_FORMAT_R16G16B16A16_FLOAT:DXGI_FORMAT_R32G32B32A32_FLOAT;
 const auto motionFormat=halfIO?DXGI_FORMAT_R16G16_FLOAT:DXGI_FORMAT_R32G32_FLOAT;
 if(halfIO)std::cout<<"typed_color_format=10 typed_motion_format=34\\n";
 req(W>=4&&H>=4&&W<=128&&H<=128,"fixture bounds");''')
rep('t.tex(W,H,DXGI_FORMAT_R32G32B32A32_FLOAT,read(in+"-color.f32",pixels*4),4);',
'''t.tex(W,H,colorFormat,read(in+"-color.f32",pixels*4),4);
 req(color->GetDesc().Format==colorFormat,"actual scene color format mismatch");''')
rep('t.tex(W,H,DXGI_FORMAT_R32G32_FLOAT,read(in+"-motion.f32",pixels*2),2);',
'''t.tex(W,H,motionFormat,read(in+"-motion.f32",pixels*2),2);
 req(motion->GetDesc().Format==motionFormat,"actual motion texture format mismatch");''')
rep('t.tex(W,H,DXGI_FORMAT_R32G32B32A32_FLOAT,read(in+"-old-color.f32",pixels*4),4);','t.tex(W,H,colorFormat,read(in+"-old-color.f32",pixels*4),4);')
# Hold the actual FSR output format fixed, independent of input precision.
rep('auto desc=color->GetDesc();desc.Width=W*2;desc.Height=H*2;',
    'auto desc=color->GetDesc();desc.Format=DXGI_FORMAT_R32G32B32A32_FLOAT;desc.Width=W*2;desc.Height=H*2;')
rep('auto td=color->GetDesc();td.Width=W*2;td.Height=H*2;',
    'auto td=color->GetDesc();td.Format=DXGI_FORMAT_R32G32B32A32_FLOAT;td.Width=W*2;td.Height=H*2;')
rep('e,f,flags,true,-2,2,.25f,-.5f,v);','e,f,flags,true,-2,2,.25f,-.5f,v,halfIO,false,false,halfIO);')
rep('req(accept(current,previous,ev,flags,params),"valid FFX descriptor denied");',
'''req(accept(current,previous,ev,flags,params),"valid FFX descriptor denied");
 if(halfIO){
    Parameters denied{};
    req(!Prepare(t.d.Get(),current,previous,t.l.Get(),ev,flags,flags,true,-2,2,.25f,-.5f,denied,false,false,false,true),"half color admitted without owner format");
    req(!Prepare(t.d.Get(),current,previous,t.l.Get(),ev,flags,flags,true,-2,2,.25f,-.5f,denied,true,false,false,false),"half motion admitted without owner format");
    std::cout<<"half_io_default_denied=1\\n";
 }''')
rep('hostDeps,true,false,directOn,next,recovery,recovery,recovery&&poolPrivate);','hostDeps,true,halfIO,directOn,next,recovery,recovery,recovery&&poolPrivate,halfIO);')
# Two explicit nonlinear/history negative tests use the same actual typed formats.
rep('flags|FFX_UPSCALE_ENABLE_NON_LINEAR_COLORSPACE,-2,2,.25f,-.5f,restored,hostDeps,true,false,directOn,next),',
    'flags|FFX_UPSCALE_ENABLE_NON_LINEAR_COLORSPACE,-2,2,.25f,-.5f,restored,hostDeps,true,halfIO,directOn,next,false,false,false,halfIO),')
rep('flags|FFX_UPSCALE_ENABLE_HIGH_DYNAMIC_RANGE,-2,2,.25f,-.5f,restored,hostDeps,true,false,directOn,next),',
    'flags|FFX_UPSCALE_ENABLE_HIGH_DYNAMIC_RANGE,-2,2,.25f,-.5f,restored,hostDeps,true,halfIO,directOn,next,false,false,false,halfIO),')
rep('alpha.corrected=directOn;', 'alpha.typedHalf=halfIO;alpha.typedHalfMotion=halfIO;alpha.corrected=directOn;')
# Verify the pool in the same dispatch entry, including discontinuous model
# frame numbers. Model-private history restart must not alter FSR's reset.
rep('    req(recorder.Busy()&&!recorder.Retire()&&!recorder.HistoryReady(native),"history promoted before submit");',
'''    if(poolPrivate){
       req(recorder.ReusedScratch()==frame&&recorder.ReusedHistory()==(frame>1?frame-1:0),"private pool reuse count mismatch");
       std::cout<<"alpha_pool_frame="<<frame<<" scratch_reuses="<<recorder.ReusedScratch()<<" history_reuses="<<recorder.ReusedHistory()<<" game_reset="<<current.reset<<"\\n";
    }
    req(recorder.Busy()&&!recorder.Retire()&&!recorder.HistoryReady(native),"history promoted before submit");''')
dst.write_text(s,encoding="utf-8")
