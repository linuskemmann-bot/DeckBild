// Renderer-independent routing contract. No GPU calls or game modifications.
// A host must prove these capabilities; selected user settings are not evidence.
export function chooseRealismRoute(frame) {
  if(!frame || frame.enabled!==true) return "bypass";
  const common=frame.nativeFrame===true&&frame.orderVerified===true&&
    frame.colorReadable===true&&frame.encodingVerified===true&&
    frame.resourceStatesVerified===true&&frame.lifetimeVerified===true&&
    frame.adapterVerified===true;
  if(!common)return "bypass";
  if(frame.stage==="scene"&&frame.preUI===true&&frame.geometryAligned===true&&
     frame.maskVerified===true)return "scene";
  // A separate color-only implementation would need independent validation.
  if(frame.stage==="presentation"&&frame.colorOnlyValidated===true&&
     frame.allowColorOnly===true&&frame.uiProtectionVerified===true)return "color-only";
  return "bypass";
}
