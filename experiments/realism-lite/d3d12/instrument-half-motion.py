"""Build the isolated typed RG16_FLOAT motion fixture from the proven geometry fixture."""
from pathlib import Path
import sys
src,dst=map(Path,sys.argv[1:])
s=src.read_text(encoding="utf-8")
def rep(a,b):
    global s
    if s.count(a)!=1:raise ValueError("unexpected source anchor "+a[:100])
    s=s.replace(a,b)
rep('#include <windows.h>','#include <windows.h>\n#include <DirectXPackedVector.h>')
rep('   req(rowBytes==UINT64(W)*channels*4&&rows==H,"texture row");',
'''   const bool half=fmt==DXGI_FORMAT_R16G16_FLOAT;
   req(!half||channels==2,"half motion channel count");
   const UINT bytesPerComponent=half?2:4;
   req(rowBytes==UINT64(W)*channels*bytesPerComponent&&rows==H,"texture row");''')
rep('   for(UINT y=0;y<H;y++)std::memcpy((char*)p+fp.Offset+UINT64(y)*fp.Footprint.RowPitch,data.data()+size_t(y)*W*channels,rowBytes);',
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
rep(' Fixture t;',' Fixture t;') if ' Fixture t;' in s and s.count(' Fixture t;')==1 else None
rep(' const bool geometry=extentLen!=0;',
''' const bool geometry=extentLen!=0;
 char halfOpt[8]{};
 const bool halfMotion=GetEnvironmentVariableA("DECKBILD_TEST_HALF_MOTION",halfOpt,8)==1&&halfOpt[0]=='1';
 req(!halfMotion||(!geometry&&(sameList||directBypass)&&frames==6),"half motion sequence route");
 if(halfMotion)std::cout<<"typed_motion_format=34\\n";''')
# DXGI_FORMAT_R16G16_FLOAT=34. Assert the real resource, not only the requested flag.
rep('t.tex(W,H,DXGI_FORMAT_R32G32_FLOAT,read(in+"-motion.f32",pixels*2),2);',
'''t.tex(W,H,halfMotion?DXGI_FORMAT_R16G16_FLOAT:DXGI_FORMAT_R32G32_FLOAT,read(in+"-motion.f32",pixels*2),2);
 if(halfMotion)req(motion->GetDesc().Format==DXGI_FORMAT_R16G16_FLOAT,"actual motion texture format mismatch");''')
rep('v,false,false,geometry);','v,false,false,geometry,halfMotion);')
rep(' req(accept(current,previous,ev,flags,params),"valid FFX descriptor denied");',
''' req(accept(current,previous,ev,flags,params),"valid FFX descriptor denied");
 if(halfMotion){Parameters denied{};
   req(!Prepare(t.d.Get(),current,previous,t.l.Get(),ev,flags,flags,true,-2,2,.25f,-.5f,denied,false,false,false,false),"FP16 motion admitted without explicit owner format");
   std::cout<<"half_motion_default_denied=1\\n";
 }''')
rep('directOn,next,recovery,recovery,recovery&&poolPrivate);','directOn,next,recovery,recovery,recovery&&poolPrivate,halfMotion);')
rep('owner.corrected=directOn;','owner.typedHalfMotion=halfMotion;owner.corrected=directOn;')
dst.write_text(s,encoding="utf-8")
