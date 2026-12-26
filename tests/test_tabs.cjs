const vm=require('vm'),assert=require('assert'),src=require('fs').readFileSync('PhotoMasterBridge/bridge_panel.js','utf8');
(async()=>{
const sent=[],timers=[],buttons={},status={};
let socket,opens=0; const launched=[];
class WS{constructor(){socket=this;this.readyState=1} send(x){sent.push(JSON.parse(x))}}
WS.OPEN=1;WS.CONNECTING=0;
const app={documents:[],open:async entry=>{opens++;app.activeDocument={id:1,name:'Ảnh 1.psd'};app.documents.push(app.activeDocument);return app.activeDocument}};
let ctx={require:()=>({app,shell:{openPath:async path=>{launched.push(path);return ""}},core:{executeAsModal:async fn=>fn({})},storage:{localFileSystem:{getEntryWithUrl:async path=>({isFile:true})}},entrypoints:{setup(){}}}),document:{getElementById:id=>id==="statusText"?status:id.startsWith("btn")?{addEventListener:(event,fn)=>buttons[id]=fn}:null,addEventListener(){}},localStorage:{getItem:()=>null},WebSocket:WS,setTimeout:(fn,ms)=>{const t={fn,ms};timers.push(t);return t},clearTimeout:t=>{const i=timers.indexOf(t);if(i>=0)timers.splice(i,1)}};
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
vm.runInNewContext(src,ctx);
socket.onopen()
assert.deepEqual(sent,[{type:'bridge_ready'}]);assert.equal(timers.length,0)
await ctx.handleRunPipeline({jobId:'open',reqId:'open',items:['open_src','require_doc','doc_info'],config:{srcPath:'C:/Ảnh 1.psd',returnInfo:true}})
assert.equal(JSON.parse(sent.at(-1).result).id,1)
assert.equal(opens,1)
const before=sent.length
app.activeDocument={id:2,name:'Ảnh 1.psd'}
for(let i=0;i<150;i++)app.activeDocument.activeHistoryState={id:i}
assert.equal(sent.length,before)
assert.equal(timers.length,0)
socket.onmessage({data:JSON.stringify({type:'run_pipeline',jobId:'docinfo',reqId:'read1',config:{returnInfo:true}})})
assert.equal(JSON.parse(sent.at(-1).result).history,149)
assert.equal(JSON.parse(sent.at(-1).result).id,2)
await ctx.handleRunPipeline({jobId:'test',items:['require_doc'],config:{expectedId:1}})
assert(!sent.at(-1).ok)
app.documents=[]
socket.onmessage({data:JSON.stringify({type:'run_pipeline',jobId:'docinfo',reqId:'read2',config:{returnInfo:true}})})
assert.equal(JSON.parse(sent.at(-1).result).id,0)
function tick(){
  assert.equal(timers.length,1);
  timers.shift().fn();
}
const first=socket;
first.onclose();
tick();
const second=socket;
assert.notEqual(second,first);
second.onerror(); // UXP sometimes never follows with close
tick();
assert.notEqual(socket,second);
tick(); // CONNECTING with no events
tick();
socket.onopen();
first.onclose(); second.onerror(); // delayed events must not stop the live socket
assert.equal(timers.length,0);
assert.equal(sent.at(-1).type,"bridge_ready");
socket.onmessage({data:JSON.stringify({type:"sync_path",heartbeat:true,pyPath:"X:/PhotoMaster_Photoshop.pyw"})});
tick();
assert.equal(sent.at(-1).type,"ping");
socket.onmessage({data:'{"type":"pong"}'});
tick(); tick(); // no pong on the next check
tick(); socket.onopen();
assert.equal(sent.at(-1).type,"bridge_ready");
assert.equal(launched.length,0);
console.log("PASS reconnect after close, missing close event, stuck handshake, stale socket and lost pong");
const remembered=new Map()
ctx.localStorage.getItem=k=>remembered.get(k)
ctx.localStorage.setItem=(k,v)=>remembered.set(k,v)
ctx.localStorage.removeItem=k=>remembered.delete(k)
const selected={nativePath:"X:/Ảnh mới/PhotoMaster_Photoshop.pyw",isFile:true}
const storage=vm.runInNewContext("fs",ctx)
storage.getFileForOpening=async()=>selected
storage.createPersistentToken=async()=> "selected"
socket.onmessage({data:JSON.stringify({type:"sync_path",pyPath:"Y:/other.pyw"})})
assert(!ctx.getSavedPyPath())
await ctx.launchPythonTool(true)
assert.equal(ctx.getSavedPyPath(),selected.nativePath)
socket.onmessage({data:JSON.stringify({type:"sync_path",pyPath:"Z:/other.pyw"})})
assert.equal(ctx.getSavedPyPath(),selected.nativePath)
const click = id => buttons[id]();
const settle = () => new Promise(resolve=>setImmediate(resolve));
const ready = () => {
  socket.readyState=WS.OPEN;
  socket.onopen();
  socket.onmessage({data:JSON.stringify({type:"sync_path",heartbeat:true,pyPath:"D:/untrusted.exe"})});
};
const closeApp = () => {
  socket.readyState=3;
  socket.onclose();
};
const showsSent = () => sent.filter(m=>m.type==="show_app").length;
const exportsSent = () => sent.filter(m=>m.type==="trigger_run").length;
const pickedPath = selected.nativePath.replaceAll("/", "\\");
const pong = () => socket.onmessage({data:'{"type":"pong"}'});
let picks=0;
storage.getFileForOpening=async()=>{picks++;return selected};
storage.getEntryForPersistentToken=async()=>{throw Error("expired")};
vm.runInNewContext("mainPythonEntry=null",ctx);
closeApp();
await click("btnLaunchPy");
socket.readyState=WS.CONNECTING;
await click("btnLaunchPy");
assert.deepEqual(launched,[pickedPath]);
ready();
await click("btnReconnect");
pong();
assert.equal(exportsSent(),0);
assert.equal(launched.length,1);
closeApp();
// Windows must be asked to launch directly inside the click, before any timer or error.
const offlineClick=click("btnReconnect");
assert.deepEqual(launched,[pickedPath,pickedPath]);
await offlineClick;
socket.readyState=WS.CONNECTING;
await click("btnReconnect");
assert.equal(launched.length,2);
ready();
assert.equal(exportsSent(),0);
click("btnLaunchPy");
click("btnLaunchPy");
pong();
assert.equal(exportsSent(),0);
assert.equal(showsSent(),1);
click("btnReconnect"); // OPEN socket with dead Python, pong never arrives
tick();
await settle();
assert.equal(launched.length,3);
ready();
assert.equal(exportsSent(),0);
assert.equal(showsSent(),1);
click("btnLaunchPy");
tick();
await settle();
assert.equal(launched.length,4);
ready();
closeApp();
tick(); // passive retry already in progress, no close/error event yet
socket.readyState=WS.CONNECTING;
const retry=click("btnReconnect");
assert.equal(launched.length,5);
await retry;
ready();
click("btnReconnect");
socket.onmessage({data:JSON.stringify({type:"sync_path",heartbeat:true,pyPath:"D:/untrusted.exe"})});
assert.equal(timers[0].ms,3000);
pong();
assert.equal(launched.length,5);
assert.equal(exportsSent(),0);
assert.equal(showsSent(),1);
assert.equal(picks,0);
closeApp();
const shell=vm.runInNewContext("shell",ctx),openPath=shell.openPath;
shell.openPath=async()=>"Launcher unavailable";
await click("btnReconnect");
assert.match(status.textContent,/Lỗi mở/);
tick();
socket.onerror();
assert.match(status.textContent,/Lỗi mở/);
shell.openPath=openPath;
await click("btnReconnect");
assert.equal(launched.length,6);
vm.runInNewContext("fastUntil=Date.now()-1",ctx);
socket.onerror();
assert.match(status.textContent,/Chưa nhận phản hồi/);
tick();
ready();
assert.match(status.textContent,/Đã kết nối/);
assert.equal(exportsSent(),0);
console.log("PASS panel buttons: reopen after close, stale OPEN, saved launcher, no duplicate F2 or picker");
socket.readyState=3
launched.length=0;
const executable={nativePath:"X:/Studio Ảnh/PhotoMaster.exe",isFile:true}
let filter=[]
storage.getFileForOpening=async opts=>{filter=opts.types;return executable}
await ctx.launchPythonTool(true)
assert(filter.includes("exe") && filter.includes("pyw"))
assert.equal(launched.length,1)
assert.equal(launched[0].split(String.fromCharCode(92)).join("/"),executable.nativePath)
console.log('PASS: EXE launch, saved UXP path, JS open, no polling, explicit tab check, stale ID rejected, empty PS')

socket.readyState=1;
timers.length=0;
let listener;
ctx.require=()=>({action:{addNotificationListener:async (events,cb)=>{listener=cb}}});
await ctx.observeDocuments();
const start=sent.length;
listener();listener();listener();
assert.equal(timers.length,1);
assert.equal(timers[0].ms,300);
timers.pop().fn();
assert.deepEqual(sent.slice(start),[{type:"document_changed",manualSync:false,events:true}]);
await click("btnSync");
assert.equal(sent.at(-1).manualSync,true);
vm.runInNewContext("currentRequest='t';currentJob='render'",ctx);
await click("btnStop");
assert(vm.runInNewContext("abortRequested",ctx));
console.log("PASS one dirty notification per burst, manual sync and stop")
})()
