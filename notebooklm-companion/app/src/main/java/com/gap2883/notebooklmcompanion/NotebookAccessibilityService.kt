package com.gap2883.notebooklmcompanion
import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.AccessibilityService.ScreenshotResult
import android.content.Intent
import android.graphics.Bitmap
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.util.Base64
import android.view.Display
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.InputStream
import java.net.InetAddress
import java.net.ServerSocket
import java.net.Socket
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.Executors

class NotebookAccessibilityService : AccessibilityService() {
 @Volatile private var server: ServerSocket?=null
 @Volatile private var activePackage=""
 private val main=Handler(Looper.getMainLooper())
 private val shotExecutor=Executors.newSingleThreadExecutor()
 private val notebookPackage="com.google.android.apps.labs.language.tailwind"

 override fun onServiceConnected() {
  super.onServiceConnected()
  Thread({ serve() },"NotebookLM-Local-API").apply { isDaemon=true; start() }
 }
 override fun onAccessibilityEvent(event: AccessibilityEvent?) {
  event?.packageName?.toString()?.takeIf { it.isNotBlank() }?.let { activePackage=it }
  if (event?.eventType == AccessibilityEvent.TYPE_WINDOWS_CHANGED ||
      event?.eventType == AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) {
   refreshForegroundPackage()
  }
 }
 override fun onInterrupt() {}
 override fun onDestroy() { try { server?.close() } catch (_:Exception) {}; shotExecutor.shutdownNow(); super.onDestroy() }

