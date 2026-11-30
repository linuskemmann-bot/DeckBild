// Standalone fail-closed host capability policy. Never guess resource semantics from format.
function selectRealismPath(f){
 const valid=f&&Number.isSafeInteger(f.frame)&&f.frame>=0&&Number.isSafeInteger(f.width)&&Number.isSafeInteger(f.height)&&f.width>0&&f.height>0;
 const verified=(s,encoding)=>!!(valid&&s&&s.confirmed===true&&s.frame===f.frame&&s.width===f.width&&s.height===f.height&&s.encoding===encoding&&s.aligned===true);
 if(!valid||f.enabled!==true||f.sdrConfirmed!==true||f.nativeFrame!==true||f.preUI!==true)return {path:"bypass",temporal:false,material:false,resetHistory:true};
 if(!verified(f.color,"srgb-code")||!verified(f.geometryMask,"binary-geometry"))return {path:"bypass",temporal:false,material:false,resetHistory:true};
 const material=verified(f.material,"metallic-linear")&&f.material.semanticVerified===true;
 const temporal=f.reset!==true&&f.previousNativeFrame===f.frame-1&&f.frame>0&&verified(f.depth,"linear-depth")&&verified(f.expectedPreviousDepth,"previous-view-linear-depth")&&verified(f.motion,"current-to-previous-pixels")&&f.historyConfirmed===true;
 return {path:material?"material-protected":"spatial-experimental",temporal,material,resetHistory:!temporal};
}
function selfTest(){
 const src=encoding=>({frame:7,width:320,height:200,encoding,confirmed:true,aligned:true});
 const base=()=>({frame:7,width:320,height:200,enabled:true,sdrConfirmed:true,nativeFrame:true,preUI:true,color:src("srgb-code"),geometryMask:src("binary-geometry"),material:{...src("metallic-linear"),semanticVerified:true},depth:src("linear-depth"),expectedPreviousDepth:src("previous-view-linear-depth"),motion:src("current-to-previous-pixels"),previousNativeFrame:6,historyConfirmed:true});
 const cases=[
 ["complete",d=>{},r=>r.path==="material-protected"&&r.temporal&&!r.resetHistory],
 ["missing material",d=>delete d.material,r=>!r.material&&r.path==="spatial-experimental"],
 ["stale material",d=>d.material.frame=6,r=>!r.material],
 ["ambiguous material",d=>d.material.semanticVerified=false,r=>!r.material],
 ["wrong material encoding",d=>d.material.encoding="reactive-mask",r=>!r.material],
 ["missing geometry mask",d=>delete d.geometryMask,r=>r.path==="bypass"],
 ["wrong mask resolution",d=>d.geometryMask.width=640,r=>r.path==="bypass"],
 ["unverified SDR",d=>d.sdrConfirmed=false,r=>r.path==="bypass"],
 ["generated frame",d=>d.nativeFrame=false,r=>r.path==="bypass"&&r.resetHistory],
 ["HUD unprotected",d=>d.preUI=false,r=>r.path==="bypass"],
 ["missing motion",d=>delete d.motion,r=>!r.temporal&&r.resetHistory],
 ["stale depth",d=>d.depth.frame=6,r=>!r.temporal],
 ["wrong expected depth",d=>d.expectedPreviousDepth.encoding="linear-depth",r=>!r.temporal],
 ["motion not aligned",d=>d.motion.aligned=false,r=>!r.temporal],
 ["frame gap",d=>d.previousNativeFrame=4,r=>!r.temporal],
 ["reset",d=>d.reset=true,r=>!r.temporal],
 ["disabled",d=>d.enabled=false,r=>r.path==="bypass"],
 ["bad dimensions",d=>d.width=0,r=>r.path==="bypass"],
 ["history not confirmed",d=>d.historyConfirmed=false,r=>!r.temporal],
 ["wrong color encoding",d=>d.color.encoding="linear",r=>r.path==="bypass"]
 ];
 for(const [name,mutate,check] of cases){const d=base();mutate(d);if(!check(selectRealismPath(d)))throw Error(name)}
 return {passed:cases.length,scope:"standalone host policy, not game hook"};
}
export {selectRealismPath,selfTest};
if(process.argv.includes('--self-test'))console.log(JSON.stringify(selfTest()));
