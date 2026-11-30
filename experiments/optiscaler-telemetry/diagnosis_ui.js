function DeckBildFrametimeGraph({values}) {
  const [picked,setPicked]=R.useState(null);
  const pts=Array.isArray(values)?values:[];
  const index=picked===null?pts.length-1:Math.min(picked,pts.length-1);
  const max=Math.max(16,...pts)*1.12;
  const xy=pts.map((v,i)=>[i*320/Math.max(1,pts.length-1),44-v*40/max]);
  const d=xy.map((p,i)=>(i?"L":"M")+p.join(",")).join(" ");
  const point=xy[index];
  return h("div", {style:{width:"100%",minWidth:0}},
    h("svg",{viewBox:"0 0 320 44",width:"100%",height:44,role:"img","aria-label":pts.length?"Frametime-Verlauf, aufeinanderfolgende Messblöcke":"Noch keine Frametime-Messwerte",
      tabIndex:pts.length?0:undefined,
      onPointerMove:e=>{if(!pts.length)return;const b=e.currentTarget.getBoundingClientRect();setPicked(Math.max(0,Math.min(pts.length-1,Math.round((e.clientX-b.left)/Math.max(1,b.width)*(pts.length-1)))));},
      onPointerLeave:()=>setPicked(null),
      onBlur:()=>setPicked(null),
      onKeyDown:e=>{if(!pts.length||!["ArrowLeft","ArrowRight"].includes(e.key))return;e.preventDefault();setPicked(Math.max(0,Math.min(pts.length-1,index+(e.key==="ArrowLeft"?-1:1))));}
    },
      pts.length>1&&h("path",{d:d+" L320,44 L0,44 Z",fill:"#57a98b",opacity:.13}),
      pts.length>1&&h("path",{d,fill:"none",stroke:"#57a98b",strokeWidth:1.6,strokeLinejoin:"round"}),
      !pts.length&&h("path",{d:"M0 22 H320",stroke:"currentColor",strokeOpacity:.25,strokeDasharray:"3 4"}),
      picked!==null&&point&&h("line",{x1:point[0],x2:point[0],y1:0,y2:44,stroke:"#57a98b",strokeDasharray:"3 3"}),
      point&&h("circle",{cx:point[0],cy:point[1],r:2.6,fill:"#57a98b"})
    ),
    picked!==null&&pts[index]!==undefined&&h("div",{style:{fontSize:11,color:"#a6cbd4",textAlign:"right"}},pts[index].toFixed(1).replace(".",",")+" ms")
  );
}
function liveCard(live, profile, scale, fg, ready) {
  const m=live?.measurement;
  const a=m?.adapter;
  const format=(v,d=0)=>Number.isFinite(v)?v.toFixed(d).replace(".",","):"–";
  const label={fontSize:12,opacity:.68,lineHeight:1.35};
  const line={borderTop:"1px solid rgba(255,255,255,.14)",margin:"3px 0"};
  const row={display:"flex",alignItems:"center",justifyContent:"space-between",gap:8};
  const liveGame=live?.kind==="active";
  const dimensions=(w,h)=>Number.isInteger(w)&&Number.isInteger(h)&&w>0&&h>0?w+" × "+h:"–";
  const res=dimensions(a?.render_width,a?.render_height);
  const target=dimensions(a?.upscale_width,a?.upscale_height);
  const api=({d3d12:"DirectX 12",d3d11:"DirectX 11",vulkan:"Vulkan"})[a?.api]||live?.graphics_api||"–";
  const gcd=(x,y)=>y?gcd(y,x%y):x;
  const aspect=target!=="–"?(()=>{const g=gcd(a.upscale_width,a.upscale_height);return a.upscale_width/g+":"+a.upscale_height/g;})():"–";
  const tech=(key,title,options,saved,selected)=>{
    const sig=live?.signals?.[key];
    const applied=ready&&profile.phase==="done";
    const value=options.find(([k])=>k===(applied?saved:selected))?.[1]||"–";
    // Existing loader evidence is not proof of actual selected algorithm.
    const state=sig?.state==="confirmed"&&sig?.runtime_verified===true?"Aktiv ✓":
      ["active","detected","confirmed"].includes(sig?.state)?"Erkannt":
      applied?"Eingestellt":"–";
    return h("div",{style:row,title:sig?.text||undefined},
      h("div",{style:{minWidth:0}},h("div",{style:label},title),h("div",{style:{fontWeight:650,fontSize:19,overflowWrap:"anywhere"}},value)),
      h("span",{style:{fontSize:12,color:state==="Aktiv ✓"?"#83c8a9":undefined,opacity:state==="Aktiv ✓"?1:.7}},state));
  };
  return h("section",{className:"dbx-live","aria-label":"Live-Diagnose",style:{display:"flex",flexDirection:"column",gap:13,minWidth:0}},
    h("div",{style:row},h("strong",null,"Live-Diagnose"),h("span",{style:{fontSize:11,color:liveGame?"#83c8a9":undefined,opacity:liveGame?1:.65}},liveGame?"● LIVE":"BEREIT")),
    h("div",{style:{display:"grid",gridTemplateColumns:"1fr 1fr",gap:14}},
      h("div",null,h("div",{style:label},"Native FPS"),h("div",{style:{fontSize:30,fontWeight:700,fontVariantNumeric:"tabular-nums"}},"–")),
      h("div",{title:"Gamescope-Präsentationsmessung; keine getrennte FG-Zählung."},h("div",{style:label},"Ausgabe-FPS"),h("div",{style:{fontSize:30,fontWeight:700,fontVariantNumeric:"tabular-nums"}},format(m?.presentation_fps)))),
    h(DeckBildFrametimeGraph,{values:m?.history_ms}),
    h("div",{style:row},h("span",{style:label},"Frametime"),h("strong",null,Number.isFinite(m?.frametime_ms)?format(m.frametime_ms,1)+" ms":"–")),
    h("div",{style:line}),
    tech("upscaling","Upscaling",scaleOptions,profile.scale,scale),
    tech("frame_generation","Frame Generation",fgOptions,profile.fg,fg),
    h("div",{style:line}),
    h("div",{style:{textAlign:"center",display:"flex",flexDirection:"column",gap:8}},
      h("div",{style:label},"Renderauflösung → Zielauflösung"),
      h("div",{style:{fontSize:16,fontWeight:650,fontVariantNumeric:"tabular-nums"}},res+" → "+target),
      h("div",{style:label},api+"  ·  HDR –  ·  "+aspect))
  );
}
