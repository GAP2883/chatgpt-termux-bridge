# NotebookLM Accessibility Companion
Android Accessibility Service companion for OnePlus 7 / Android 12. It provides a loopback-only API on 127.0.0.1:8767 so the Termux Bridge can operate NotebookLM without wireless ADB.

## Security
- The Accessibility Service must be enabled manually in Android Settings.
- API binds only to 127.0.0.1 and requires a random token generated on first launch.
- UI actions are restricted to the NotebookLM package. No arbitrary shell or arbitrary package launch API is exposed.
- Accessibility can observe visible UI. Enable only if you trust this app.
- Login, CAPTCHA, 2FA and confirmation remain manual.

## Build
GitHub Actions builds a debug APK with Java 17, Gradle 8.9 and Android Gradle Plugin 8.7.3. Download the artifact named notebooklm-accessibility-companion-debug.

## Setup
1. Install the APK and open NotebookLM Companion.
2. Tap Enable Accessibility Service and enable it in Android Settings.
3. Tap Copy local access token.
4. In Termux run:
   ```sh
   mkdir -p ~/.config/notebooklm-companion
   nano ~/.config/notebooklm-companion/token
   ```
   Paste the token, save, then run `chmod 600 ~/.config/notebooklm-companion/token`.
5. The API is available while the Accessibility Service is connected.

## Local API
POST JSON to `http://127.0.0.1:8767/command` with header `X-Companion-Token`. Supported actions: status, open, dump, back, tap_text, set_text, scroll, screenshot.
