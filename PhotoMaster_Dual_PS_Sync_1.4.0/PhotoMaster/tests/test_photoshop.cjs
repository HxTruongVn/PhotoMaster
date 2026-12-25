const fs=require("fs"),vm=require("vm"),assert=require("assert");
let code=fs.readFileSync("PhotoMasterBridge/bridge_panel.js","utf8");
let source,work,logs=[],active,files=[],replies=[],fail=false;
const folder={createFile:async (name,options)=>({name,nativePath:name,write:async()=>{}})};
const app={documents:[]};
const ps={app,constants:{DocumentMode:{RGB:1},BitsPerChannelType:{EIGHT:8},AnchorPosition:{TOPLEFT:1},ResampleMethod:{NONE:1},ElementPlacement:{PLACEAFTER:1},SelectionType:{REPLACE:1,EXTEND:2},Intent:{RELATIVECOLORIMETRIC:1}},
action:{batchPlay:async commands=>commands.map(cmd=>{
 assert(app.activeDocument!==source);
 logs.push(cmd._obj);
 if(fail && cmd._obj==="transform")return {_obj:"error",message:"simulated transform error"};
 if(cmd._obj==="select"&&cmd._target[0]._ref==="layer")work.activeLayers=[work.layers.find(l=>l.id===cmd._target[0]._id)];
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
 work={id:11,width:10,height:10,mode:1,bitsPerChannel:8,layers:[],colorProfileName:'sRGB IEC61966-2.1',
 selection:{deselect:async()=>{},selectEllipse:async()=>{},inverse:async()=>{},expand:async()=>{}},
 flatten:async()=>{},resizeCanvas:async(w,h)=>{work.width=w;work.height=h},resizeImage:async(w,h,d)=>{work.resolution=d},
 saveAs:Object.fromEntries(['jpg','png','psd'].map(ext=>[ext,async f=>files.push(f.name)])),
 closeWithoutSaving:async()=>{app.activeDocument=source;app.documents=[source]}};
 makeLayer();app.activeDocument=work;app.documents.push(work);return work;
}};
app.activeDocument=source;app.documents=[source];
class WS {constructor(){this.readyState=1}send(x){replies.push(JSON.parse(x))}}
WS.OPEN=1;
const ctx={require:name=>name==='photoshop'?ps:{storage:{localFileSystem:{getEntryWithUrl:async p=>p.endsWith('raw')?{read:async()=>new ArrayBuffer(100)}:folder},formats:{binary:1}},entrypoints:{setup(){}}},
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
 console.log('PASS copy lifecycle, selection before transform, proof, PSD/JPEG, changed history, transform failure, changed tab');
})()
