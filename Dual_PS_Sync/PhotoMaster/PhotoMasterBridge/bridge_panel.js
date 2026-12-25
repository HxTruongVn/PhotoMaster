const { app, core } = require("photoshop");
const uxp = require("uxp");
const fs = uxp.storage.localFileSystem;
const shell = uxp.shell;

const WS_URL = "ws://127.0.0.1:8765";
const {getExistingEntry,fileExists}=require("./file_access.js");
const {activeInfo,UXP_LIB,expandPlan}=require("./portrait_pipeline.js")(addLog);
const STORAGE_PY_KEY = "pm_python_path_v1"; // tương thích đường dẫn cũ
const STORAGE_PY_TOKEN_KEY = "pm_python_token_v2";
const STORAGE_TOOLS_KEY = "pm_python_tools_v1";

let ws = null;
let reconnectTimer = null;
const loadedAt = Date.now();
let autoPending = true;
let fastUntil = 0;

async function tryStartup() {
  if (!autoPending || isWsOpen() || isLaunchingPy) return;
  autoPending = false;
  await launchPythonTool(false, true);
}
let reconnectAttempts = 0;
let isLaunchingPy = false;
let abortRequested = false;

const dotEl = document.getElementById("dot");
const statusEl = document.getElementById("statusText");
const stepEl = document.getElementById("stepText");
const pyPathEl = document.getElementById("pyPathText");
const btnLaunchPy = document.getElementById("btnLaunchPy");
const btnReconnect = document.getElementById("btnReconnect");
const btnPickPy = document.getElementById("btnPickPy");
const progressBar = document.getElementById("progressBar");
const diagSocketEl = document.getElementById("diagSocket");
const diagPsEl = document.getElementById("diagPs");
const diagDocsEl = document.getElementById("diagDocs");
const diagPythonEl = document.getElementById("diagPython");
const diagLogEl = document.getElementById("diagLog");
const diagLines = [];
let currentJob = "";
let lastError = "";

function addLog(message, level = "info") {
  const stamp = new Date().toLocaleTimeString();
  diagLines.push(`[${stamp}] [${level.toUpperCase()}] ${String(message)}`);
  if (diagLines.length > 100) diagLines.shift();
  if (diagLogEl) {
    diagLogEl.textContent = diagLines.join("\n");
    diagLogEl.scrollTop = diagLogEl.scrollHeight;
  }
}

function setCheck(el, text, cls = "") {
  if (!el) return;
  el.textContent = text;
  el.className = `check-value ${cls}`;
}


