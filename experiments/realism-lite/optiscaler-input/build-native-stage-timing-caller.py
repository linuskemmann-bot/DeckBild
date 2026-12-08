"""Independent caller: original qualified generator plus optional timing query.

The same caller runs the reference DLL (no timing export) and instrumented
DLL. No inference, synthetic GPU cost or new admission proof in the caller.
"""
from pathlib import Path
import subprocess,sys
generator,out=map(Path,sys.argv[1:3])
subprocess.run([sys.executable,str(generator),str(out)],check=True)
s=out.read_text()
def once(a,b):
    global s
    if s.count(a)!=1:raise ValueError("unexpected caller anchor "+a[:80])
    s=s.replace(a,b)
once(' std::cout<<"NATIVE_REVIEW_BACKEND_OPEN_PASS version=3.1.6"<<std::endl;',r''' std::cout<<"NATIVE_REVIEW_BACKEND_OPEN_PASS version=3.1.6"<<std::endl;
 auto timing=reinterpret_cast<alpha_review::TimingCall>(GetProcAddress(module,"DeckBildAlphaTimingReviewV1"));
 std::cout<<"NATIVE_TIMING_EXPORT present="<<UINT(timing!=nullptr)<<std::endl;
 if(timing){
    alpha_review::TimingPacket early;early.session=open.session;early.context=ctx;
    req(timing(&early)==0&&!early.totalTicks&&!early.frequency,"timing before dispatch");
 }''')
once('   req(packet.route==expectedRoute,"native DLL exact alpha route");',r'''   req(packet.route==expectedRoute,"native DLL exact alpha route");
   alpha_review::TimingPacket detail;detail.session=open.session;detail.context=ctx;
   detail.frame=frame;detail.generation=gen;
   if(timing){
      detail.totalTicks=123;detail.frequency=123;detail.stageTicks[0]=123;
      req(timing(&detail)==0&&!detail.totalTicks&&!detail.frequency&&!detail.stageTicks[0],"timing before retire");
   }''')
once('   std::cout<<"NATIVE_ALPHA_FRAME mode="<<mode<<" frame="<<frame',r'''   if(timing&&active){
      req(timing(&detail)==1&&detail.totalTicks>0&&detail.frequency>0,"retired timing receipt");
      UINT64 remaining=detail.totalTicks;
      for(auto x:detail.stageTicks){req(x<=remaining,"stage tick bounds");remaining-=x;}
      req(!remaining,"exact stage sum");
      const double ms=1000.0*double(detail.totalTicks)/double(detail.frequency);
      const double tolerance=ms*1e-10>.000001?ms*1e-10:.000001;
      req(std::abs(ms-packet.costMs)<=tolerance,"total timing matches budget receipt");
      auto wrong=detail;wrong.generation++;
      req(timing(&wrong)==0&&!wrong.totalTicks&&!wrong.frequency,"wrong generation");
      wrong=detail;wrong.frame++;
      req(timing(&wrong)==0&&!wrong.totalTicks&&!wrong.frequency,"wrong frame");
      wrong=detail;wrong.session=nullptr;
      req(timing(&wrong)==0&&!wrong.totalTicks&&!wrong.frequency,"wrong session");
      wrong=detail;wrong.context=nullptr;
      req(timing(&wrong)==0&&!wrong.totalTicks&&!wrong.frequency,"wrong context");
      std::cout<<"NATIVE_STAGE_TIMING frame="<<frame<<" generation="<<gen<<" ticks="<<detail.totalTicks<<" frequency="<<detail.frequency<<" stages=";
      for(UINT i=0;i<7;i++){if(i)std::cout<<",";std::cout<<detail.stageTicks[i];}
      std::cout<<" guards=passed\n";
   }else if(timing){
      req(timing(&detail)==0&&!detail.totalTicks&&!detail.frequency,"bypass timing unavailable");
   }
   std::cout<<"NATIVE_ALPHA_FRAME mode="<<mode<<" frame="<<frame''')
once(' open.op=alpha_review::Dispose;req(call(&open)==1&&!open.session,"native review disposal");',r''' auto oldSession=open.session;
 open.op=alpha_review::Dispose;req(call(&open)==1&&!open.session,"native review disposal");
 if(timing){alpha_review::TimingPacket after;after.session=oldSession;after.context=ctx;
    req(timing(&after)==0&&!after.totalTicks&&!after.frequency,"timing after disposal");}''')
for forbidden in ("HostRecorder","BasicAlphaSession","AlphaFrame permit","session.Dispatch","deckbild-qualified-weights.h"):
    assert forbidden not in s,forbidden
out.write_text(s)
print("INDEPENDENT_NATIVE_TIMING_CALLER_READY")
