package com.gap2883.notebooklmcompanion
import android.app.Activity
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.provider.Settings
import android.view.Gravity
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import java.security.SecureRandom

class MainActivity : Activity() {
 private lateinit var status: TextView
 override fun onCreate(savedInstanceState: Bundle?) {
  super.onCreate(savedInstanceState)
  val prefs = getSharedPreferences("companion", Context.MODE_PRIVATE)
  var token = prefs.getString("token", null)
  if (token.isNullOrBlank()) {
   val bytes = ByteArray(24); SecureRandom().nextBytes(bytes)
   token = bytes.joinToString("") { "%02x".format(it) }
   prefs.edit().putString("token", token).apply()
  }
  val savedToken = token ?: throw IllegalStateException("Could not create local token")
  val root = LinearLayout(this).apply { orientation=LinearLayout.VERTICAL; gravity=Gravity.CENTER_HORIZONTAL; setPadding(28,36,28,28) }
  root.addView(TextView(this).apply { text="NotebookLM Companion"; textSize=24f })
  status = TextView(this).apply { textSize=16f; setPadding(0,24,0,16) }; root.addView(status)
  root.addView(Button(this).apply { text="Enable Accessibility Service"; setOnClickListener { startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)) } })
  root.addView(Button(this).apply {
   text="Copy local access token"
   setOnClickListener {
    val cm=getSystemService(CLIPBOARD_SERVICE) as ClipboardManager
    cm.setPrimaryClip(ClipData.newPlainText("NotebookLM Companion token", savedToken))
    status.text="Token copied. Save it in the Termux token file."
   }
  })
  root.addView(TextView(this).apply {
   textSize=13f
   text="Local API: 127.0.0.1:8767\nToken: $token\n\nTermux token file:\n~/.config/notebooklm-companion/token\n\nKeep this token private."
   setPadding(0,20,0,20)
  })
  root.addView(TextView(this).apply {
   textSize=14f
   text="The API listens only on this phone's loopback interface. It can inspect and operate the visible NotebookLM UI when requested. Login, CAPTCHA, 2FA and confirmation remain manual."
  })
  setContentView(root); refresh()
 }
 override fun onResume() { super.onResume(); if (::status.isInitialized) refresh() }
 private fun refresh() {
  val enabled=Settings.Secure.getString(contentResolver,Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES)
   ?.contains("$packageName/.NotebookAccessibilityService",true)==true
  status.text=if(enabled) "Accessibility setting enabled. Local API starts when service connects." else "Accessibility service is not enabled."
 }
}