function updatePyPathLabel(pyPath) {
  if (!pyPathEl) return;
  if (!pyPath) {
    pyPathEl.textContent = "Ứng dụng: chưa đồng bộ";
    pyPathEl.title = "";
    return;
  }
  const clean = String(pyPath).replace(/\//g, "\\");
  const shortName = clean.split("\\").pop() || clean;
  pyPathEl.textContent = `Ứng dụng: ${shortName}`;
  pyPathEl.title = clean;
}

function setUi(state, statusMsg, stepMsg) {
  if (dotEl) dotEl.className = "dot" + (state ? " " + state : "");
  if (statusEl && statusMsg !== undefined) statusEl.textContent = statusMsg;
  if (stepEl && stepMsg !== undefined) stepEl.textContent = stepMsg;
  if (progressBar) progressBar.style.width = state === "busy" ? "65%" : (state === "ok" ? "100%" : "0%");
  if (diagSocketEl) setCheck(diagSocketEl, isWsOpen() ? "Đã kết nối" : "Chưa kết nối", isWsOpen() ? "good" : "bad");
}

function isWsOpen() {
  return Boolean(ws && ws.readyState === WebSocket.OPEN);
}

function getSavedPyPath() { try { return localStorage.getItem(STORAGE_PY_KEY) || ""; } catch (_) { return ""; } }
function savePyPath(pyPath) {
  try { if (pyPath) localStorage.setItem(STORAGE_PY_KEY, pyPath); } catch (_) {}
  updatePyPathLabel(pyPath);
}
let mainPythonEntry = null;
async function saveMainPythonEntry(entry) {
  if (!entry || !entry.nativePath) return;
  mainPythonEntry = entry;
  savePyPath(entry.nativePath);
  try { localStorage.removeItem(STORAGE_PY_TOKEN_KEY); } catch (_) {}
  try { localStorage.setItem(STORAGE_PY_TOKEN_KEY, await fs.createPersistentToken(entry)); }
  catch (e) { addLog("Không lưu được token chương trình chính; dùng đường dẫn dự phòng: " + (e.message || e), "warn"); }
}
async function getMainPythonEntry() {
  if (mainPythonEntry) { try { if (mainPythonEntry.isFile) return mainPythonEntry; } catch (_) {} }
  try {
    const token = localStorage.getItem(STORAGE_PY_TOKEN_KEY);
    if (token) {
      const entry = await fs.getEntryForPersistentToken(token);
      if (entry && entry.isFile) { mainPythonEntry = entry; savePyPath(entry.nativePath); return entry; }
    }
  } catch (e) {
    addLog("Token chương trình chính không còn hợp lệ; cần chọn lại file: " + (e.message || e), "warn");
    try { localStorage.removeItem(STORAGE_PY_TOKEN_KEY); } catch (_) {}
  }
  const oldPath = getSavedPyPath();
  if (oldPath) {
    try { const entry = await getExistingEntry(oldPath); if (entry && entry.isFile) { await saveMainPythonEntry(entry); return entry; } } catch (_) {}
  }
  return null;
}
async function pickPythonEntry(primary=false) {
  let picked=null;
  try { picked=await fs.getFileForOpening({types:primary?["exe","pyw","py"]:["pyw","py"]}); }
  catch (_) { picked=await fs.getFileForOpening(); }
  const entry=Array.isArray(picked)?picked[0]:picked;
  return entry && entry.nativePath ? entry : null;
}
async function launchPythonTool(forcePick=false, automatic=false) {
  autoPending = false;
  if (isLaunchingPy) return;
  if (!forcePick && isWsOpen()) { sendJson({type:"trigger_run"}); return; }
  isLaunchingPy=true;
  try {
    let entry=forcePick?null:await getMainPythonEntry();
    if (automatic && (isWsOpen() || (ws && ws.readyState === WebSocket.CONNECTING))) return;
    if (automatic && !entry) {
      addLog("Chưa có đường dẫn hợp lệ. Bấm Chọn Photo Master để thiết lập tự mở.", "warn");
      return;
    }
    if (!entry) {
      setUi("busy","Chọn Photo Master...","Chọn PhotoMaster.exe hoặc PhotoMaster_Photoshop.pyw");
      entry=await pickPythonEntry(true);
      if (!entry) { setUi("","Chưa chọn ứng dụng","Đã hủy chọn chương trình chính"); return; }
      if (!/\.(exe|pyw|py)$/i.test(entry.nativePath)) throw Error("Chọn PhotoMaster.exe hoặc PhotoMaster_Photoshop.pyw");
      await saveMainPythonEntry(entry);
      if (isWsOpen()) {
        setUi("ok","Đã lưu vị trí ứng dụng","Đã kết nối. Đường dẫn mới dùng cho lần mở tiếp theo.");
        return;
      }
    }
    const winPath=entry.nativePath.replace(/\//g,"\\");
    setUi("busy","Đang khởi chạy Photo Master...",winPath);
    addLog("Yêu cầu mở Photo Master sau " + (Date.now()-loadedAt) + " ms");
    const error = await shell.openPath(winPath, "Mở chương trình Photo Master đã chọn để kết nối với Photoshop.");
    if (error) throw new Error(error);
    addLog("Đã yêu cầu Windows mở chương trình chính: "+winPath);
    if (!isWsOpen()) {
      fastUntil = Date.now()+10000;
      reconnectAttempts=0;
      connectWs();
    }
  } catch(err) { setUi("","Lỗi mở Photo Master",err.message||String(err)); addLog("Không mở được chương trình chính: "+(err.message||err),"error"); }
  finally { setTimeout(()=>{isLaunchingPy=false;},1200); }
}
if (btnLaunchPy) btnLaunchPy.addEventListener("click",()=>{
  if(isWsOpen()){addLog("Người dùng bấm Chạy; gửi trigger_run tới Python");sendJson({type:"trigger_run"});setUi("busy","Đã gửi lệnh chạy","Đang chờ ứng dụng xác nhận");}
  else launchPythonTool(false);
});
if (btnPickPy) btnPickPy.addEventListener("click",()=>launchPythonTool(true));

// Danh sách file Python mở rộng. Mỗi mục tự sinh một nút chạy trong panel.
function readPythonTools(){try{const v=JSON.parse(localStorage.getItem(STORAGE_TOOLS_KEY)||"[]");return Array.isArray(v)?v.filter(x=>x&&typeof x==="object"):[];}catch(_){return [];}}
function writePythonTools(items){try{localStorage.setItem(STORAGE_TOOLS_KEY,JSON.stringify(items));return true;}catch(e){addLog("Không lưu được danh sách công cụ: "+(e.message||e),"error");return false;}}
function makeToolId(){return "pytool_"+Date.now()+"_"+Math.floor(Math.random()*100000);}
async function saveToolEntry(entry,oldItem=null){
  const token=await fs.createPersistentToken(entry);
  const item=oldItem||{id:makeToolId(),name:entry.name||"Python tool"};
  item.path=entry.nativePath;item.token=token;item.fileName=entry.name||item.fileName||"script.py";
  return item;
}
async function resolveToolEntry(tool){
  if(tool.token){try{const e=await fs.getEntryForPersistentToken(tool.token);if(e&&e.isFile)return e;}catch(_){}}
  if(tool.path){try{const e=await getExistingEntry(tool.path);if(e&&e.isFile)return e;}catch(_){}}
  return null;
}
function renderPythonTools(){
  const host=document.getElementById("pythonToolsList");if(!host)return;host.textContent="";
  const tools=readPythonTools();
  if(!tools.length){const empty=document.createElement("div");empty.className="tools-empty";empty.textContent="Chưa có công cụ bổ sung. Chọn + Thêm file để tạo nút chạy.";host.appendChild(empty);return;}
  for(const tool of tools){
    const row=document.createElement("div");row.className="tool-row";row.dataset.toolId=tool.id;
    const name=document.createElement("input");name.className="tool-name";name.type="text";name.value=tool.name||tool.fileName||"Python tool";name.title="Tên hiển thị";
    const file=document.createElement("div");file.className="tool-file";file.textContent=tool.fileName||tool.path||"Chưa có đường dẫn";
    const actions=document.createElement("div");actions.className="tool-actions";
    for(const [action,label,cls] of [["run","▶ Chạy","tool-run"],["rename","Lưu tên",""],["replace","Đổi file",""],["remove","Xóa","tool-remove"]]){const b=document.createElement("button");b.type="button";b.dataset.action=action;b.textContent=label;if(cls)b.className=cls;actions.appendChild(b);}
    row.appendChild(name);row.appendChild(file);row.appendChild(actions);host.appendChild(row);
  }
}
async function addPythonTool(){
  try{const entry=await pickPythonEntry();if(!entry)return;const item=await saveToolEntry(entry);const tools=readPythonTools();tools.push(item);if(writePythonTools(tools)){renderPythonTools();addLog("Đã thêm công cụ Python: "+item.fileName);}}
  catch(e){addLog("Không thêm được file Python: "+(e.message||e),"error");}
}
const btnAddPythonTool=document.getElementById("btnAddPythonTool");
if(btnAddPythonTool)btnAddPythonTool.addEventListener("click",addPythonTool);
const pythonToolsList=document.getElementById("pythonToolsList");
if(pythonToolsList)pythonToolsList.addEventListener("click",async(event)=>{
  const button=event.target&&event.target.closest?event.target.closest("button[data-action]"):null;if(!button)return;
  const row=button.closest(".tool-row");if(!row)return;
  const tools=readPythonTools();const index=tools.findIndex(x=>x.id===row.dataset.toolId);if(index<0)return;
  const tool=tools[index];const nameInput=row.querySelector(".tool-name");
  if(button.dataset.action==="run"){
    try{const entry=await resolveToolEntry(tool);if(!entry){row.querySelector(".tool-file").textContent="Không tìm thấy file — hãy chọn Đổi file";addLog("Không tìm thấy file công cụ: "+(tool.fileName||tool.name),"warn");return;}
      await shell.openPath(entry.nativePath.replace(/\//g,"\\"));addLog("Đã yêu cầu Windows mở công cụ: "+entry.nativePath);
    }catch(e){addLog("Lỗi chạy công cụ: "+(e.message||e),"error");}
  }else if(button.dataset.action==="rename"){
    const name=String(nameInput.value||"").trim();if(!name){addLog("Tên công cụ không được để trống","warn");return;}tools[index].name=name;if(writePythonTools(tools)){renderPythonTools();addLog("Đã đổi tên công cụ: "+name);}
  }else if(button.dataset.action==="replace"){
    try{const entry=await pickPythonEntry();if(!entry)return;tools[index]=await saveToolEntry(entry,tools[index]);if(writePythonTools(tools)){renderPythonTools();addLog("Đã cập nhật file công cụ: "+entry.name);}}
    catch(e){addLog("Không thay được file công cụ: "+(e.message||e),"error");}
  }else if(button.dataset.action==="remove"){
    tools.splice(index,1);if(writePythonTools(tools)){renderPythonTools();addLog("Đã gỡ công cụ khỏi UXP; file trên máy không bị xóa");}
  }
});

async function runDiagnostics() {
  addLog("Bắt đầu kiểm tra chẩn đoán");
  setCheck(diagSocketEl, isWsOpen() ? "Đã kết nối" : "Chưa kết nối", isWsOpen() ? "good" : "bad");
  setCheck(diagPythonEl, "Đang kiểm tra…");
  setCheck(diagPsEl, "Đang kiểm tra…");
  setCheck(diagDocsEl, "Đang kiểm tra…");
  const path = getSavedPyPath();
  try {
    const exists = await fileExists(path);
    setCheck(diagPythonEl, exists ? "Tìm thấy" : "Không truy cập được", exists ? "good" : "warn");
    addLog(`Kiểm tra ứng dụng: ${exists ? "tìm thấy" : "không thấy/không có quyền"} (${path || "trống"})`, exists ? "info" : "warn");
  } catch (e) {
    setCheck(diagPythonEl, "Lỗi kiểm tra", "bad");
    addLog(`Lỗi kiểm tra đường dẫn ứng dụng: ${e.message || e}`, "error");
  }
  try {
    const version = app?.version || "không rõ";
    const count = app.documents.length;
    setCheck(diagPsEl, `Đang chạy · ${version}`, "good");
    setCheck(diagDocsEl, String(count), count ? "good" : "warn");
    addLog(`Photoshop ${version}; số tài liệu đang mở: ${count}`);
  } catch (e) {
    setCheck(diagPsEl, "Không đọc được API", "bad");
    setCheck(diagDocsEl, "—", "");
    addLog(`Không truy cập được Photoshop API: ${e.message || e}`, "error");
  }
  addLog(`Job hiện tại: ${currentJob || "không có"}${lastError ? `; lỗi gần nhất: ${lastError}` : ""}`);
  addLog("Lưu ý: plugin không thể xác định trực tiếp process Python hay kiểm tra Windows Firewall từ UXP.");
}

const btnRunDiag = document.getElementById("btnRunDiag");
if (btnRunDiag) btnRunDiag.addEventListener("click", runDiagnostics);
const btnCopyDiag = document.getElementById("btnCopyDiag");
if (btnCopyDiag) btnCopyDiag.addEventListener("click", async () => {
  const report = [
    "PhotoMaster Bridge diagnostic",
    `Timestamp: ${new Date().toISOString()}`,
    `Endpoint: ${WS_URL}`,
    `WebSocket: ${isWsOpen() ? "connected" : "disconnected"}`,
    `App path: ${getSavedPyPath()}`,
    `Current job: ${currentJob || "none"}`,
    `Last error: ${lastError || "none"}`,
    "--- Event log ---",
    diagLines.join("\n")
  ].join("\n");
  try {
    await navigator.clipboard.writeText(report);
    addLog("Đã sao chép báo cáo chẩn đoán", "info");
  } catch (e) {
    addLog(`Không sao chép được báo cáo (quyền clipboard/API): ${e.message || e}`, "error");
    if (diagLogEl) diagLogEl.textContent = report;
  }
});

// F2 chỉ được xử lý bởi listener toàn cục của ứng dụng Python.
// Không bắt phím ở panel để tránh cùng một phím gửi trigger_run hai lần.

try {
  uxp.entrypoints.setup({
    commands: {
      launchPythonCommand: () => launchPythonTool(false),
    },
    panels: {
      photoMasterPanel: {
        show() {
          if (!isWsOpen()) {
            connectWs();
          }
        },
      },
    },
  });
} catch (e) { addLog("Lỗi đăng ký UXP: "+e,"error"); }

function watchTabs(socketObj) {
  let last = "";
  function poll() {
    if (ws !== socketObj || !isWsOpen()) return;
    try {
      if (!currentJob) {
        const info = activeInfo();
        const sig = JSON.stringify([info.id, info.name, info.history]);
        if (sig !== last) {
          sendJson({type:"active_doc", ...info});
          last = sig;
        }
      }
    } catch (_) { /* transient during open/close; retry */ }
    setTimeout(poll, 600);
  }
  poll();
}

// ======================
// ĐIỀU PHỐI WEBSOCKET & EXECUTE AS MODAL
// ======================
function sendJson(obj) {
  if (isWsOpen()) {
    ws.send(JSON.stringify(obj));
  }
}

async function handleRunPipeline(msg) {
  const { reqId, jobId, items, config } = msg;
  abortRequested = false;
  currentJob = jobId;
  addLog(`Bắt đầu job ${jobId}; các bước: ${(items || []).join(", ")}`);
  setUi("busy", "Đang chạy: " + jobId, "Khởi tạo...");

  try {
    let finalResult = "";
    await core.executeAsModal(
      async (executionContext) => {
        const checkAbort = () => {
          if (abortRequested || executionContext.isCancelled) {
            throw new Error("__USER_ABORTED__");
          }
        };

        if (config && config.expectedId && activeInfo().id !== config.expectedId)
          throw new Error("Tab Photoshop đã thay đổi. Hãy lấy lại ảnh trước khi chạy.");
        if (!items.every(i=>["BACKUP","PORTRAIT","open_src","require_doc","doc_info"].includes(i)))
          throw Error("Cần bản Photo Master tương thích");
        const plan = expandPlan(items);
        const ctx = {
          doc: app.documents.length > 0 ? app.activeDocument : null,
          result: "",
        };

        for (const blk of plan) {
          try {
            for (const stepName of blk.steps) {
              checkAbort();
              const fn = UXP_LIB[stepName];
              if (!fn) throw new Error(`Không thấy bước UXP '${stepName}'`);
              setUi("busy", "Đang chạy: " + jobId, "Bước: " + stepName);
              sendJson({ type: "progress", reqId, step: stepName });
              await fn(ctx, config || {}, checkAbort, executionContext);
              if (app.documents.length > 0 && !ctx.doc) {
                ctx.doc = app.activeDocument;
              }
            }
          } catch (blkErr) {
            if (String(blkErr.message).includes("__USER_ABORTED__")) throw blkErr;
            if (blk.optional_tag) {
              ctx.result = `${blk.optional_tag}:${blkErr.message}`;
            } else {
              throw blkErr;
            }
          }
        }
        finalResult = config && config.returnInfo ? JSON.stringify(activeInfo()) : (ctx.result || "");
      },
      { commandName: "PhotoMaster: " + jobId }
    );

    currentJob = "";
    addLog(`Hoàn tất job ${jobId}`);
    setUi("ok", "Đã kết nối Photo Master", "Hoàn tất: " + jobId);
    sendJson({ type: "done", reqId, ok: true, result: finalResult });
  } catch (err) {
    const isAborted = String(err.message).includes("__USER_ABORTED__");
    currentJob = "";
    lastError = isAborted ? "" : (err.message || String(err));
    addLog(`${isAborted ? "Đã hủy" : "Lỗi job " + jobId}: ${err.message || err}`, isAborted ? "warn" : "error");
    setUi(
      isAborted ? "busy" : "",
      "Đã kết nối Photo Master",
      isAborted ? "Đã dừng theo yêu cầu" : "Lỗi: " + err.message
    );
    sendJson({
      type: "done",
      reqId,
      ok: false,
      aborted: isAborted,
      error: err.message || String(err),
    });
  }
}

function clearReconnectTimer() {
  if (reconnectTimer) {
    clearTimeout(reconnectTimer);
    reconnectTimer = null;
  }
}

function connectWs() {
  clearReconnectTimer();
  if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
    return;
  }

  setUi("busy", "Đang kết nối Photo Master...", `Cổng 127.0.0.1:8765 (lần ${reconnectAttempts + 1})`);
  let socketObj = null;
  try {
    socketObj = new WebSocket(WS_URL);
  } catch (e) {
    scheduleReconnect("Lỗi mở socket: " + e.message);
    return;
  }
  ws = socketObj;

  socketObj.onopen = () => {
    if (ws !== socketObj) return;
    reconnectAttempts = 0;
    autoPending = false;
    fastUntil = 0;
    watchTabs(socketObj);
    addLog("Đã kết nối Photo Master sau " + (Date.now()-loadedAt) + " ms kể từ khi nạp plugin");
    setUi("ok", "Đã kết nối Photo Master", "Nhấn F2 trong Ps hoặc bấm nút để chạy");
  };

  socketObj.onmessage = (event) => {
    if (ws !== socketObj) return;
    let msg;
    try {
      msg = JSON.parse(event.data);
    } catch (_) {
      return;
    }
    if (msg.type === "sync_path" && msg.pyPath) {
      // A connection identifies the running copy. Only a user pick may change
      // the executable that this panel launches on the next Photoshop startup.
      const saved = getSavedPyPath();
      if (!saved || saved.toLowerCase() !== String(msg.pyPath).toLowerCase()) {
        addLog("Thư mục ứng dụng đã thay đổi hoặc chưa thiết lập. Dùng Chọn Photo Master để lưu vị trí mới.", "warn");
        if (stepEl) stepEl.textContent = "Chọn Photo Master để lưu vị trí tự mở cho lần sau.";
      }
      updatePyPathLabel(msg.pyPath);
      addLog(`Đã đồng bộ đường dẫn ứng dụng: ${msg.pyPath}`);
    } else if (msg.type === "abort") {
      abortRequested = true;
      addLog("Python yêu cầu hủy pipeline UXP", "warn");
      setUi("busy", "Đã kết nối Photo Master", "Đang hủy thao tác...");
    } else if (msg.type === "run_pipeline") {
      if (msg.jobId === "docinfo" && msg.config && msg.config.returnInfo) {
        try {
          sendJson({type:"done",reqId:msg.reqId,ok:true,result:JSON.stringify(activeInfo())});
        } catch (err) {
          sendJson({type:"done",reqId:msg.reqId,ok:false,error:String(err)});
        }
      } else if (currentJob) {
        sendJson({type:"done",reqId:msg.reqId,ok:false,error:"Photoshop đang bận, thử lại sau."});
      } else {
        handleRunPipeline(msg);
      }
    }
  };

  socketObj.onclose = () => {
    if (ws !== socketObj) return;
    ws = null;
    if (autoPending) {
      tryStartup().finally(() => { if (!ws) scheduleReconnect("Đang chờ ứng dụng"); });
      return;
    }
    addLog("WebSocket đã đóng; sẽ thử kết nối lại", "warn");
    scheduleReconnect("Chưa thấy ứng dụng lắng nghe trên cổng 8765");
  };

  socketObj.onerror = () => {
    try {
      socketObj.close();
    } catch (_) {}
  };
}

function scheduleReconnect(reason) {
  if (reconnectTimer) return;
  reconnectAttempts += 1;
  const delayMs = Date.now() < fastUntil ? 400 : Math.min(4000, 1000 + (reconnectAttempts - 1) * 750);
  setUi("", "Đang chờ ứng dụng (8765)...", `${reason} — thử lại sau ${(delayMs / 1000).toFixed(1)}s`);
  reconnectTimer = setTimeout(() => {
    reconnectTimer = null;
    connectWs();
  }, delayMs);
}

if (btnReconnect) {
  btnReconnect.addEventListener("click", () => {
    reconnectAttempts = 0;
    clearReconnectTimer();
    if (ws) {
      try {
        ws.close();
      } catch (_) {}
      ws = null;
    }
    connectWs();
  });
}

updatePyPathLabel(getSavedPyPath());
renderPythonTools();
addLog(`Panel khởi tạo; endpoint ${WS_URL}`);
connectWs();
