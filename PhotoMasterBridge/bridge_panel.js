const { app, core } = require("photoshop");
const uxp = require("uxp");
const fs = uxp.storage.localFileSystem;
const shell = uxp.shell;

const WS_URL = "ws://127.0.0.1:8765";
const {getExistingEntry,fileExists}=require("./file_access.js");
const {activeInfo,UXP_LIB,expandPlan}=require("./portrait_pipeline.js")(addLog);
const STORAGE_PY_KEY = "pm_python_path_v1"; // tương thích đường dẫn cũ
const STORAGE_PY_TOKEN_KEY = "pm_python_token_v2";

let ws = null;
let reconnectTimer = null;
let connectTimer = null;
let heartbeatTimer = null;
let canPing = false;
let waitingPong = false;
// A manual check belongs to one connection. Never replay an export on a new app.
let pendingAction = null;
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
let launchError = "";
let abortRequested = false;

const dotEl = document.getElementById("dot");
const statusEl = document.getElementById("statusText");
const stepEl = document.getElementById("stepText");
const pyPathEl = document.getElementById("pyPathText");
const btnLaunchPy = document.getElementById("btnLaunchPy");
const btnReconnect = document.getElementById("btnReconnect");
const btnPickPy = document.getElementById("btnPickPy");
const progressBar = document.getElementById("progressBar");
const progressTrack = document.getElementById("taskProgress");
const diagSocketEl = document.getElementById("diagSocket");
const diagPsEl = document.getElementById("diagPs");
const diagDocsEl = document.getElementById("diagDocs");
const diagPythonEl = document.getElementById("diagPython");
const diagLogEl = document.getElementById("diagLog");
const diagLines = [];
let currentJob = "";
let currentRequest = null;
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

const settings = document.getElementById("settings");
const docLabel = document.getElementById("docName");
const stopButton = document.getElementById("btnStop");
const syncButton = document.getElementById("btnSync");
const settingsButton = document.getElementById("btnSettings");
let manualSync = false;
try { manualSync = localStorage.getItem("pm_manual_sync") === "1"; } catch (_) {}
let eventReady = false, dirtyTimer = null;
function showDocument() {
  if (!docLabel) return;
  try { docLabel.textContent = app.documents.length ? app.activeDocument.name : "Chưa mở tài liệu"; }
  catch (_) { docLabel.textContent = "Photoshop đang bận"; }
}
function syncLabel() {
  if (syncButton) syncButton.textContent = manualSync ? "Đồng bộ · Thủ công" : "Đồng bộ · Thông minh";
}
function docInfo() {
  return {...activeInfo(), previewRGB:true, maskExchange:true, events:eventReady, manualSync};
}
function notifyChange() {
  dirtyTimer = null;
  showDocument();
  try { sendJson({type:"document_changed",manualSync,events:eventReady}); } catch (_) {}
}
function changed() {
  if (currentJob) return;
  if (dirtyTimer !== null) clearTimeout(dirtyTimer);
  dirtyTimer = setTimeout(notifyChange,300);
}
async function observeDocuments() {
  const action = require("photoshop").action;
  if (!action?.addNotificationListener) return;
  try {
    await action.addNotificationListener(["open","close","select","make","delete","set","transform"],changed);
    eventReady = true;
    if (isWsOpen()) notifyChange();
  } catch (e) { addLog("Dùng kiểm tra định kỳ · "+e.message,"warn"); }
}
if (settingsButton) settingsButton.addEventListener("click",()=>{
  settings.className = settings.className ? "" : "hidden";
});
if (syncButton) syncButton.addEventListener("click",()=>{
  manualSync = !manualSync;
  try { localStorage.setItem("pm_manual_sync",manualSync?"1":"0"); } catch (_) {}
  syncLabel();
  notifyChange();
});
if (stopButton) stopButton.addEventListener("click",()=>{
  if (!currentRequest || abortRequested) return;
  abortRequested = true;
  stopButton.disabled = true;
  setUi("busy","Đang dừng…","Chờ Photoshop kết thúc bước hiện tại");
});
function controls() {
  if (btnLaunchPy) {
    btnLaunchPy.textContent = (isWsOpen() ? "Hiện" : "Mở")+" Photo Master (Shift+F2)";
    btnLaunchPy.disabled = !!currentJob || isLaunchingPy;
  }
  if (stopButton) {
    stopButton.className = currentJob ? "" : "hidden";
    stopButton.disabled = abortRequested;
  }
  if (btnPickPy) btnPickPy.disabled = !!currentJob || isLaunchingPy;
  if (btnReconnect) btnReconnect.disabled = !!currentJob || isLaunchingPy;
  if (!currentJob && progressTrack) progressTrack.style.display = "none";
}
syncLabel();
showDocument();
observeDocuments();

