"""Extend the generated host fixture with exact output sizes (CI only).
Keep the original small reference route unchanged. No game code changes.
"""
from pathlib import Path
import re,sys
src,dst=map(Path,sys.argv[1:])
s=src.read_text(encoding="utf-8")
def rep(a,b):
    global s
    if s.count(a)!=1:raise ValueError("unexpected fixture anchor "+a[:100])
    s=s.replace(a,b)
# Apply the geometry substitution before introducing the default expressions.
s=re.sub(r'\bW\*2\b','TW',s)
s=re.sub(r'\bH\*2\b','TH',s)
if s.count("UINT64(pixels)*64")!=6:raise ValueError("unexpected output buffer count")
s=s.replace("UINT64(pixels)*64","UINT64(TW)*TH*16")
rep(' req(W>=4&&H>=4&&W<=128&&H<=128,"fixture bounds");', ''' UINT TW=W*2,TH=H*2;
 char extent[64]{};
 DWORD extentLen=GetEnvironmentVariableA("DECKBILD_TEST_TARGET_EXTENT",extent,sizeof(extent));
 const bool geometry=extentLen!=0;
 if(geometry){
   req(extentLen<sizeof(extent)&&(directBypass||sameList)&&frames==1,"invalid geometry fixture route");
   if(!strcmp(extent,"1280x800")){TW=1280;TH=800;}
   else if(!strcmp(extent,"1120x1080")){TW=1120;TH=1080;}
   else if(!strcmp(extent,"1600x900")){TW=1600;TH=900;}
   else req(false,"unknown target extent");
   RenderPlan plan{};
   req(PlanRender(W,H,plan)&&PlanOutput(plan,TW,TH),"render plan denied");
   std::cout<<"geometry_input="<<W<<"x"<<H<<" target="<<TW<<"x"<<TH<<"\\n";
 }else req(W>=4&&H>=4&&W<=128&&H<=128,"fixture bounds");''')
rep('ctx=provider->create(t.d.Get(),W,H);','ctx=provider->create(t.d.Get(),W,H,TW,TH);')
rep('e,f,flags,true,-2,2,.25f,-.5f,v);','e,f,flags,true,-2,2,.25f,-.5f,v,false,false,geometry);')
# The owner fixture's recovery option selects the extended admission contract.
# Geometry tests use one reset frame, so no change to temporal policy.
rep('const bool privateRecovery=GetEnvironmentVariableA','const bool privateRecovery=geometry||GetEnvironmentVariableA')
# Check the actual target descriptor, not just the requested dimensions.
rep('    auto rc=provider->fn.Dispatch(&ctx,&next.header);','''    req(next.upscaleSize.width==TW&&next.upscaleSize.height==TH&&target->GetDesc().Width==TW&&target->GetDesc().Height==TH,"target extent changed");
    auto rc=provider->fn.Dispatch(&ctx,&next.header);''')
dst.write_text(s,encoding="utf-8")
