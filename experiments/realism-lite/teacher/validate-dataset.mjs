// Dataset provenance and split checks. No EXR pixel validation.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
function validateDataset(records){
 const errors=[], assets=new Map(),scenes=new Map(),pairs=new Set();
 const hash=x=>typeof x==="string"&&/^[a-f0-9]{64}$/.test(x);
 if(!Array.isArray(records)||!records.length)return {ok:false,errors:["No manifests"]};
 for(const [i,r] of records.entries()){
  const fail=m=>errors.push(`record ${i}: ${m}`);
  if(!r||r.schema!==1||!["train","validation","test"].includes(r.split)||typeof r.asset_id!=="string"||!r.asset_id.trim()){fail("invalid schema/split/asset");continue}
  if(!["CC0-1.0","CC-BY-4.0","CC-BY-3.0"].includes(r.license)||typeof r.source_url!=="string"||!r.source_url.startsWith("https://")||typeof r.credit!=="string"||!r.credit.trim())fail("missing provenance");
  if(!hash(r.scene_sha256)||!Number.isInteger(r.frame)||!Number.isInteger(r.width)||r.width<64||r.width>1920||!Number.isInteger(r.height)||r.height<64||r.height>1080||r.encoding!=="scene-linear multilayer EXR")fail("invalid scene metadata");
  for(const name of ["input","target"]){const f=r.files?.[name];if(!f||f.file!==name+".exr"||!hash(f.sha256)||!Number.isSafeInteger(f.bytes)||f.bytes<=0)fail("invalid "+name+" file metadata")}
  if(r.files?.input?.sha256===r.files?.target?.sha256)fail("identical file hashes");
  const asset=r.asset_id.trim().toLowerCase(), scene=r.scene_sha256;
  if(assets.has(asset)&&assets.get(asset)!==r.split)fail("asset shared across splits");
  if(scenes.has(scene)&&scenes.get(scene)!==r.split)fail("scene shared across splits");
  assets.set(asset,r.split);scenes.set(scene,r.split);
  const pair=scene+":"+r.frame+":"+r.width+":"+r.height;
  if(pairs.has(pair))fail("duplicate scene/frame/size");
  pairs.add(pair);
 }
 for(const s of ["train","validation","test"])if(!records.some(r=>r?.split===s))errors.push("missing split "+s);
 return {ok:errors.length===0,errors,records:records.length,assets:assets.size};
}
export {validateDataset};
const base={"schema":1,"source_url":"https://example.org/asset","license":"CC0-1.0","credit":"Fixture","frame":1,"width":640,"height":400,"encoding":"scene-linear multilayer EXR","files":{"input":{"file":"input.exr","sha256":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","bytes":10},"target":{"file":"target.exr","sha256":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb","bytes":12}}};
const good=["train","validation","test"].map((split,i)=>({...base,split,asset_id:"asset"+i,scene_sha256:String(i+1).repeat(64)}));
if(process.argv[2]==='--self-test'){
 const tests=[[good,true],[[],false],[good.slice(0,2),false],[[...good,{...good[0],split:"test"}],false],[[...good,{...good[0]}],false],[[{...good[0],license:"unknown"},...good.slice(1)],false],[[{...good[0],files:{...base.files,target:{...base.files.target,sha256:base.files.input.sha256}}},...good.slice(1)],false],[[...good,{...good[0],asset_id:"another",split:"test",frame:2}],false]];for(const [r,want] of tests)if(validateDataset(r).ok!==want)throw Error("validator failed");console.log("8/8 metadata tests passed");
}else{
 const paths=process.argv.slice(2), records=paths.map(p=>JSON.parse(fs.readFileSync(p,'utf8')));const report=validateDataset(records);
 if(report.ok)for(const [i,r] of records.entries())for(const name of ["input","target"]){const f=r.files[name],p=path.join(path.dirname(paths[i]),f.file);try{const bytes=fs.readFileSync(p);if(bytes.length!==f.bytes||crypto.createHash('sha256').update(bytes).digest('hex')!==f.sha256)throw Error("hash/size mismatch");}catch(e){report.errors.push(p+": "+e.message);report.ok=false;}}
 console.log(JSON.stringify(report,null,2));if(!report.ok)process.exitCode=1;
}