function setUi(state, statusMsg, stepMsg) {
  controls();
  if (dotEl) dotEl.className = "dot" + (state ? " " + state : "");
  if (statusEl && statusMsg !== undefined) statusEl.textContent = statusMsg;
  if (stepEl && stepMsg !== undefined) stepEl.textContent = stepMsg;
  if (progressTrack && currentJob) progressTrack.style.display = "block";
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
  if (!forcePick && isWsOpen()) { showOrCheck(); return; }
  if (isLaunchingPy) return;
  if (!forcePick && Date.now() < fastUntil) {
    setUi("busy","Đang chờ Photo Master khởi động…","Đã gửi yêu cầu mở ứng dụng tới Windows.");
    return;
  }
  isLaunchingPy=true;
  launchError="";
  try {
    // Use the path explicitly picked by the user even if UXP invalidated the
    // previous File object. Never take the launch target from sync_path.
    const saved = forcePick ? "" : getSavedPyPath();
    let entry = forcePick ? null : (!automatic && /\.(exe|pyw|py)$/i.test(saved))
      ? {nativePath:saved} : await getMainPythonEntry();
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
    if (isWsOpen()) return;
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
  } catch(err) {
    if (isWsOpen()) return;
    launchError = err.message || String(err);
    setUi("", "Lỗi mở Photo Master", launchError + " · Kiểm tra tệp trong Chọn Photo Master…");
    addLog("Không mở được chương trình chính: " + launchError, "error");
  }
  finally { isLaunchingPy=false; controls(); }
}
if (btnLaunchPy) btnLaunchPy.addEventListener("click",()=>launchPythonTool(false));
if (btnPickPy) btnPickPy.addEventListener("click",()=>launchPythonTool(true));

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

