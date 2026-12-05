"""Independent real FFX caller: vary active extent, allocation padding and output size.
The original native DLL alone records the measurements. No synthetic receipts."""
from pathlib import Path
import subprocess,sys,tempfile
here=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)/"caller.cpp"
    subprocess.run([sys.executable,str(here/"build-native-version-dispatch-fixture.py"),str(p)],check=True)
    s=p.read_text()
def once(a,b):
    global s
    if s.count(a)!=1:raise ValueError("fixture anchor "+a[:100])
    s=s.replace(a,b)
once("#include <iostream>","#include <iostream>\n#include <chrono>")
once("constexpr UINT W=853,H=533,OW=1280,OH=800;",'''struct Extent{UINT w,h,pw,ph,ow,oh;};
 constexpr Extent cases[]={{853,533,936,584,1280,800},{747,720,800,768,1120,1080},{1067,600,1152,640,1600,900},{853,533,936,584,1280,800}};
 require(round<4);const auto e=cases[round];
 const UINT W=e.w,H=e.h,PW=e.pw,PH=e.ph,OW=e.ow,OH=e.oh;
 std::cout<<"PRODUCTION_EXTENT "<<round+1<<" "<<W<<" "<<H<<" "<<PW<<" "<<PH<<" "<<OW<<" "<<OH<<std::endl;''')
once("UINT w,UINT h,ComPtr<ID3D12DescriptorHeap>& heap,float lo,float hi){","UINT w,UINT h,ComPtr<ID3D12DescriptorHeap>& heap,float lo,float hi,UINT aw,UINT ah){")
once("D3D12_RECT rects[]={{0,0,LONG(w/2),LONG(h)},{LONG(w/2),0,LONG(w),LONG(h)}};",'''// Deliberately different, valid sentinel in every padded texel.
 l->ClearDepthStencilView(handle,D3D12_CLEAR_FLAG_DEPTH|D3D12_CLEAR_FLAG_STENCIL,.96875f,127,0,nullptr);
 D3D12_RECT rects[]={{0,0,LONG(aw/2),LONG(ah)},{LONG(aw/2),0,LONG(aw),LONG(ah)}};''')
once("planarDepth(device,work.l.Get(),W,H,depthHeap,.125f*(1+round%3),.5f+.125f*(1+round%3))","planarDepth(device,work.l.Get(),PW,PH,depthHeap,.125f*(1+round%3),.5f+.125f*(1+round%3),W,H)")
once("static Input halfMotion(ID3D12Device* d,ID3D12GraphicsCommandList* l,UINT w,UINT h){","static Input halfMotion(ID3D12Device* d,ID3D12GraphicsCommandList* l,UINT w,UINT h,UINT aw,UINT ah){")
once("const uint16_t pair[]={0x1c00,0xa000};","const uint16_t pair[]={uint16_t(x<aw&&y<ah?0x1c00:0x3400),uint16_t(x<aw&&y<ah?0xa000:0xb400)};")
once("halfMotion(device,work.l.Get(),W,H)","halfMotion(device,work.l.Get(),PW,PH,W,H)")
once("d.motionVectorScale={853,533};","d.motionVectorScale={float(W),float(H)};")
once(" require(provider.fn.Dispatch(&context,&d.header)==FFX_API_RETURN_OK);",''' const auto cpuStart=std::chrono::steady_clock::now();
 require(provider.fn.Dispatch(&context,&d.header)==FFX_API_RETURN_OK);
 const auto cpuEnd=std::chrono::steady_clock::now();''')
once(" work.q->ExecuteCommandLists(2,batch);"," const auto submitStart=std::chrono::steady_clock::now();\n work.q->ExecuteCommandLists(2,batch);")
once(" require(provider.fn.DestroyContext(&context,nullptr)==FFX_API_RETURN_OK);",''' const auto fenceEnd=std::chrono::steady_clock::now();
 std::cout<<"PRODUCTION_TIMING "<<round+1<<" "<<std::chrono::duration_cast<std::chrono::microseconds>(cpuEnd-cpuStart).count()<<" "<<std::chrono::duration_cast<std::chrono::microseconds>(fenceEnd-submitStart).count()<<std::endl;
 require(provider.fn.DestroyContext(&context,nullptr)==FFX_API_RETURN_OK);''')
for forbidden in ("DeckBildLiveReadback","journal.","ReportAdmission","freshPermit","live_depth_motion","FIXTURE stage=","DetourAttach"):assert forbidden not in s
Path(sys.argv[1]).write_text(s)
print("PASS active/padded extent matrix, padding sentinels, timing instrumentation, no receipt writer")