 private fun serve() {
  try {
   val ss=ServerSocket(8767,8,InetAddress.getByName("127.0.0.1")); server=ss
   while(!ss.isClosed) { val client=ss.accept(); Thread({ handle(client) }).apply { isDaemon=true; start() } }
  } catch (_:Exception) {}
 }
 private fun handle(s:Socket) {
  s.use { client ->
   try {
    client.soTimeout=10000
    val input=client.getInputStream()
    val header=ByteArrayOutputStream(); var matched=0; val marker=byteArrayOf(13,10,13,10)
    while(header.size()<16384 && matched<4) { val b=input.read(); if(b<0) break; header.write(b); matched=if(b==marker[matched]) matched+1 else if(b==13) 1 else 0 }
    val headerText=header.toString("UTF-8")
    val len=Regex("""(?im)^Content-Length:\s*(\d+)""").find(headerText)?.groupValues?.get(1)?.toIntOrNull() ?: 0
    if(len !in 0..65536) throw IllegalArgumentException("Invalid body length")
    val body=ByteArray(len); var off=0
    while(off<len) { val n=input.read(body,off,len-off); if(n<0) break; off+=n }
    val token=headerText.substringBefore("\r\n\r\n").lines().firstOrNull { it.startsWith("X-Companion-Token:",true) }?.substringAfter(":")?.trim()
    val expected=getSharedPreferences("companion",MODE_PRIVATE).getString("token","")
    if(token.isNullOrBlank() || token!=expected) { respond(client,401,JSONObject().put("error","unauthorized")); return }
    val req=if(len>0) JSONObject(String(body,Charsets.UTF_8)) else JSONObject()
    val result=onMain { dispatch(req) }; respond(client,200,result)
   } catch(e:Exception) { try { respond(client,400,JSONObject().put("error",e.message ?: "request failed")) } catch(_:Exception){} }
  }
 }
 private fun respond(s:Socket,code:Int,obj:JSONObject) {
  val body=obj.toString().toByteArray(Charsets.UTF_8); val reason=if(code==200) "OK" else if(code==401) "Unauthorized" else "Bad Request"
  val h="HTTP/1.1 $code $reason\r\nContent-Type: application/json; charset=utf-8\r\nContent-Length: ${body.size}\r\nConnection: close\r\n\r\n"
  s.getOutputStream().apply { write(h.toByteArray(Charsets.UTF_8)); write(body); flush() }
 }
 private fun onMain(block:()->JSONObject):JSONObject {
  val latch=CountDownLatch(1); var result=JSONObject(); var failure:Exception?=null
  main.post { try { result=block() } catch(e:Exception) { failure=e } finally { latch.countDown() } }
  if(!latch.await(15,TimeUnit.SECONDS)) throw IllegalStateException("Action timed out")
  failure?.let { throw it }; return result
 }
 private fun dispatch(req:JSONObject):JSONObject = when(req.optString("action")) {
  "status" -> foregroundSnapshot().put("accessibility_connected",true).put("api","127.0.0.1:8767")
  "open" -> {
   val intent=packageManager.getLaunchIntentForPackage(notebookPackage) ?: throw IllegalStateException("NotebookLM app package not found")
   intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK); startActivity(intent); JSONObject().put("opened",true).put("package",notebookPackage)
  }
  "dump" -> { requireNotebook(); JSONObject().put("package",activePackage).put("nodes",tree()) }
  "back" -> { requireNotebook(); JSONObject().put("back",performGlobalAction(GLOBAL_ACTION_BACK)) }
  "tap_text" -> { requireNotebook(); val t=req.optString("target"); if(t.isBlank()) throw IllegalArgumentException("target required"); JSONObject().put("clicked",clickText(t)).put("target",t) }
  "set_text" -> { requireNotebook(); JSONObject().put("updated",setText(req.optString("target"),req.optString("text"))) }
  "type_text" -> { requireNotebook(); typeText(req.optString("text")) }
  "scroll" -> { requireNotebook(); JSONObject().put("scrolled",scroll()) }
  "screenshot" -> { requireNotebook(); screenshot() }
  else -> throw IllegalArgumentException("Unsupported action")
 }
 private fun refreshForegroundPackage(): String {
  val activeRoot = try { windows.firstOrNull { it.isActive }?.root } catch (_:Exception) { null }
  val root = activeRoot ?: try { rootInActiveWindow } catch (_:Exception) { null }
  val detected = activeRoot?.packageName?.toString().orEmpty()
   .ifBlank { root?.packageName?.toString().orEmpty() }
  if (detected.isNotBlank()) activePackage = detected
  return detected
 }
 private fun foregroundSnapshot(): JSONObject {
  val allWindows = try { windows } catch (_:Exception) { emptyList() }
  val activeWindow = allWindows.firstOrNull { it.isActive }
  val activeRoot = try { activeWindow?.root } catch (_:Exception) { null }
  val root = activeRoot ?: try { rootInActiveWindow } catch (_:Exception) { null }
  val activeWindowPackage = activeRoot?.packageName?.toString().orEmpty()
  val rootPackage = root?.packageName?.toString().orEmpty()
  val detected = activeWindowPackage.ifBlank { rootPackage }.ifBlank { activePackage }
  if (detected.isNotBlank()) activePackage = detected
  return JSONObject()
   .put("active_package",detected)
   .put("notebooklm_foreground",detected==notebookPackage)
   .put("active_window_package",activeWindowPackage)
   .put("root_package",rootPackage)
   .put("tracked_package",activePackage)
   .put("window_count",allWindows.size)
 }
 private fun requireNotebook() {
  val snapshot=foregroundSnapshot()
  if(!snapshot.optBoolean("notebooklm_foreground")) {
   throw IllegalStateException("NotebookLM is not foreground (detected: ${snapshot.optString("active_package","unknown")})")
  }
 }
 private fun tree():JSONArray {
  val out=JSONArray(); val root=rootInActiveWindow ?: return out
  val stack=java.util.ArrayDeque<AccessibilityNodeInfo>(); stack.add(root); var count=0
  while(stack.isNotEmpty() && count<180) {
   val n=stack.removeLast(); val t=n.text?.toString().orEmpty(); val d=n.contentDescription?.toString().orEmpty()
   if(t.isNotBlank() || d.isNotBlank() || n.isClickable || n.isEditable) {
    out.put(JSONObject().put("text",t.take(200)).put("description",d.take(200))
     .put("view_id",n.viewIdResourceName.orEmpty().take(120)).put("class",n.className?.toString().orEmpty())
     .put("clickable",n.isClickable).put("editable",n.isEditable).put("scrollable",n.isScrollable)); count++
   }
   for(i in 0 until n.childCount) n.getChild(i)?.let { stack.add(it) }
  }
  return out
 }
 private fun clickText(target:String):Boolean {
  val root=rootInActiveWindow ?: return false
  for(n in root.findAccessibilityNodeInfosByText(target)) {
   var p:AccessibilityNodeInfo?=n; var depth=0
   while(p!=null && depth++<8) { if(p.isClickable) return p.performAction(AccessibilityNodeInfo.ACTION_CLICK); p=p.parent }
  }
  return false
 }
 private fun setText(target:String,value:String):Boolean {
  val root=rootInActiveWindow ?: return false
  val candidates=if(target.isBlank()) emptyList() else root.findAccessibilityNodeInfosByText(target)
  val node=candidates.firstOrNull { it.isEditable } ?: findEditable(root) ?: return false
  val args=android.os.Bundle().apply { putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE,value) }
  return node.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT,args)
 }
 private fun typeText(value:String):JSONObject {
  if(value.isEmpty()) throw IllegalArgumentException("text required")
  if(value.length>4000) throw IllegalArgumentException("text exceeds 4000 characters")
  val root=rootInActiveWindow ?: throw IllegalStateException("NotebookLM window is unavailable")
  // Never guess which field to edit: require the user/agent to focus the intended field first.
  val target=try { root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT) } catch (_:Exception) { null }
   ?: throw IllegalStateException("No focused input field. Tap the intended NotebookLM editor first.")
  if(target.isEditable) {
   val args=android.os.Bundle().apply { putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE,value) }
   if(target.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT,args))
    return JSONObject().put("typed",true).put("method","set_text").put("field",target.className?.toString().orEmpty())
  }
  val clipboard=getSystemService(android.content.Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager
  val previous=try { if(clipboard.hasPrimaryClip()) clipboard.primaryClip else null } catch (_:Exception) { null }
  clipboard.setPrimaryClip(android.content.ClipData.newPlainText("NotebookLM input",value))
  val pasted=try { target.performAction(AccessibilityNodeInfo.ACTION_PASTE) } finally {
   try {
    if(previous!=null) clipboard.setPrimaryClip(previous)
    else clipboard.setPrimaryClip(android.content.ClipData.newPlainText("", ""))
   } catch (_:Exception) {}
  }
  if(!pasted) throw IllegalStateException("Paste was not accepted. Tap the NotebookLM text editor and retry.")
  return JSONObject().put("typed",true).put("method","paste").put("field",target.className?.toString().orEmpty())
 }
 private fun findEditable(n:AccessibilityNodeInfo):AccessibilityNodeInfo? {
  if(n.isEditable && n.isEnabled) return n
  for(i in 0 until n.childCount) { val found=n.getChild(i)?.let { findEditable(it) }; if(found!=null) return found }
  return null
 }
 private fun scroll():Boolean {
  val root=rootInActiveWindow ?: return false; val q=java.util.ArrayDeque<AccessibilityNodeInfo>(); q.add(root)
  while(q.isNotEmpty()) { val n=q.removeLast(); if(n.isScrollable) return n.performAction(AccessibilityNodeInfo.ACTION_SCROLL_FORWARD); for(i in 0 until n.childCount) n.getChild(i)?.let { q.add(it) } }
  return false
 }
 private fun screenshot():JSONObject {
  if(Build.VERSION.SDK_INT<30) throw IllegalStateException("Screenshot requires Android 11+")
  val latch=CountDownLatch(1); var encoded=""; var error=""
  takeScreenshot(Display.DEFAULT_DISPLAY,shotExecutor,object:TakeScreenshotCallback {
   override fun onSuccess(result:ScreenshotResult) {
    try {
     val buffer=result.hardwareBuffer; val bitmap=Bitmap.wrapHardwareBuffer(buffer,result.colorSpace)
     if(bitmap!=null) { val out=ByteArrayOutputStream(); bitmap.compress(Bitmap.CompressFormat.PNG,100,out); encoded=Base64.encodeToString(out.toByteArray(),Base64.NO_WRAP); bitmap.recycle() }
     else error="Screenshot bitmap unavailable"
     buffer.close()
    } catch(e:Exception) { error=e.message ?: "Screenshot failed" }
    latch.countDown()
   }
   override fun onFailure(errorCode:Int) { error="Screenshot failed: $errorCode"; latch.countDown() }
  })
  if(!latch.await(8,TimeUnit.SECONDS)) throw IllegalStateException("Screenshot timed out")
  if(error.isNotBlank()) throw IllegalStateException(error)
  return JSONObject().put("png_base64",encoded)
 }
}
