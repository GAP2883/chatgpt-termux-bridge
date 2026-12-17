"""Fixed, non-overwriting Freefall Android MVP scaffold payload."""
FILES = {
"settings.gradle.kts": """pluginManagement { repositories { google(); mavenCentral(); gradlePluginPortal() } }
dependencyResolutionManagement { repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS); repositories { google(); mavenCentral() } }
rootProject.name = "FreefallAndroid"
include(":app")
""",
"build.gradle.kts": """plugins {
    id("com.android.application") version "8.7.3" apply false
    id("org.jetbrains.kotlin.android") version "2.0.21" apply false
}
""",
"gradle.properties": """org.gradle.jvmargs=-Xmx2048m -Dfile.encoding=UTF-8
android.useAndroidX=true
kotlin.code.style=official
""",
"app/build.gradle.kts": """plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}
android {
    namespace = "com.freefall.android"
    compileSdk = 35
    defaultConfig {
        applicationId = "com.freefall.android"
        minSdk = 26
        targetSdk = 35
        versionCode = 1
        versionName = "0.1.0"
    }
}
dependencies {
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
}
""",
"app/src/main/AndroidManifest.xml": """<manifest xmlns:android="http://schemas.android.com/apk/res/android">
    <uses-permission android:name="android.permission.INTERNET" />
    <application android:theme="@android:style/Theme.Material.Light.NoActionBar"
        android:label="Freefall Android" android:usesCleartextTraffic="false">
        <activity android:name=".MainActivity" android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
""",
"app/src/main/java/com/freefall/android/MainActivity.kt": """package com.freefall.android

import android.app.Activity
import android.os.Bundle
import android.os.SystemClock
import android.view.ViewGroup
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID
import java.util.concurrent.TimeUnit

class MainActivity : Activity() {
    private val client = OkHttpClient.Builder().readTimeout(0, TimeUnit.MILLISECONDS).build()
    private var socket: WebSocket? = null
    private var sessionId: String? = null
    private lateinit var urlInput: EditText
    private lateinit var promptInput: EditText
    private lateinit var output: TextView
    private lateinit var status: TextView

    private fun clock() = SystemClock.elapsedRealtimeNanos() / 1_000_000_000.0

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(24, 24, 24, 24)
        }
        status = TextView(this).apply { text = "Disconnected • Dry-run only" }
        urlInput = EditText(this).apply {
            hint = "Brain WebSocket URL (wss://host/v1/session)"
            setSingleLine(true)
        }
        root.addView(status)
        root.addView(urlInput, ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
        root.addView(Button(this).apply { text = "Connect"; setOnClickListener { connectBrain() } })
        promptInput = EditText(this).apply { hint = "Enter a request for the planner" }
        root.addView(promptInput, ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
        root.addView(Button(this).apply { text = "Send text"; setOnClickListener { sendText() } })
        output = TextView(this).apply { textSize = 14f; text = "Planner output will appear here." }
        root.addView(ScrollView(this).apply { addView(output) },
            LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f)
        setContentView(root)
    }

    private fun log(line: String) { runOnUiThread { output.append("\\n" + line) } }

    private fun connectBrain() {
        val url = urlInput.text.toString().trim()
        if (!url.startsWith("wss://")) {
            status.text = "Use wss:// for a secure remote connection"
            return
        }
        socket?.close(1000, "Reconnect")
        sessionId = null
        socket = client.newWebSocket(Request.Builder().url(url).build(), object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                runOnUiThread { status.text = "Connected • requesting Dry-run session" }
                sendEnvelope(webSocket, "session.create", JSONObject()
                    .put("client", "Freefall Android/0.1")
                    .put("mode", "dry-run")
                    .put("modes", JSONArray().put("dry-run"))
                    .put("input_backend", "dry-run")
                    .put("confirmations", false)
                    .put("app_notes", false))
            }
            override fun onMessage(webSocket: WebSocket, text: String) {
                try {
                    val event = JSONObject(text)
                    val type = event.optString("type")
                    val data = event.optJSONObject("data") ?: JSONObject()
                    when (type) {
                        "session.created" -> {
                            sessionId = data.optString("session")
                            runOnUiThread { status.text = "Session ready • Dry-run only" }
                            log("Brain connected: " + data.optString("brain"))
                        }
                        "say" -> log(data.optString("text"))
                        "computer.label.updated" -> log("Status: " + data.optString("label"))
                        "task.updated" -> log("Task: " + data.optString("title") + " [" + data.optString("state") + "]")
                        "error" -> log("Brain error: " + data.optString("message"))
                        "computer.commands" -> acknowledgeDryRun(webSocket, data)
                    }
                } catch (e: Exception) { log("Could not parse brain message: " + e.message) }
            }
            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                runOnUiThread { status.text = "Connection failed" }
                log("WebSocket error: " + (t.message ?: "unknown"))
            }
            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                runOnUiThread { status.text = "Disconnected" }
            }
        })
    }

    private fun sendEnvelope(ws: WebSocket, type: String, data: JSONObject) {
        ws.send(JSONObject()
            .put("type", type)
            .put("id", UUID.randomUUID().toString())
            .put("session", sessionId ?: JSONObject.NULL)
            .put("ts", clock())
            .put("data", data).toString())
    }

    private fun sendText() {
        val text = promptInput.text.toString().trim()
        val ws = socket
        if (text.isEmpty() || ws == null || sessionId == null) {
            log("Connect to the brain and enter a request first.")
            return
        }
        sendEnvelope(ws, "input.text.append", JSONObject().put("text", text))
        log("You: " + text)
        promptInput.text.clear()
    }

    // No input-injection code exists. Proposed commands are only displayed
    // and acknowledged as planned Dry-run actions.
    private fun acknowledgeDryRun(ws: WebSocket, data: JSONObject) {
        val cmds = data.optJSONArray("cmds") ?: JSONArray()
        val results = JSONArray()
        for (i in 0 until cmds.length()) {
            val cmd = cmds.optJSONObject(i) ?: continue
            val line = cmd.optString("line")
            log("DRY-RUN proposal: " + line)
            results.put(JSONObject()
                .put("cmd_id", cmd.optString("cmd_id"))
                .put("ok", true)
                .put("at", clock())
                .put("observed", JSONObject().put("via", "dry-run")
                    .put("planned", JSONArray().put(line))))
        }
        sendEnvelope(ws, "computer.command.results", JSONObject().put("results", results))
    }

    override fun onDestroy() {
        socket?.close(1000, "App closed")
        client.dispatcher.executorService.shutdown()
        super.onDestroy()
    }
}
""",
"README.md": """# Freefall Android MVP (phase 1)

A separate Kotlin client scaffold. It does not modify the upstream Swift app or shared Rust code.

## Included
- Secure WebSocket (wss://) connection to /v1/session.
- session.create and input.text.append protocol events.
- Displays say, task, status and error events.
- Hard-coded dry-run mode only.
- Proposed computer.commands are displayed and acknowledged as planned Dry-run actions.
- No taps, swipes, typing injection, accessibility actions or OS input injection.

## Not included yet
- MediaProjection screen capture and JPEG frame streaming.
- Android accessibility integration (intentionally excluded).
- APK signing/release.

## Build
Open this directory in Android Studio with JDK 17 and Android SDK 35, or run Gradle 8.9 with assembleDebug.
The debug APK is produced at app/build/outputs/apk/debug/app-debug.apk.

Use a trusted wss:// brain endpoint. Never put API keys or passwords in source code.
"""
}
