# Google Drive Notebook Connector (no Colab runtime)

This version removes the always-running Colab notebook dependency. A Google Apps Script web app accesses the owner's Drive, while the existing Render service exposes the MCP tools.

## One-time Google setup (no custom OAuth app)
1. Open https://script.google.com and create a new project.
2. Replace the editor contents with the code in drive-apps-script.gs from this folder.
3. In Project Settings, add a Script Property named CONNECTOR_SECRET with a long random value. Keep it private.
4. Select authorizeDriveAccess in the function dropdown and click Run. Approve Google's standard Drive permission prompt.
5. Deploy > New deployment > Web app:
   - Execute as: Me
   - Who has access: Anyone
6. Copy the deployed URL ending in /exec. Do not share the secret.

## Render environment
Set these two variables on the existing google-colab-connector service:
- DRIVE_SCRIPT_URL: the Apps Script web app /exec URL
- DRIVE_SCRIPT_SECRET: the exact same secret as the Apps Script Script Property

Keep the existing MCP_ACCESS_KEY unchanged. The Render MCP URL remains:
https://google-colab-connector.onrender.com/mcp?key=YOUR_EXISTING_MCP_ACCESS_KEY

## Notes
- The MCP tools retain their existing names: colab_status, list_notebooks, read_notebook, create_notebook, update_notebook, rename_notebook, duplicate_notebook, and delete_notebook.
- Paths are relative to My Drive. Notebook operations are limited to .ipynb files.
- Delete moves the notebook to Drive trash; it does not permanently erase it.
- The Apps Script endpoint is publicly reachable but rejects requests without the secret. Treat the secret as a password.
- Apps Script has execution and quota limits. Large Drive scans may be truncated at 300 notebooks or about 18 seconds.
- Render free web services may sleep after inactivity and cold-start on the next request. For guaranteed always-on availability, use an always-on paid Render instance.
- This connector edits notebook files; it does not start or execute notebook kernels.
