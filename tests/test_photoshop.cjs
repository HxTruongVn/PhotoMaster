const fs=require("fs"),vm=require("vm"),assert=require("assert");
let code=fs.readFileSync("PhotoMasterBridge/bridge_panel.js","utf8");
let source,work,logs=[],active,files=[],replies=[],fail=false;
const folder={createFile:async (name,options)=>({name,nativePath:name,write:async()=>{}})};
const app={documents:[]};
const adjustments=[];let maskPresent=true;
const ps={app,constants:{DocumentMode:{RGB:1},BitsPerChannelType:{EIGHT:8},AnchorPosition:{TOPLEFT:1},ResampleMethod:{NONE:1},ElementPlacement:{PLACEAFTER:1},SelectionType:{REPLACE:1,EXTEND:2},Intent:{RELATIVECOLORIMETRIC:1}},
action:{batchPlay:async commands=>commands.map(cmd=>{
 assert(app.activeDocument!==source);
 logs.push(cmd._obj);
 if(cmd._obj==="get"&&cmd._target[0]._property==="hasUserMask") return {hasUserMask:maskPresent};
 if(cmd._obj==="make" && cmd.using?._obj==="adjustmentLayer") adjustments.push(cmd.using.type);
 if(cmd._obj==="make" && cmd.new?._class==="channel") maskPresent=true;
 if(fail && cmd._obj==="transform")return {_obj:"error",message:"simulated transform error"};
 if(cmd._obj==="select"&&cmd._target[0]._ref==="layer")work.activeLayers=[...(cmd.selectionModifier?work.activeLayers:[]),work.layers.find(l=>l.id===cmd._target[0]._id)];
 if(cmd._obj==="make"&&cmd._target)makeLayer();
 if(cmd._obj==="autoCutout")work.selection.bounds={left:1};
 return {};
})},
core:{executeAsModal:async cb=>cb({hostControl:{registerAutoCloseDocument(){},unregisterAutoCloseDocument(){}}})},
imaging:{getSelection:async()=>({sourceBounds:{left:1,top:2},imageData:{width:6,height:8,getData:async()=>new Uint8Array(48),dispose(){}}}),
createImageDataFromBuffer:async()=>({dispose(){}}),putSelection:async()=>{},putPixels:async()=>{}}};
function makeLayer(){
 let layer={id:work.layers.length+1,isBackgroundLayer:false,move:async()=>{work.layers.reverse()},duplicate:async()=>makeLayer()};
 work.layers.unshift(layer);work.activeLayers=[layer];return layer;
}
source={id:9,name:'base',activeHistoryState:{id:6},duplicate:async ()=>{
 work={activeHistoryState:{id:1},createLayer:async(opts)=>Object.assign(makeLayer(),opts),id:11,width:10,height:10,mode:1,bitsPerChannel:8,layers:[],colorProfileName:'sRGB IEC61966-2.1',
 selection:{deselect:async()=>{},selectEllipse:async()=>{},inverse:async()=>{},expand:async()=>{}},
 flatten:async()=>{},resizeCanvas:async(w,h)=>{work.width=w;work.height=h},resizeImage:async(w,h,d)=>{work.resolution=d},
 saveAs:Object.fromEntries(['jpg','png','psd'].map(ext=>[ext,async f=>files.push(f.name)])),
 closeWithoutSaving:async()=>{app.activeDocument=source;app.documents=[source]}};
 makeLayer();app.activeDocument=work;app.documents.push(work);return work;
}};
app.activeDocument=source;app.documents=[source];
class WS {constructor(){this.readyState=1}send(x){replies.push(JSON.parse(x))}}
WS.OPEN=1;
const ctx={require:name=>name==='photoshop'?ps:{storage:{localFileSystem:{getEntryWithUrl:async p=>p.endsWith('.warp')?{read:async()=>new Float32Array([0,1,0,1,0,1,0,1]).buffer}:p.endsWith('.rgb')?{read:async()=>new ArrayBuffer(36)}:p.endsWith('.alpha')?{read:async()=>new ArrayBuffer(12)}:p.endsWith('raw')?{read:async()=>new ArrayBuffer(100)}:folder},formats:{binary:1}},entrypoints:{setup(){}}},
document:{getElementById:()=>null,addEventListener(){}},localStorage:{getItem:()=>null},WebSocket:WS,setTimeout(){},clearTimeout(){}};
const hostRequire=ctx.require;
const modules={};
ctx.require=function(id){
 if(!id.startsWith('./')) return hostRequire(id);
 if(!(id in modules)){
   let module={exports:{}};
   const content=require('fs').readFileSync('PhotoMasterBridge/'+id,'utf8');
   vm.runInNewContext('(function(module,require){'+content+'\n})',ctx)(module,ctx.require);
   modules[id]=module.exports;
 }
 return modules[id];
};
vm.runInNewContext(code,ctx);
async function run(extra,ok=true){
 const config={expectedId:9,state:6,sourceW:10,sourceH:10,leftEyeX:.2,rightEyeX:.8,leftEyeY:.4,rightEyeY:.4,
 maskPath:'C:/mask.raw',eyeDist_pc:.2,eyeY_pc:.33,rotation:2,shift:0,spec:{w:160,h:200},dpi:300,psd:true,sharp:true,contrast:10,folder:'C:/tmp',base:'out',...extra};
 await ctx.handleRunPipeline({jobId:'test',items:['PORTRAIT'],config});
 const resp=replies.at(-1);
 assert.equal(resp.ok,ok,JSON.stringify(resp));
 assert(app.activeDocument===source && app.documents.length===1);return resp;
}
(async()=>{
 const res=await run({backupPath:'C:/input.png'});
 assert.equal(JSON.parse(res.result).selection.w,6);
 const sel=await run({backupPath:"C:/unused.png",selectionOnly:true});
 assert.equal(JSON.parse(sel.result).selection.w,6);
 await run({previewPath:'C:/proof.png'});
 await run({});
 assert.deepEqual(files,['input.png','proof.png','out.psd','out.jpg']);
 assert(logs.indexOf('autoCutout')<logs.indexOf('transform') && logs.includes('unsharpMask'));
 await run({state:7},false);
 fail=true;
 await run({},false);
 await run({expectedId:4},false);
 assert.equal(files.length,4);
 fail=false;
 const area={width:3,height:4,left:4,top:5,rgb:'C:/a.rgb',alpha:'C:/a.alpha',opacity:72,visible:true,name:'Test'};
 const writes=[];
 ps.imaging.putPixels=async o=>writes.push(o);
 await run({regions:[area],sharp:false,contrast:0,previewPath:"C:/test.png"});
 assert.equal(writes.length,1);
 assert.equal(writes[0].targetBounds.left,4);
 assert.equal(writes[0].documentID,11);
 await run({regions:[{...area,left:9}]},false);
 const native={...area,rgb:undefined,operation:"exposureCurve",amount:12};
 const selections=[];
 ps.imaging.putSelection=async o=>selections.push(o);
 const proof={sharp:false,contrast:0,previewPath:"C:/native.png"};
 maskPresent=false;
 await run({...proof,regions:[native,{...native,operation:"saturation",amount:-9}]});
 assert.equal(writes.length,1);
 assert.equal(adjustments.at(-2)._obj,"curves");
 assert.equal(adjustments.at(-2).adjustment[0].curve[1].horizontal,228);
 assert.equal(adjustments.at(-1).adjustment[0].saturation,-9);
 assert.equal(selections[0].targetBounds.top,5);
 await run({...proof,regions:[{...native,amount:110}]},false);
 await run({...proof,regions:[{...native,operation:"unknown"}]},false);
 ps.imaging.getPixels=async ({sourceBounds:b})=>{
   const width=b.right-b.left,height=b.bottom-b.top;
   return {imageData:{width,height,components:3,dispose(){},getData:async()=>
     Uint8Array.from({length:3*width*height},(_,i)=>b.top+Math.floor(i/3/width))}};
 };
 ps.imaging.createImageDataFromBuffer=async data=>({data,dispose(){}});
 await run({...proof,regions:[{...area,operation:"shoulderWarp",grid:"C:/x.warp",gridWidth:2,gridHeight:2}]});
 assert.equal(writes.at(-1).imageData.data[0],9);
 await run({...proof,regions:[{...area,operation:"blur",amount:20}]});
 assert(logs.includes("gaussianBlur"));
 console.log("PASS native curve, saturation, mask fallback, invalid intent, warp and blur");
 ps.imaging.putSelection=async o=>{work.selection.bounds={left:0,top:0}};
 let cachedBytes;
 folder.createFile=async name=>({name,nativePath:name,write:async buf=>{cachedBytes=buf.byteLength}});
 const caf={maskPath:"",sharp:false,contrast:0,previewPath:"C:/caf.png",spec:{w:3,h:4}};
 for(const maskPath of ["","C:/mask.raw"]){
   const before=logs.filter(x=>x==="fill").length;
   cachedBytes=0;
   await run({...caf,maskPath,cafSelection:"C:/mask.alpha",cafBlend:"C:/mask.alpha",cafCachePath:"C:/saved.rgb"});
   assert.equal(cachedBytes,36);
   assert.equal(logs.filter(x=>x==="fill").length,before+1);
   assert(work.layers.some(l=>l.name==="PM · CAF"));
   assert.equal(files.at(-1),"caf.png");
   await run({...caf,maskPath,cafPatch:"C:/patch.rgb",cafBlend:"C:/mask.alpha"});
   assert(work.layers.some(l=>l.name==="PM · CAF"));
   assert.equal(logs.filter(x=>x==="fill").length,before+1);
 }
 await run({...caf,cafSelection:"C:/bad.raw",cafBlend:"C:/mask.alpha"},false);
 console.log("PASS single-render native CAF, local patch, bad selection, source cleanup");
 source.width=10;source.height=10;source.selection={bounds:{left:1,top:2}};
 let saved;
 folder.createFile=async()=>({write:async buf=>{saved=Array.from(new Uint8Array(buf))}});
 ps.imaging.getSelection=async({documentID})=>{
   assert.equal(documentID,9);
   return {sourceBounds:{left:1,top:2},imageData:{width:3,height:2,getData:async()=>new Uint8Array([0,80,255,0,0,120]),dispose(){}}};
 };
 const read=async(state=6)=>{
   await ctx.handleRunPipeline({jobId:"selection",items:["read_selection"],config:{expectedId:9,state,path:'C:/tmp/m.raw'}});
   return replies.at(-1);
 };
 const n=logs.length;
 const mask=await read();
 assert(mask.ok,JSON.stringify(mask));
 assert.equal(JSON.parse(mask.result).y,2);
 assert.deepEqual(saved,[0,80,255,0,0,120]);
 assert(!(await read(7)).ok);
 source.selection.bounds=null;
 assert(!(await read()).ok);
 assert.equal(logs.length,n);
 console.log("PASS read original selection without changing source, stale and empty selection rejected");
 console.log('PASS masked patch and invalid bounds');
 console.log('PASS copy lifecycle, selection before transform, proof, PSD/JPEG, changed history, transform failure, changed tab');

 const request=async (type,config)=>{
   await ctx.handleRunPipeline({jobId:type,reqId:type,items:[type],config});
   return replies.at(-1);
 };
 const cfg={expectedId:9,state:6,w:10,h:10,path:"C:/mask.raw",ticket:"test"};
 ps.imaging.getPixels=async()=>({imageData:{width:10,height:10,components:3,
   getData:async()=>new Uint8Array(300),dispose(){}}});
 const oldWork=work;
 const tiny=await request("BACKUP",{...cfg,quick:true,backupPath:"C:/thumb.png"});
 assert.deepEqual(JSON.parse(tiny.result),{rgb:true,w:10,h:10,state:6});
 assert.strictEqual(oldWork,work);
 ps.imaging.putLayerMask=async req=>assert.equal(req.documentID,11);
 ps.imaging.getLayerMask=async req=>({imageData:{width:10,height:10,components:1,
   getData:async()=>new Uint8Array(100).fill(111),dispose(){}}});
 const start=await request("mask_start",cfg);
 assert(start.ok,JSON.stringify(start));
 const pair={...JSON.parse(start.result),ticket:cfg.ticket,path:cfg.path};
 assert.equal(pair.copy,11);
 assert(!(await request("mask_read",{...pair,layer:2})).ok);
 source.activeHistoryState.id++;
 assert(!(await request("mask_read",pair)).ok);
 source.activeHistoryState.id--;
 app.activeDocument=source;
 assert(!(await request("mask_read",pair)).ok);
 app.activeDocument=work;
 work.activeHistoryState.id=2;
 assert((await request("mask_read",pair)).ok);
 assert.equal(saved[0],111);
 work.activeHistoryState.id=3;
 assert(!(await request("mask_finish",{...pair,revision:2,apply:true})).ok);
 assert.strictEqual(app.activeDocument,work);
 assert((await request("mask_read",pair)).ok);
 assert((await request("mask_finish",{...pair,revision:3,apply:true})).ok);
 assert.strictEqual(app.activeDocument,source);
 assert(!(await request("mask_read",pair)).ok);
 assert((await request("mask_start",cfg)).ok);
 work.activeHistoryState.id++;
 const cancel=await request("mask_finish",{...pair,apply:false});
 assert(JSON.parse(cancel.result).kept);
 assert.equal(app.documents.length,2);
 console.log("PASS RGB preview without copy, mask round trip, stale edits, cancel keeps modified copy");
})()