// Windows handles F2 and Shift+F2. The panel never exports on launch.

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
  const owner = ws;
  abortRequested = false;
  currentJob = jobId;
  currentRequest = reqId;
  addLog(`Bắt đầu job ${jobId}; các bước: ${(items || []).join(", ")}`);
  if (progressBar) progressBar.style.width="0%";
  setUi("busy", "Đang xử lý", "Chuẩn bị…");

  try {
    let finalResult = "";
    await core.executeAsModal(
      async (executionContext) => {
        const checkAbort = () => {
          if (owner !== ws || abortRequested || executionContext.isCancelled) {
            throw new Error("__USER_ABORTED__");
          }
        };

        if (config && config.expectedId && activeInfo().id !== config.expectedId)
          throw new Error("Tab Photoshop đã thay đổi. Hãy lấy lại ảnh trước khi chạy.");
        if (!items.every(i=>["BACKUP","PORTRAIT","open_src","require_doc","doc_info","read_selection","mask_start","mask_read","mask_finish"].includes(i)))
          throw Error("Cần bản Photo Master tương thích");
        const plan = expandPlan(items);
        const ctx = {
          doc: app.documents.length > 0 ? app.activeDocument : null,
          result: "",
          progress: (value, step) => {
            checkAbort();
            setUi("busy","Đang xử lý",step);
            if (progressBar) progressBar.style.width = Math.round(value*100)+"%";
            executionContext.reportProgress?.({value,commandName:step});
            sendJson({type:"progress",reqId,step});
          },
        };

        const names = {portrait:"Chuẩn bị ảnh",open_src:"Mở tài liệu",require_doc:"Kiểm tra ảnh",
          doc_info:"Đọc thông tin",read_selection:"Đọc vùng chọn",mask_start:"Tạo bản sửa mask",
          mask_read:"Nhận mask",mask_finish:"Trở về ảnh gốc"};
        let index=0;
        for (const blk of plan) {
          try {
            for (const stepName of blk.steps) {
              checkAbort();
              const fn = UXP_LIB[stepName];
              if (!fn) throw new Error(`Không thấy bước UXP '${stepName}'`);
              ctx.progress(index++/plan.length, names[stepName] || stepName);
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
        checkAbort();
        finalResult = config && config.returnInfo ? JSON.stringify(docInfo()) : (ctx.result || "");
      },
      { commandName: "PhotoMaster: " + jobId }
    );

    currentJob = "";
    currentRequest = null;
    controls();
    showDocument();
    if (owner !== ws) return;
    addLog(`Hoàn tất job ${jobId}`);
    setUi("ok", "Đã kết nối Photo Master", "Hoàn tất");
    sendJson({ type: "done", reqId, ok: true, result: finalResult });
  } catch (err) {
    const isAborted = abortRequested || String(err.message).includes("__USER_ABORTED__");
    currentJob = "";
    currentRequest = null;
    controls();
    showDocument();
    if (owner !== ws) return;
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

function clearHealthTimers() {
  if (connectTimer !== null) clearTimeout(connectTimer);
  if (heartbeatTimer !== null) clearTimeout(heartbeatTimer);
  connectTimer = heartbeatTimer = null;
  canPing = waitingPong = false;
}

function lost(socket, reason) {
  if (socket !== ws) return;
  ws = null;
  clearHealthTimers();
  if (currentJob) abortRequested = true;
  try { socket.close(); } catch (_) {}
  addLog(reason,"warn");
  const requested = pendingAction;
  pendingAction = null;
  if (autoPending || requested) {
    const start = requested ? launchPythonTool(false) : tryStartup();
    start.finally(()=>{ if (!ws) scheduleReconnect("Đang chờ ứng dụng"); });
  } else {
    scheduleReconnect(reason);
  }
}

function schedulePing(socket) {
  if (heartbeatTimer !== null) clearTimeout(heartbeatTimer);
  heartbeatTimer = setTimeout(()=>ping(socket), 5000);
}

function ping(socket) {
  if (ws !== socket || (!canPing && !pendingAction) || waitingPong) return;
  if (heartbeatTimer !== null) clearTimeout(heartbeatTimer);
  if (currentJob && !pendingAction) { schedulePing(socket); return; }
  waitingPong = true;
  heartbeatTimer = setTimeout(()=>{
    if (ws === socket && waitingPong) lost(socket,"Photo Master không phản hồi");
  }, 3000);
  try { socket.send(JSON.stringify({type:"ping"})); }
  catch (_) { lost(socket,"Mất kết nối Photo Master"); }
}

function showOrCheck() {
  if (!isWsOpen() || pendingAction) return;
  pendingAction = "show";
  ping(ws);
}

function reconnectApp() {
  // Request the saved launcher inside the user click, even during a passive
  // CONNECTING attempt. Waiting for onerror can lose the original user action.
  if (!isWsOpen()) {
    pendingAction = null;
    return launchPythonTool(false);
  }
  if (currentJob) {
    setUi("busy","Photoshop đang xử lý","Hãy chờ tác vụ hiện tại kết thúc.");
    return;
  }
  if (isLaunchingPy || pendingAction === "connect") return;
  autoPending = false;
  reconnectAttempts = 0;
  clearReconnectTimer();
  pendingAction = "connect";
  setUi("busy","Đang kiểm tra Photo Master…","Nếu ứng dụng đã đóng, Bridge sẽ mở lại.");
  ping(ws);
}

function showApp() {
  try {
    ws.send(JSON.stringify({type:"show_app"}));
    pendingAction = null;
    setUi("ok","Đã kết nối Photo Master","Đã yêu cầu hiện cửa sổ ứng dụng.");
  } catch (_) { lost(ws,"Không hiện được Photo Master"); }
}

function connectWs() {
  clearReconnectTimer();
  if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
    return;
  }

  if (!launchError && !isLaunchingPy) setUi("busy", "Đang kết nối Photo Master...", `Cổng 127.0.0.1:8765 (lần ${reconnectAttempts + 1})`);
  let socketObj = null;
  try {
    socketObj = new WebSocket(WS_URL);
  } catch (e) {
    if (pendingAction) {
      pendingAction = null;
      launchPythonTool(false).finally(()=>{ if (!ws) scheduleReconnect("Đang chờ ứng dụng"); });
    } else scheduleReconnect("Lỗi mở socket: " + e.message);
    return;
  }
  ws = socketObj;
  clearHealthTimers();
  connectTimer = setTimeout(()=>{
    if (ws === socketObj) lost(socketObj,"Quá hạn kết nối");
  }, 3500);

  socketObj.onopen = () => {
    if (ws !== socketObj) return;
    clearTimeout(connectTimer);
    connectTimer = null;
    reconnectAttempts = 0;
    autoPending = false;
    fastUntil = 0;
    launchError = "";
    try { sendJson({type:"bridge_ready"}); }
    catch (_) { lost(socketObj,"Lỗi xác nhận kết nối"); return; }
    if (eventReady || manualSync) notifyChange();
    if (pendingAction === "connect") {
      ping(socketObj);
      return;
    }
    addLog("Đã kết nối Photo Master sau " + (Date.now()-loadedAt) + " ms kể từ khi nạp plugin");
    setUi("ok", "Đã kết nối Photo Master", "Shift+F2 mở Photo Master · F2 xuất ảnh");
  };

  socketObj.onmessage = (event) => {
    if (ws !== socketObj) return;
    let msg;
    try {
      msg = JSON.parse(event.data);
    } catch (_) {
      return;
    }
    if (msg.type === "pong" && waitingPong) {
      waitingPong = false;
      if (canPing) schedulePing(socketObj);
      if (pendingAction === "show") showApp();
      else if (pendingAction === "connect") {
        pendingAction = null;
        setUi("ok","Đã kết nối Photo Master","Ứng dụng đã phản hồi.");
      }
      return;
    }
    if (msg.type === "sync_path" && msg.pyPath) {
      canPing = msg.heartbeat === true;
      if (canPing && !waitingPong) schedulePing(socketObj);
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
      if (!currentJob || (msg.reqId && msg.reqId !== currentRequest)) return;
      abortRequested = true;
      addLog("Python yêu cầu hủy pipeline UXP", "warn");
      setUi("busy", "Đã kết nối Photo Master", "Đang hủy thao tác...");
    } else if (msg.type === "run_pipeline") {
      if (msg.jobId === "docinfo" && msg.config && msg.config.returnInfo) {
        try {
          sendJson({type:"done",reqId:msg.reqId,ok:true,result:JSON.stringify(docInfo())});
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

  socketObj.onclose = () => lost(socketObj,"Kết nối đã đóng");
  socketObj.onerror = () => lost(socketObj,"Lỗi kết nối với Photo Master");
}

function scheduleReconnect(reason) {
  if (reconnectTimer) return;
  reconnectAttempts += 1;
  if (fastUntil && Date.now() >= fastUntil && !launchError) {
    fastUntil = 0;
    launchError = "Windows đã nhận yêu cầu nhưng sau 10 giây ứng dụng chưa kết nối.";
    setUi("", "Chưa nhận phản hồi từ Photo Master", launchError + " Kiểm tra tệp chạy hoặc thử lại.");
    addLog(launchError, "warn");
  }
  const delayMs = Date.now() < fastUntil ? 400 : Math.min(4000, 1000 + (reconnectAttempts - 1) * 750);
  if (!launchError && !isLaunchingPy) setUi("", "Đang chờ ứng dụng (8765)...", `${reason} — thử lại sau ${(delayMs / 1000).toFixed(1)}s`);
  reconnectTimer = setTimeout(() => {
    reconnectTimer = null;
    connectWs();
  }, delayMs);
}

if (btnReconnect) btnReconnect.addEventListener("click", reconnectApp);

updatePyPathLabel(getSavedPyPath());
addLog(`Panel R3 khởi tạo; endpoint ${WS_URL}`);
connectWs();
