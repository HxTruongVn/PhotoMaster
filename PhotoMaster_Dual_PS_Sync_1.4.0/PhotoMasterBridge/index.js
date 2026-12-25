const { app, core, action, constants } = require("photoshop");
const uxp = require("uxp");
const fs = uxp.storage.localFileSystem;
const shell = uxp.shell;

const WS_URL = "ws://127.0.0.1:8765";
const DEFAULT_PY_PATH = "C:\\Users\\Administrator\\Desktop\\xepanh\\chinh_anh.pyw";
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
    pyPathEl.textContent = "File .pyw: chưa đồng bộ";
    pyPathEl.title = "";
    return;
  }
  const clean = String(pyPath).replace(/\//g, "\\");
  const shortName = clean.split("\\").pop() || clean;
  pyPathEl.textContent = `File .pyw: ${shortName}`;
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

// ======================
// QUẢN LÝ CHƯƠNG TRÌNH PYTHON
// ======================
function toFileUrl(rawPath) {
  const norm = String(rawPath).replace(/\\/g, "/").replace(/\/+$/, "");
  const parts = norm.split("/").map((seg, idx) => {
    if (idx === 0 && /^[a-zA-Z]:$/.test(seg)) return seg;
    return encodeURIComponent(seg);
  });
  return "file:/" + parts.join("/");
}

function pathKey(path) {
  return String(path||"").replace(/\\/g,"/").replace(/\/$/,"").toLowerCase();
}

async function getExistingEntry(rawPath) {
  const path = String(rawPath).replace(/\\/g,"/");
  let error;
  for (const url of new Set([toFileUrl(path),"file:/"+path,"file:///"+path])) {
    try {
      const entry = await fs.getEntryWithUrl(url);
      if (entry && (!entry.nativePath || pathKey(entry.nativePath)===pathKey(path))) return entry;
      error = Error("Đường dẫn Photoshop trả về không trùng tệp đã chọn");
    } catch (e) { error=e; }
  }
  throw Error("Không truy cập được "+path+" · "+(error?.message||"Kiểm tra đường dẫn"));
}
async function fileExists(rawPath) {
  if (!rawPath) return false;
  try { const entry = await getExistingEntry(rawPath); return Boolean(entry && entry.isFile); }
  catch (_) { return false; }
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
  try { localStorage.setItem(STORAGE_PY_TOKEN_KEY, await fs.createPersistentToken(entry)); }
  catch (e) { addLog("Không lưu được token chương trình chính; dùng đường dẫn dự phòng: " + (e.message || e), "warn"); }
}
async function getMainPythonEntry(savedOnly=false) {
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
  if (!savedOnly && DEFAULT_PY_PATH && await fileExists(DEFAULT_PY_PATH)) {
    const entry = await getExistingEntry(DEFAULT_PY_PATH); await saveMainPythonEntry(entry); return entry;
  }
  return null;
}
async function pickPythonEntry() {
  let picked=null;
  try { picked=await fs.getFileForOpening({types:["pyw","py"]}); }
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
    let entry=forcePick?null:await getMainPythonEntry(automatic);
    if (automatic && (isWsOpen() || (ws && ws.readyState === WebSocket.CONNECTING))) return;
    if (automatic && !entry) {
      addLog("Chưa có đường dẫn hợp lệ. Bấm Chọn file Python để thiết lập tự mở.", "warn");
      return;
    }
    if (!entry) {
      setUi("busy","Chọn chương trình Python chính...","Chọn chinh_anh.pyw hoặc file Python lõi");
      entry=await pickPythonEntry();
      if (!entry) { setUi("","Chưa chọn file Python","Đã hủy chọn chương trình chính"); return; }
      await saveMainPythonEntry(entry);
    }
    const winPath=entry.nativePath.replace(/\//g,"\\");
    setUi("busy","Đang khởi chạy Photo Master...",winPath);
    addLog("Yêu cầu mở Python sau " + (Date.now()-loadedAt) + " ms");
    const error = await shell.openPath(winPath, "Mở chương trình Photo Master đã chọn để kết nối với Photoshop.");
    if (error) throw new Error(error);
    addLog("Đã yêu cầu Windows mở chương trình chính: "+winPath);
    if (!isWsOpen()) {
      fastUntil = Date.now()+10000;
      reconnectAttempts=0;
      connectWs();
    }
  } catch(err) { setUi("","Lỗi mở chương trình Python",err.message||String(err)); addLog("Không mở được chương trình chính: "+(err.message||err),"error"); }
  finally { setTimeout(()=>{isLaunchingPy=false;},1200); }
}
if (btnLaunchPy) btnLaunchPy.addEventListener("click",()=>{
  if(isWsOpen()){addLog("Người dùng bấm Chạy; gửi trigger_run tới Python");sendJson({type:"trigger_run"});setUi("busy","Đã gửi lệnh chạy","Đang chờ Python xác nhận");}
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
  const path = getSavedPyPath() || DEFAULT_PY_PATH;
  try {
    const exists = await fileExists(path);
    setCheck(diagPythonEl, exists ? "Tìm thấy" : "Không truy cập được", exists ? "good" : "warn");
    addLog(`Kiểm tra file Python: ${exists ? "tìm thấy" : "không thấy/không có quyền"} (${path || "trống"})`, exists ? "info" : "warn");
  } catch (e) {
    setCheck(diagPythonEl, "Lỗi kiểm tra", "bad");
    addLog(`Lỗi kiểm tra đường dẫn Python: ${e.message || e}`, "error");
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
    `Python path: ${getSavedPyPath() || DEFAULT_PY_PATH}`,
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

// ======================
// TIỆN ÍCH LAYER, KÊNH VÙNG AI & FILE WINDOWS
// ======================
async function ensureFolder(dirPath) {
  const norm = String(dirPath).replace(/\\/g, "/").replace(/\/+$/, "");
  try {
    return await getExistingEntry(norm);
  } catch (_) {}

  const parts = norm.split("/");
  const missing = [];
  let baseFolder = null;

  for (let i = parts.length - 1; i >= 1; i--) {
    missing.unshift(parts[i]);
    const prefix = parts.slice(0, i).join("/") + (i === 1 ? "/" : "");
    try {
      baseFolder = await getExistingEntry(prefix);
      break;
    } catch (_) {}
  }
  if (!baseFolder) {
    throw new Error("Không truy cập được ổ đĩa gốc của đường dẫn: " + dirPath);
  }

  let current = baseFolder;
  for (const seg of missing) {
    if (!seg) continue;
    try {
      current = await current.getEntry(seg);
    } catch (_) {
      current = await current.createFolder(seg);
    }
  }
  return current;
}

async function createWritableFile(filePath) {
  const norm = String(filePath).replace(/\\/g, "/");
  const idx = norm.lastIndexOf("/");
  if (idx <= 0) throw new Error("Đường dẫn file không hợp lệ: " + filePath);
  const folder = await ensureFolder(norm.slice(0, idx));
  return await folder.createFile(norm.slice(idx + 1), { overwrite: true });
}

async function selectLayerRgb(layerId) {
  await play(
    [
      { _obj: "select", _target: [{ _ref: "layer", _id: layerId }], makeVisible: false },
      {
        _obj: "select",
        _target: [
          { _ref: "channel", _enum: "channel", _value: "RGB" },
          { _ref: "layer", _id: layerId },
        ],
        makeVisible: false,
      },
    ],
    {}
  );
}

const imaging = require("photoshop").imaging;
const binary = uxp.storage.formats && uxp.storage.formats.binary;
const srgb = "sRGB IEC61966-2.1";

async function play(commands, options={}) {
  const replies = await action.batchPlay(commands, options);
  for (const result of replies) {
    if (result && result._obj === "error") throw new Error(result.message || "Photoshop từ chối thao tác");
  }
  return replies;
}

async function pixels(path,doc,components,write) {
  const buf = new Uint8Array(await (await getExistingEntry(path)).read({format:binary}));
  if (buf.length !== doc.width*doc.height*components) throw Error("Kích thước dữ liệu không khớp ảnh gốc");
  const data = await imaging.createImageDataFromBuffer(buf,{
    width:doc.width,height:doc.height,components,
    colorSpace:components===1?"Grayscale":"RGB",
    colorProfile:components===1?"Gray Gamma 2.2":srgb
  });
  try { await write(data); } finally { data.dispose(); }
}

async function nativeSelection(doc,path) {
  await play([{_obj:"autoCutout",sampleAllLayers:false}]);
  if (!doc.selection.bounds) throw Error("Vùng chọn trống");
  const {imageData,sourceBounds:b} = await imaging.getSelection({documentID:doc.id});
  try {
    const raw = await imageData.getData({chunky:true});
    if (raw.length !== imageData.width*imageData.height || raw.BYTES_PER_ELEMENT!==1)
      throw Error("Định dạng mask không hỗ trợ");
    await (await createWritableFile(path)).write(raw.buffer.slice(raw.byteOffset,raw.byteOffset+raw.byteLength),{format:binary});
    return {x:b.left,y:b.top,w:imageData.width,h:imageData.height};
  } finally { imageData.dispose(); }
}

async function maskSelection(doc) {
  await play([{_obj:"make",new:{_class:"channel"},at:{_ref:"channel",_enum:"channel",_value:"mask"},
               using:{_enum:"userMaskEnabled",_value:"revealSelection"}}]);
  await doc.selection.deselect();
}

async function rasterCopy(layer,name) {
  const copy = await layer.duplicate();
  await selectLayerRgb(copy.id);
  await play([{_obj:"rasterizeLayer",_target:[{_ref:"layer",_id:copy.id}]}]);
  const raster = app.activeDocument.activeLayers[0];
  raster.name = name;
  return raster;
}

async function fillMargins(doc,subject) {
  const layer = await rasterCopy(subject,"PM · Lấp mép");
  await play([{_obj:"set",_target:[{_ref:"channel",_property:"selection"}],
               to:{_ref:"channel",_enum:"channel",_value:"transparencyEnum"}}]);
  if (doc.selection.solid && doc.selection.bounds && doc.selection.bounds.left===0 &&
      doc.selection.bounds.top===0 && doc.selection.bounds.right===doc.width &&
      doc.selection.bounds.bottom===doc.height) {
    await doc.selection.deselect();
    await layer.delete();
    return;
  }
  await doc.selection.inverse();
  if (!doc.selection.bounds) { await layer.delete(); return; }
  await doc.selection.expand(2);
  await play([{_obj:"fill",using:{_enum:"fillContents",_value:"contentAware"},
    opacity:{_unit:"percentUnit",_value:100},mode:{_enum:"blendMode",_value:"normal"},colorAdaptation:true}]);
  await doc.selection.deselect();
  await layer.move(subject,constants.ElementPlacement.PLACEAFTER);
}

async function sharpenEyes(doc,subject,c) {
  const layer = await rasterCopy(subject,"PM · Nét mắt");
  if (c.maskPath) {
    await play([{_obj:"delete",_target:[{_ref:"channel",_enum:"channel",_value:"mask"}],apply:true}]);
  }
  const span = Math.round(c.spec.w*c.eyeDist_pc);
  const angle = Math.atan2((c.rightEyeY-c.leftEyeY)*c.sourceH,(c.rightEyeX-c.leftEyeX)*c.sourceW)-c.rotation*Math.PI/180;
  await play([{_obj:"unsharpMask",amount:{_unit:"percentUnit",_value:52},
    radius:{_unit:"pixelsUnit",_value:Math.max(.4,Math.min(1.6,span/300))},threshold:3}]);
  for (const sign of [-1,1]) {
    const x=c.spec.w*(.5+c.shift)+sign*span*.5*Math.cos(angle);
    const y=Math.round(c.spec.h*c.eyeY_pc)+sign*span*.5*Math.sin(angle);
    await doc.selection.selectEllipse({left:x-.32*span,top:y-.19*span,right:x+.32*span,bottom:y+.19*span},
      sign<0?constants.SelectionType.REPLACE:constants.SelectionType.EXTEND,Math.max(1,.08*span),true);
  }
  await maskSelection(doc);
  await selectLayerRgb(layer.id);
}

async function renderPortrait(ctx,c,check) {
  const doc = ctx.doc;
  if (c.maskPath) addLog(c.engine || "Select Subject");
  await UXP_LIB.unlock_layer(ctx);
  await selectLayerRgb(ctx.subjectLayer.id);
  if (c.correction) await pixels(c.correction,doc,3,imageData=>imaging.putPixels({
    documentID:doc.id,layerID:ctx.subjectLayer.id,imageData,replace:true}));
  await play([{_obj:"newPlacedLayer"}]);
  const subject = ctx.subjectLayer = doc.activeLayers[0];
  subject.name = "PM · Chân dung";
  if (c.maskPath) {
    await pixels(c.maskPath,doc,1,imageData=>imaging.putSelection({documentID:doc.id,imageData,replace:true}));
    await maskSelection(doc);
    await selectLayerRgb(subject.id);
  }
  check();
  await UXP_LIB.calc_eye_transform(ctx,c);
  await UXP_LIB.apply_eye_transform(ctx);
  await doc.resizeCanvas(c.spec.w,c.spec.h,constants.AnchorPosition.TOPLEFT);
  await UXP_LIB.set_dpi(ctx,c);
  if (doc.width!==c.spec.w || doc.height!==c.spec.h || Math.abs(doc.resolution-c.dpi)>.1)
    throw Error("Sai kích thước hoặc DPI sau khi căn khung");
  if (c.maskPath) await UXP_LIB.fill_bg_layer(ctx,c);
  else if (c.caf) await fillMargins(doc,subject);
  check();
  await selectLayerRgb(subject.id);
  if (c.sharp) await sharpenEyes(doc,subject,c);
  if (c.bright || c.contrast) {
    await play([{_obj:"make",_target:[{_ref:"adjustmentLayer"}],using:{_obj:"adjustmentLayer",
      name:"PM · Sáng và tương phản",group:!!c.maskPath,
      type:{_obj:"brightnessEvent",brightness:c.bright,center:c.contrast,useLegacy:false}}}]);
    if (c.maskPath) {
      // Clip both upper layers to the same portrait base so the fill stays unchanged.
      const adj=doc.activeLayers[0];
      const eyes=doc.layers[1];
      if (c.sharp && !eyes.isClippingMask) eyes.isClippingMask=true;
      if (!adj.isClippingMask) adj.isClippingMask=true;
    }
  }
}

async function processCopy(ctx,c,check,execution) {
  const source=ctx.doc;
  if (!source || source.id!==c.expectedId) throw Error("Ảnh nguồn đã thay đổi");
  const state=source.activeHistoryState.id;
  if (!Number.isInteger(state)) throw Error("Không đọc được lịch sử ảnh nguồn");
  if (c.state!=null && state!==c.state) throw Error("Ảnh vừa thay đổi. Vui lòng lấy lại từ PS.");
  const doc=await source.duplicate("PM_"+Date.now(),true);
  if (!doc || doc.id===source.id) throw Error("Không tạo được bản sao");
  let keep=false, reopen=null;
  try {
    await execution.hostControl.registerAutoCloseDocument(doc.id);
    if (app.activeDocument.id!==doc.id) throw Error("Không kích hoạt được bản sao");
    ctx.doc=doc;
    if (doc.selection.bounds) await doc.selection.deselect();
    if (doc.mode!==constants.DocumentMode.RGB) await doc.changeMode(constants.ChangeMode.RGB);
    if (doc.bitsPerChannel!==constants.BitsPerChannelType.EIGHT)
      doc.bitsPerChannel=constants.BitsPerChannelType.EIGHT;
    if (c.srgb || c.correction) {
      let profile="";
      try { profile=doc.colorProfileName; } catch (_) {}
      if (profile!==srgb) await doc.convertProfile(srgb,constants.Intent.RELATIVECOLORIMETRIC,true,true);
    }
    if (doc.layers.length!==1 || !doc.layers[0].isBackgroundLayer) await doc.flatten();
    check();
    if (c.backupPath) {
      if (c.quick && Math.max(doc.width,doc.height)>1280) {
        const factor=1280/Math.max(doc.width,doc.height);
        await doc.resizeImage(Math.max(1,Math.round(doc.width*factor)),Math.max(1,Math.round(doc.height*factor)));
      }
      await doc.saveAs.png(await createWritableFile(c.backupPath),{compression:1},true);
      let selection=null;
      if (c.maskPath) {
        try { selection=await nativeSelection(doc,c.maskPath); }
        catch(e) { check(); addLog("Select Subject: "+e.message,"warn"); }
      }
      ctx.result=JSON.stringify({state,selection});
    } else {
      if (doc.width!==c.sourceW || doc.height!==c.sourceH) throw Error("Ảnh gốc đã thay đổi kích thước");
      await renderPortrait(ctx,c,check);
      check();
      if (c.previewPath) {
        await doc.flatten();
        await doc.saveAs.png(await createWritableFile(c.previewPath),{compression:1},true);
      } else {
        const folder=await ensureFolder(c.folder);
        if (c.psd) {
          const psd=await folder.createFile(c.base+".psd",{overwrite:false});
          await doc.saveAs.psd(psd,{layers:true,embedColorProfile:true},true);
        }
        check();
        const jpg=await folder.createFile(c.base+".jpg",{overwrite:false});
        await doc.saveAs.jpg(jpg,{quality:12,embedColorProfile:true},true);
        ctx.result=jpg.nativePath;
        if (c.reopen) reopen=jpg;
        if (c.keep) {
          await execution.hostControl.unregisterAutoCloseDocument(doc.id);
          keep=true;
        }
      }
    }
  } finally {
    if (!keep) await doc.closeWithoutSaving();
  }
  if (reopen) await app.open(reopen);
}

async function portraitJob(ctx,c,check,execution) {
  if (c.quick && c.backupPath && ctx.doc && imaging?.getPixels) {
    const doc=ctx.doc;
    const scale=Math.min(1,1280/Math.max(doc.width,doc.height));
    const w=Math.max(1,Math.round(doc.width*scale)), h=Math.max(1,Math.round(doc.height*scale));
    try {
      const pixels=await imaging.getPixels({documentID:doc.id,componentSize:8,
        colorSpace:"RGB",colorProfile:srgb,applyAlpha:true,targetSize:{width:w,height:h}});
      const data=pixels.imageData;
      try {
        if (data.width!==w || data.height!==h || data.components!==3) throw Error("Ảnh có vùng trong suốt");
        const bytes=await data.getData({chunky:true});
        if (bytes.byteLength!==w*h*3) throw Error("Thiếu dữ liệu RGB");
        check();
        await (await createWritableFile(c.backupPath)).write(
          bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),{format:binary});
        ctx.result=JSON.stringify({rgb:true,w,h});
        return;
      } finally { data.dispose(); }
    } catch (err) {
      check();
      addLog("Chuyển sang xem trước bằng PNG: "+err.message,"warn");
    }
  }
  if (!c.batchSource) return processCopy(ctx,c,check,execution);
  const ids=Array.from(app.documents,d=>d.id);
  await UXP_LIB.open_src(ctx,{srcPath:c.batchSource});
  const source=ctx.doc;
  const owned=!ids.includes(source.id);
  try {
    if (!owned) throw Error("Tệp đang mở trong PS. Dùng chế độ ảnh hiện hành.");
    await execution.hostControl.registerAutoCloseDocument(source.id);
    await processCopy(ctx,{...c,expectedId:source.id,state:null},check,execution);
  } finally {
    if (owned) await source.closeWithoutSaving();
  }
}

function activeInfo() {
  const count = app.documents.length;
  if (!count) return {bridge:2,count:0,id:0,name:""};
  const doc = app.activeDocument;
  if (!doc || !doc.id) throw new Error("Photoshop chưa sẵn sàng");
  return {bridge:2,count,id:doc.id,name:doc.name,history:doc.activeHistoryState?.id};
}

// Read metadata only. No modal commands or JPEG writes during idle checks.
function watchTabs(socketObj) {
  let last = "";
  function poll() {
    if (ws !== socketObj || !isWsOpen()) return;
    try {
      if (!currentJob) {
        const info = activeInfo();
        const sig = JSON.stringify([info.id, info.name]);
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

const UXP_LIB = {
  portrait: portraitJob,
  async open_src(ctx, config) {
    if (!config.srcPath) return;
    const entry = await getExistingEntry(config.srcPath);
    if (!entry || !entry.isFile) throw new Error("Không đọc được file ảnh đã chọn");
    const wanted=pathKey(config.srcPath);
    function matches(doc) {
      try { return pathKey(doc.path)===wanted; } catch (_) { return false; }
    }
    const before=Array.from(app.documents);
    const existing=before.find(matches);
    let opened=existing;
    if (!opened) {
      const result=await app.open(entry);
      opened=Array.isArray(result)?result[0]:result;
      if (!opened?.id) {
        opened=Array.from(app.documents).find(matches);
      }
    }
    if (!opened?.id) throw Error("Photoshop chưa mở được "+config.srcPath);
    if (activeInfo().id!==opened.id) app.activeDocument=opened;
    if (activeInfo().id!==opened.id) throw Error("Không kích hoạt được tab "+opened.name);
    ctx.doc = opened;
  },

  async require_doc(ctx) {
    if (!ctx.doc && app.documents.length > 0) ctx.doc = app.activeDocument;
    if (!ctx.doc) throw new Error("Không có tài liệu đang mở trong Photoshop");
  },

  async set_dpi(ctx, config) {
    const doc = ctx.doc;
    try {
      await doc.resizeImage(doc.width, doc.height, config.dpi, constants.ResampleMethod.NONE);
    } catch (_) {
      await play(
        [
          {
            _obj: "imageSize",
            resolution: { _unit: "densityUnit", _value: config.dpi },
            scaleStyles: true,
            constrainProportions: true,
          },
        ],
        {}
      );
    }
  },

  async unlock_layer(ctx) {
    const doc = ctx.doc;
    let active = doc.activeLayers[0] || doc.layers[0];
    if (active && active.isBackgroundLayer) {
      await play(
        [
          {
            _obj: "set",
            _target: [{ _ref: "layer", _property: "background" }],
            to: { _obj: "layer", name: "Chu_The" },
          },
        ],
        {}
      );
      active = doc.activeLayers[0] || doc.layers[0];
    }
    if (active) {
      active.name = "Chu_The";
      ctx.subjectLayer = active;
    }
  },

  async calc_eye_transform(ctx, config) {
    const doc = ctx.doc;
    const s = config.spec;
    const w = doc.width;
    const h = doc.height;
    const x1 = config.leftEyeX * w;
    const y1 = config.leftEyeY * h;
    const x2 = config.rightEyeX * w;
    const y2 = config.rightEyeY * h;
    const Mx = (x1 + x2) / 2;
    const My = (y1 + y2) / 2;
    const curDist = Math.hypot(x2 - x1, y2 - y1);
    if (curDist < 1) throw new Error("Khoảng cách 2 mắt quá nhỏ");
    ctx.eye = {
      Mx,
      My,
      scale: (Math.round(s.w * config.eyeDist_pc) / curDist) * 100,
      angle: config.rotation,
      dx: s.w * (.5 + config.shift) - Mx,
      dy: Math.round(s.h * config.eyeY_pc) - My,
    };
  },

  async apply_eye_transform(ctx) {
    const e = ctx.eye;
    await play(
      [
        {
          _obj: "transform",
          _target: [{ _ref: "layer", _enum: "ordinal", _value: "targetEnum" }],
          freeTransformCenterState: { _enum: "quadCenterState", _value: "QCSIndependent" },
          position: {
            _obj: "point",
            horizontal: { _unit: "pixelsUnit", _value: e.Mx },
            vertical: { _unit: "pixelsUnit", _value: e.My },
          },
          offset: {
            _obj: "offset",
            horizontal: { _unit: "pixelsUnit", _value: e.dx },
            vertical: { _unit: "pixelsUnit", _value: e.dy },
          },
          width: { _unit: "percentUnit", _value: e.scale },
          height: { _unit: "percentUnit", _value: e.scale },
          angle: { _unit: "angleUnit", _value: -e.angle },
          interfaceIconFrameDimmed: { _enum: "interpolationType", _value: "bicubicAutomatic" },
        },
      ],
      {}
    );
  },

  async fill_bg_layer(ctx, config) {
    const doc = ctx.doc;
    const target = ctx.subjectLayer;
    let r = 255, g = 255, b = 255;
    if (config.bgType !== 0) {
      const hex = String(config.hexColor || "").replace("#", "");
      const pr = parseInt(hex.substring(0, 2), 16);
      const pg = parseInt(hex.substring(2, 4), 16);
      const pb = parseInt(hex.substring(4, 6), 16);
      r = Number.isNaN(pr) ? 39 : pr;
      g = Number.isNaN(pg) ? 114 : pg;
      b = Number.isNaN(pb) ? 208 : pb;
    }

    await play(
      [
        {
          _obj: "make",
          _target: [{ _ref: "contentLayer" }],
          using: {
            _obj: "contentLayer",
            name: "Nen_Moi",
            type: {
              _obj: "solidColorLayer",
              color: { _obj: "RGBColor", red: r, green: g, blue: b },
            },
          },
        },
      ],
      {}
    );

    const bgLayer = doc.activeLayers[0];
    if (!bgLayer || bgLayer.id===target.id) throw Error("Không tạo được nền mới");
    if (bgLayer && target) {
      await bgLayer.move(target, constants.ElementPlacement.PLACEAFTER);
      await selectLayerRgb(target.id);
    }
  },

  async doc_info(ctx, config) {
    if (config.returnInfo) {
      ctx.result = JSON.stringify(activeInfo());
      return;
    }
    const count = app.documents.length;
    const name = count > 0 ? app.activeDocument.name : "";
    ctx.result = `${count}|${name}`;
  },

};

const UXP_PIPELINES = {BACKUP:["portrait"], PORTRAIT:["portrait"]};

function expandPlan(items) {
  const plan = [];
  for (const item of items) {
    if (typeof item === "object" && item !== null) {
      const steps = item.pipeline ? UXP_PIPELINES[item.pipeline] : item.steps;
      plan.push({ steps: [...steps], optional_tag: item.optional_tag || "" });
    } else if (UXP_PIPELINES[item]) {
      for (const s of UXP_PIPELINES[item]) {
        plan.push({ steps: [s], optional_tag: "" });
      }
    } else {
      plan.push({ steps: [item], optional_tag: "" });
    }
  }
  return plan;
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
          throw Error("Cần dùng chinh_anh.pyw 2.1 cùng gói");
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
    setUi("ok", "Đã kết nối Python", "Hoàn tất: " + jobId);
    sendJson({ type: "done", reqId, ok: true, result: finalResult });
  } catch (err) {
    const isAborted = String(err.message).includes("__USER_ABORTED__");
    currentJob = "";
    lastError = isAborted ? "" : (err.message || String(err));
    addLog(`${isAborted ? "Đã hủy" : "Lỗi job " + jobId}: ${err.message || err}`, isAborted ? "warn" : "error");
    setUi(
      isAborted ? "busy" : "",
      "Đã kết nối Python",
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

  setUi("busy", "Đang kết nối Python...", `Cổng 127.0.0.1:8765 (lần ${reconnectAttempts + 1})`);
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
    addLog("Đã kết nối Python sau " + (Date.now()-loadedAt) + " ms kể từ khi nạp plugin");
    setUi("ok", "Đã kết nối Python", "Nhấn F2 trong Ps hoặc bấm nút để chạy");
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
      savePyPath(msg.pyPath);
      addLog(`Đã đồng bộ đường dẫn Python: ${msg.pyPath}`);
    } else if (msg.type === "abort") {
      abortRequested = true;
      addLog("Python yêu cầu hủy pipeline UXP", "warn");
      setUi("busy", "Đã kết nối Python", "Đang hủy thao tác...");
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
      tryStartup().finally(() => { if (!ws) scheduleReconnect("Đang chờ Python"); });
      return;
    }
    addLog("WebSocket đã đóng; sẽ thử kết nối lại", "warn");
    scheduleReconnect("Chưa thấy Python lắng nghe trên cổng 8765");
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
  setUi("", "Đang chờ Python (8765)...", `${reason} — thử lại sau ${(delayMs / 1000).toFixed(1)}s`);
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
