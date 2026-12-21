# Google Colab Runtime Connector — no custom OAuth

This version removes Google Cloud OAuth client credentials, refresh tokens and direct Drive API access.

## How it works
1. Deploy this MCP server on Render.
2. Set one long random secret named CONNECTOR_TOKEN.
3. Copy the contents of colab-agent.py into a cell in Google Colab and run it.
4. Approve Colab's built-in Drive mount prompt. This is Google's normal interactive Colab authorization, not a custom OAuth app.
5. Keep the cell running. ChatGPT can then manage .ipynb files under your mounted MyDrive.

The connector cannot browse Drive while the Colab agent is offline. It does not control the Colab browser UI or execute notebook cells. It manages notebook JSON files in the mounted Drive filesystem. After editing an open notebook file externally, reload it in the Colab UI to see changes.

## Render settings
Root directory: colab-connector
Build command: pip install -r requirements.txt
Start command: uvicorn app:app --host 0.0.0.0 --port $PORT
Health check: /healthz
Environment variable: CONNECTOR_TOKEN (set one unique long random secret; do not commit it).

## ChatGPT MCP URL
https://YOUR-SERVICE.onrender.com/mcp?key=YOUR_CONNECTOR_TOKEN
Use a custom MCP connection with no separate authentication if supported by your ChatGPT account. The URL itself is a bearer secret.

## Tools
colab_status, list_notebooks, read_notebook, create_notebook, update_notebook, rename_notebook, duplicate_notebook, delete_notebook.

## Security
- All paths are relative to MyDrive and traversal is rejected.
- Only notebook files can be renamed, duplicated or deleted.
- delete_notebook permanently deletes the named file. Confirm the exact path before using it.
- Anyone with CONNECTOR_TOKEN can control notebook files in the connected runtime.
- No general shell or arbitrary code execution tool is exposed.
- Render free services may sleep and Colab sessions may disconnect.
