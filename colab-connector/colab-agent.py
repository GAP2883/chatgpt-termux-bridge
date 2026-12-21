# Run this entire cell in Google Colab and leave it running.
# Set BASE_URL and CONNECTOR_TOKEN to the values configured on Render.

import os, time, json, uuid, pathlib, requests
from google.colab import drive

BASE_URL = "https://google-colab-connector.onrender.com"
CONNECTOR_TOKEN = "PASTE_THE_SAME_LONG_RANDOM_TOKEN_CONFIGURED_IN_RENDER"
HEADERS = {"Authorization": "Bearer " + CONNECTOR_TOKEN}
AGENT_ID = str(uuid.uuid4())
MYDRIVE = pathlib.Path("/content/drive/MyDrive")

# This uses Colab's built-in interactive Drive mount. No Google Cloud OAuth app is required.
drive.mount("/content/drive")
response = requests.post(BASE_URL + "/bridge/register", headers=HEADERS,
                         json={"agent_id": AGENT_ID}, timeout=30)
response.raise_for_status()
print("Colab connector online. Leave this cell running.")

def safe_path(value):
    p = pathlib.PurePosixPath(str(value))
    if p.is_absolute() or ".." in p.parts or not p.parts:
        raise ValueError("Path must be relative to MyDrive and cannot contain '..'.")
    target = (MYDRIVE / str(p)).resolve()
    if not str(target).startswith(str(MYDRIVE.resolve()) + os.sep):
        raise ValueError("Path escapes MyDrive.")
    return target

def check_notebook(nb):
    if not isinstance(nb, dict) or nb.get("nbformat") != 4 or not isinstance(nb.get("cells"), list):
        raise ValueError("Only nbformat 4 notebook JSON is supported.")
    return nb

def perform(action, args):
    if action == "list_notebooks":
        folder = args.get("folder", "")
        base = MYDRIVE if not folder else safe_path(folder)
        if not base.exists() or not base.is_dir():
            raise FileNotFoundError("Folder not found.")
        found = []
        started = time.monotonic()
        truncated = False
        for root, dirs, files in os.walk(base):
            # Enforce the time budget even in folders containing no notebooks.
            if time.monotonic() - started >= 8 or len(found) >= 300:
                truncated = True
                break
            dirs[:] = [d for d in dirs if not d.startswith(".") and d not in {"__pycache__", ".ipynb_checkpoints"}]
            for name in files:
                if time.monotonic() - started >= 8 or len(found) >= 300:
                    truncated = True
                    break
                if name.lower().endswith(".ipynb"):
                    p = pathlib.Path(root) / name
                    try:
                        found.append({"path": str(p.relative_to(MYDRIVE)), "name": p.name, "size": p.stat().st_size})
                    except OSError:
                        continue
            if truncated:
                break
        return {"notebooks": found, "count": len(found), "truncated": truncated}
    if action == "read_notebook":
        p = safe_path(args["path"])
        nb = check_notebook(json.loads(p.read_text(encoding="utf-8")))
        return {"path": args["path"], "notebook": nb}
    if action == "create_notebook":
        p = safe_path(args["path"])
        if p.suffix.lower() != ".ipynb":
            raise ValueError("Path must end in .ipynb")
        if p.exists():
            raise FileExistsError("File already exists.")
        p.parent.mkdir(parents=True, exist_ok=True)
        title = args.get("title", "New notebook")
        nb = {"cells":[{"cell_type":"markdown","metadata":{},"source":[f"# {title}\n"]}],
              "metadata":{"colab":{"name":p.name},"kernelspec":{"display_name":"Python 3","name":"python3"}},
              "nbformat":4,"nbformat_minor":5}
        p.write_text(json.dumps(nb, indent=2), encoding="utf-8")
        return {"created": True, "path": args["path"]}
    if action == "update_notebook":
        p = safe_path(args["path"])
        if not p.is_file():
            raise FileNotFoundError("Notebook not found.")
        nb = check_notebook(args["notebook"])
        temp = p.with_suffix(p.suffix + ".tmp")
        temp.write_text(json.dumps(nb, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(p)
        return {"saved": True, "path": args["path"], "cells": len(nb["cells"])}
    if action in ("rename_notebook", "duplicate_notebook"):
        src, dst = safe_path(args["path"]), safe_path(args["new_path"])
        if not src.is_file() or src.suffix.lower() != ".ipynb" or dst.suffix.lower() != ".ipynb":
            raise FileNotFoundError("Source notebook not found or invalid destination.")
        if dst.exists():
            raise FileExistsError("Destination already exists.")
        dst.parent.mkdir(parents=True, exist_ok=True)
        if action == "rename_notebook":
            src.rename(dst)
        else:
            import shutil
            shutil.copy2(src, dst)
        return {"success": True, "path": str(dst.relative_to(MYDRIVE))}
    if action == "delete_notebook":
        p = safe_path(args["path"])
        if p.suffix.lower() != ".ipynb" or not p.is_file():
            raise FileNotFoundError("Notebook not found.")
        p.unlink()
        return {"deleted": True, "path": args["path"]}
    raise ValueError("Unsupported operation: " + action)

while True:
    try:
        r = requests.post(BASE_URL + "/bridge/poll", headers=HEADERS,
                          json={"agent_id": AGENT_ID}, timeout=35)
        r.raise_for_status()
        job = r.json().get("job")
        if not job:
            time.sleep(2)
            continue
        try:
            data = perform(job["action"], job.get("args", {}))
            payload = {"agent_id":AGENT_ID, "job_id":job["id"], "ok":True, "data":data}
        except Exception as exc:
            payload = {"agent_id":AGENT_ID, "job_id":job["id"], "ok":False, "error":str(exc)}
        requests.post(BASE_URL + "/bridge/result", headers=HEADERS,
                      json=payload, timeout=30).raise_for_status()
    except KeyboardInterrupt:
        print("Colab bridge stopped.")
        break
    except Exception as exc:
        print("Bridge connection error:", exc)
        time.sleep(5)
