/**
 * Persistent Google Drive Notebook Connector.
 *
 * 1. Set CONNECTOR_SECRET in Project Settings > Script properties.
 * 2. Run authorizeDriveAccess() once in the Apps Script editor and approve Drive access.
 * 3. Deploy as a Web app: Execute as "Me"; Who has access: "Anyone".
 * 4. Copy the /exec URL into Render as DRIVE_SCRIPT_URL.
 */

function doPost(e) {
  try {
    const body = JSON.parse((e && e.postData && e.postData.contents) || "{}");
    const expected = PropertiesService.getScriptProperties().getProperty("CONNECTOR_SECRET") || "";
    if (!expected || !body.secret || !constantTimeEqual_(String(body.secret), expected)) {
      return json_({ ok: false, error: "Unauthorized" });
    }
    const data = dispatch_(String(body.action || ""), body.args || {});
    return json_({ ok: true, data: data });
  } catch (err) {
    return json_({ ok: false, error: String(err && err.message ? err.message : err).slice(0, 2500) });
  }
}

function authorizeDriveAccess() {
  const name = DriveApp.getRootFolder().getName();
  Logger.log("Drive access authorized. Root folder: " + name);
}

function dispatch_(action, args) {
  if (action === "status") {
    return { connected: true, provider: "Google Apps Script", drive_access: DriveApp.getRootFolder().getName(), message: "Persistent Drive connector is ready." };
  }
  if (action === "list_notebooks") return listNotebooks_(String(args.folder || ""));
  if (action === "read_notebook") return readNotebook_(String(args.path || ""));
  if (action === "create_notebook") return createNotebook_(String(args.path || ""), String(args.title || "New notebook"));
  if (action === "update_notebook") return updateNotebook_(String(args.path || ""), args.notebook);
  if (action === "rename_notebook") return moveNotebook_(String(args.path || ""), String(args.new_path || ""), false);
  if (action === "duplicate_notebook") return moveNotebook_(String(args.path || ""), String(args.new_path || ""), true);
  if (action === "delete_notebook") return deleteNotebook_(String(args.path || ""));
  throw new Error("Unsupported operation: " + action);
}

function safeParts_(path) {
  path = String(path || "").replace(/^\/+|\/+$/g, "");
  if (!path) return [];
  const parts = path.split("/");
  if (parts.some(function(p) { return !p || p === "." || p === ".." || p.indexOf("\\") >= 0; })) {
    throw new Error("Path must be relative to My Drive and cannot contain '.' or '..'.");
  }
  return parts;
}

function folderAt_(parts, create) {
  let folder = DriveApp.getRootFolder();
  parts.forEach(function(name) {
    const matches = folder.getFoldersByName(name);
    if (matches.hasNext()) folder = matches.next();
    else if (create) folder = folder.createFolder(name);
    else throw new Error("Folder not found: " + name);
  });
  return folder;
}

function fileAt_(path) {
  const parts = safeParts_(path);
  if (!parts.length || !parts[parts.length - 1].toLowerCase().endsWith(".ipynb")) throw new Error("Path must identify a .ipynb notebook.");
  const name = parts.pop();
  const folder = folderAt_(parts, false);
  const files = folder.getFilesByName(name);
  if (!files.hasNext()) throw new Error("Notebook not found: " + path);
  return files.next();
}

function destination_(path) {
  const parts = safeParts_(path);
  if (!parts.length || !parts[parts.length - 1].toLowerCase().endsWith(".ipynb")) throw new Error("Destination must end in .ipynb.");
  const name = parts.pop();
  const folder = folderAt_(parts, true);
  if (folder.getFilesByName(name).hasNext()) throw new Error("Destination already exists: " + path);
  return { folder: folder, name: name };
}

function validNotebook_(nb) {
  if (!nb || typeof nb !== "object" || nb.nbformat !== 4 || !Array.isArray(nb.cells)) throw new Error("Only valid nbformat 4 notebook JSON is supported.");
  return nb;
}

function readNotebook_(path) {
  const file = fileAt_(path);
  const notebook = validNotebook_(JSON.parse(file.getBlob().getDataAsString("UTF-8")));
  return { path: path, notebook: notebook };
}

function createNotebook_(path, title) {
  const dest = destination_(path);
  const notebook = {
    cells: [{ cell_type: "markdown", metadata: {}, source: ["# " + title + "\n"] }],
    metadata: { colab: { name: dest.name }, kernelspec: { display_name: "Python 3", name: "python3" } },
    nbformat: 4,
    nbformat_minor: 5
  };
  const file = dest.folder.createFile(dest.name, JSON.stringify(notebook, null, 2), MimeType.PLAIN_TEXT);
  return { created: true, path: path, file_id: file.getId() };
}

function updateNotebook_(path, notebook) {
  validNotebook_(notebook);
  const file = fileAt_(path);
  file.setContent(JSON.stringify(notebook, null, 2));
  return { saved: true, path: path, cells: notebook.cells.length };
}

function moveNotebook_(sourcePath, destinationPath, duplicate) {
  const source = fileAt_(sourcePath);
  const dest = destination_(destinationPath);
  let result;
  if (duplicate) result = source.makeCopy(dest.name, dest.folder);
  else {
    source.setName(dest.name);
    source.moveTo(dest.folder);
    result = source;
  }
  return { success: true, path: destinationPath, file_id: result.getId() };
}

function deleteNotebook_(path) {
  const file = fileAt_(path);
  file.setTrashed(true);
  return { deleted: true, path: path, moved_to_trash: true };
}

function listNotebooks_(folderPath) {
  const root = folderAt_(safeParts_(folderPath), false);
  const results = [];
  const started = Date.now();
  const stack = [{ folder: root, prefix: folderPath ? folderPath.replace(/\/+$/, "") + "/" : "" }];
  let truncated = false;
  while (stack.length) {
    if (Date.now() - started > 18000 || results.length >= 300) { truncated = true; break; }
    const current = stack.pop();
    const files = current.folder.getFiles();
    while (files.hasNext()) {
      if (Date.now() - started > 18000 || results.length >= 300) { truncated = true; break; }
      const file = files.next();
      if (file.getName().toLowerCase().endsWith(".ipynb")) {
        results.push({ path: current.prefix + file.getName(), name: file.getName(), size: file.getSize() });
      }
    }
    if (truncated) break;
    const folders = current.folder.getFolders();
    while (folders.hasNext()) {
      if (Date.now() - started > 18000 || stack.length + results.length >= 300) { truncated = true; break; }
      const child = folders.next();
      if (!child.getName().startsWith(".")) stack.push({ folder: child, prefix: current.prefix + child.getName() + "/" });
    }
    if (truncated) break;
  }
  return { notebooks: results, count: results.length, truncated: truncated };
}

function constantTimeEqual_(a, b) {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

function json_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}
