import assert from "node:assert/strict";
import {chooseRealismRoute} from "./route-contract.mjs";
const verified={enabled:true,nativeFrame:true,orderVerified:true,colorReadable:true,
 encodingVerified:true,resourceStatesVerified:true,lifetimeVerified:true,
 adapterVerified:true,stage:"scene",preUI:true,geometryAligned:true,maskVerified:true};
let checks=0;
for(const upscaler of ["none","fsr2","fsr3","fsr4","xess","dlss","taau","other","unknown"]){
 for(const fg of ["off","xefg","fsrfg","lsfg","other"]){
   const f={...verified,upscaler,fg};
   assert.equal(chooseRealismRoute(f),"scene");checks++;
   for(const flag of Object.keys(verified).filter(k=>verified[k]===true)){
     assert.equal(chooseRealismRoute({...f,[flag]:false}),"bypass");checks++;
     assert.equal(chooseRealismRoute({...f,[flag]:undefined}),"bypass");checks++;
   }
   const p={...f,stage:"presentation",colorOnlyValidated:true,allowColorOnly:true,uiProtectionVerified:true};
   assert.equal(chooseRealismRoute(p),"color-only");checks++;
   for(const k of ["colorOnlyValidated","allowColorOnly","uiProtectionVerified"]){
     assert.equal(chooseRealismRoute({...p,[k]:false}),"bypass");checks++;
   }
 }
}
assert.equal(chooseRealismRoute(null),"bypass");checks++;
console.log("route_contract_checks="+checks+" (policy only; not adapter or GPU compatibility)");
