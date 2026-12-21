# Google Colab Connector (personal MCP)

A personal, self-hosted MCP server for listing, reading, creating, editing, renaming and duplicating Google Colab notebooks stored in Google Drive.

## Current scope
- Lists files with the Google Colab MIME type.
- Reads and writes notebook JSON (nbformat 4).
- Creates, renames and duplicates notebooks.
- Uses optimistic concurrency checks when saving.
- Does not execute cells or control a live Colab runtime.
- Does not delete Drive files.

## Security
This is a personal-use prototype, not a multi-tenant production service.
- The Google OAuth refresh token belongs in Render environment variables only.
- The MCP endpoint uses a long random URL query token because ChatGPT custom MCP setup can use "No authentication". Keep the full endpoint URL private.
- The OAuth callback displays the refresh token once so it can be copied into Render secrets. Do not paste it into chat or commit it.
- Google Drive scope is broad (`drive`) so this version can manage existing notebooks without a file-picker limitation. Google may show an unverified-app warning during testing. Use a private OAuth app and add your own Google account as a test user.
- Do not use this prototype for other people's accounts or sensitive shared drives.

## Google Cloud setup
1. Create/select a Google Cloud project.
2. Enable Google Drive API.
3. Configure OAuth consent screen as External (Testing) and add your own Google account as a test user.
4. Create an OAuth Client ID of type Web application.
5. Add the exact callback URL shown on the connector home page:
   `https://YOUR-RENDER-SERVICE.onrender.com/auth/google/callback`
6. Put the client ID and secret in Render environment variables.
7. Open `/auth/google/start`, approve Drive access, copy the refresh token, and set it as `GOOGLE_REFRESH_TOKEN` in Render. Restart the service.

## Deploy on Render
- Runtime: Python
- Root directory: `colab-connector`
- Build: `pip install -r requirements.txt`
- Start: `uvicorn app:app --host 0.0.0.0 --port $PORT`
- Health check: `/healthz`

Set `MCP_URL_TOKEN` and `APP_STATE_SECRET` to unique random values in Render. The MCP endpoint is:
`https://YOUR-RENDER-SERVICE.onrender.com/mcp?key=YOUR_MCP_URL_TOKEN`

In ChatGPT, if your plan/workspace supports custom MCP apps, add a custom MCP server using that URL and choose **No authentication**. The URL itself is a bearer secret.

## Tools
- `list_notebooks`
- `read_notebook`
- `create_notebook`
- `update_notebook`
- `rename_notebook`
- `duplicate_notebook`

## Notes
Google Colab notebooks are Drive files. The connector handles the notebook file in Drive; it does not provide a Colab execution API. Free Render web services may sleep and have ephemeral storage, but this implementation keeps Google credentials in Render environment variables rather than local files.
