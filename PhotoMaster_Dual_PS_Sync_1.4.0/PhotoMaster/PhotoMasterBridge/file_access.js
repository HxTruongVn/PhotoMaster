const uxp = require("uxp");
const fs = uxp.storage.localFileSystem;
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


module.exports={pathKey,getExistingEntry,fileExists,ensureFolder,createWritableFile};
