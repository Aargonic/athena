package ai.athena.phone

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.content.Context
import android.content.pm.PackageManager
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.media.MediaPlayer
import android.media.MediaRecorder
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.InputType
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.widget.Button
import android.widget.EditText
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.Executors

/**
 * Athena on the phone, as a native app. It talks to the NUC's phone gateway (athena_phone.py)
 * over Tailscale, the same way the web page did: the gateway checks who you are from Tailscale
 * and adds her server key itself, so this app never holds the key.
 *
 * The calls it makes are the four the gateway allows (/v1/info, chat, speak, listen) plus the
 * Brain chip's status (/brain/athena/brain), /v1/reply/<id> to pick up a reply it missed, and
 * /v1/files to list and download the files she made (Word/Excel/PowerPoint, kept on the PC).
 *
 * Missed replies: if you leave the app while she's thinking, Android may cut the connection. Each
 * message carries an id (X-Athena-Reply-Id); the gateway keeps her reply under it for 30 minutes,
 * and the app fetches it when the connection drops or when you come back.
 */
class MainActivity : Activity() {

    // Her colours, from the desktop interface.
    private val bg = Color.parseColor("#0D0817")
    private val panel = Color.parseColor("#1A1029")
    private val line = Color.parseColor("#3A2A55")
    private val violet = Color.parseColor("#9B7BFF")
    private val ink = Color.parseColor("#EFE9FF")
    private val dim = Color.parseColor("#A99BC8")
    private val green = Color.parseColor("#4ADE80")
    private val red = Color.parseColor("#F87171")

    private val io = Executors.newFixedThreadPool(3)
    private val ui = Handler(Looper.getMainLooper())
    private val prefs by lazy { getSharedPreferences("athena", Context.MODE_PRIVATE) }

    private lateinit var transcript: LinearLayout
    private lateinit var scroll: ScrollView
    private lateinit var input: EditText
    private lateinit var sendBtn: Button
    private lateinit var micBtn: Button
    private lateinit var voiceBtn: Button
    private lateinit var statusDot: View
    private lateinit var statusText: TextView
    private lateinit var brainChip: TextView

    private val history = mutableListOf<JSONObject>()   // {role, content}, kept between launches
    private var brainModel = ""
    private var powerMode: Boolean? = null
    private var busy = false
    private var voiceOn = true
    private var recorder: MediaRecorder? = null
    private var recording: File? = null
    private var player: MediaPlayer? = null

    private val base: String
        get() = (prefs.getString("url", null) ?: BuildConfig.ATHENA_URL).trimEnd('/')

    private val poll = object : Runnable {
        override fun run() { checkServer(); ui.postDelayed(this, 15_000) }
    }

    // ------------------------------------------------------------------ layout

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.statusBarColor = bg
        window.navigationBarColor = bg
        voiceOn = prefs.getBoolean("voice", true)

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(bg)
        }

        // Header: mark, name, status, Brain chip, voice and new chat.
        val header = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(16), dp(12), dp(16), dp(10))
        }
        val titleRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        val mark = ImageView(this).apply {
            setImageBitmap(BitmapFactory.decodeResource(resources, R.mipmap.ic_launcher))
            layoutParams = LinearLayout.LayoutParams(dp(40), dp(40))
        }
        val title = TextView(this).apply {
            this.text = "ATHENA"
            setTextColor(ink)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 20f)
            typeface = Typeface.create(Typeface.SERIF, Typeface.BOLD)
            letterSpacing = 0.25f
            setPadding(dp(12), 0, 0, 0)
            setOnLongClickListener { askForAddress(); true }
        }
        titleRow.addView(mark)
        titleRow.addView(title)
        header.addView(titleRow)

        val chips = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(0, dp(10), 0, 0)
        }
        val statusChip = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            background = pill(panel, line)
            setPadding(dp(10), dp(5), dp(10), dp(5))
        }
        statusDot = View(this).apply {
            background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(dim) }
            layoutParams = LinearLayout.LayoutParams(dp(8), dp(8)).apply { rightMargin = dp(6) }
        }
        statusText = small("Connecting…")
        statusChip.addView(statusDot)
        statusChip.addView(statusText)
        brainChip = small("Brain …").apply {
            background = pill(panel, line)
            setPadding(dp(10), dp(5), dp(10), dp(5))
            maxLines = 1
            ellipsize = android.text.TextUtils.TruncateAt.END
        }
        chips.addView(statusChip)
        chips.addView(brainChip, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f).apply { leftMargin = dp(8) })
        header.addView(chips)

        val actions = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setPadding(0, dp(8), 0, 0)
        }
        voiceBtn = chipButton(if (voiceOn) "Voice on" else "Voice off") {
            voiceOn = !voiceOn
            prefs.edit().putBoolean("voice", voiceOn).apply()
            voiceBtn.text = if (voiceOn) "Voice on" else "Voice off"
            if (!voiceOn) { stopSpeaking(); forgetSpeech() }
        }
        val newChat = chipButton("New chat") {
            history.clear(); saveHistory(); transcript.removeAllViews(); stopSpeaking(); forgetSpeech()
            note("New chat. What can I do for you?")
        }
        val files = chipButton("Files") { showFiles() }
        actions.addView(voiceBtn)
        actions.addView(newChat, LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { leftMargin = dp(8) })
        actions.addView(files, LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { leftMargin = dp(8) })
        header.addView(actions)
        root.addView(header)
        root.addView(View(this).apply { setBackgroundColor(line) }, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 1))

        // The conversation.
        transcript = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(12), dp(12), dp(12), dp(12))
        }
        scroll = ScrollView(this).apply { addView(transcript); isFillViewport = true }
        root.addView(scroll, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f))

        // Input bar: text, mic, send.
        val bar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(10), dp(8), dp(10), dp(10))
        }
        input = EditText(this).apply {
            hint = "Ask Athena anything…"
            setHintTextColor(dim)
            setTextColor(ink)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f)
            background = pill(panel, line, 24f)
            setPadding(dp(16), dp(12), dp(16), dp(12))
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES or InputType.TYPE_TEXT_FLAG_MULTI_LINE
            maxLines = 5
            imeOptions = EditorInfo.IME_ACTION_SEND
            setRawInputType(InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES)
            setOnEditorActionListener { _, id, _ ->
                if (id == EditorInfo.IME_ACTION_SEND || id == EditorInfo.IME_NULL) { sendTyped(); true } else false
            }
        }
        micBtn = roundButton("🎤") { toggleMic() }
        sendBtn = roundButton("➤") { sendTyped() }
        bar.addView(input, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        bar.addView(micBtn, LinearLayout.LayoutParams(dp(48), dp(48)).apply { leftMargin = dp(8) })
        bar.addView(sendBtn, LinearLayout.LayoutParams(dp(48), dp(48)).apply { leftMargin = dp(8) })
        root.addView(bar)

        setContentView(root)

        loadHistory()
        if (history.isEmpty()) note("Good to see you. Type below, or tap the mic to talk.")
        if (base.isEmpty()) askForAddress()
    }

    override fun onResume() { super.onResume(); inFront = true; ui.post(poll); resumePending(); resumeSpeech() }
    override fun onPause() { super.onPause(); inFront = false; ui.removeCallbacks(poll) }
    override fun onDestroy() {
        super.onDestroy()
        stopSpeaking()
        recorder?.release()
        io.shutdownNow()
    }

    // ------------------------------------------------------------------ messages on screen

    private fun bubble(content: String, mine: Boolean, meta: String = ""): TextView {
        val box = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = if (mine) Gravity.END else Gravity.START
        }
        val tv = TextView(this).apply {
            this.text = plain(content)
            setTextColor(ink)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f)
            setLineSpacing(0f, 1.15f)
            setTextIsSelectable(true)
            background = pill(if (mine) Color.parseColor("#2C1D4D") else panel, if (mine) violet else line, 16f)
            setPadding(dp(14), dp(10), dp(14), dp(10))
        }
        box.addView(tv, LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply {
            if (mine) leftMargin = dp(48) else rightMargin = dp(48)
        })
        if (meta.isNotEmpty()) box.addView(small(meta).apply { setPadding(dp(6), dp(3), dp(6), 0) })
        if (!mine) madeFiles(content).forEach { name ->
            box.addView(chipButton("⬇ $name") { download(name) }, LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(6) })
        }
        transcript.addView(box, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { bottomMargin = dp(10) })
        scrollDown()
        return tv
    }

    private fun note(content: String) {
        transcript.addView(small(content).apply {
            gravity = Gravity.CENTER
            setPadding(dp(8), dp(4), dp(8), dp(12))
        }, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT))
        scrollDown()
    }

    private fun scrollDown() = scroll.post { scroll.fullScroll(View.FOCUS_DOWN) }

    // Light clean-up of her markdown for a plain text bubble.
    private fun plain(s: String) = s.replace(Regex("\\*\\*(.+?)\\*\\*"), "$1")
        .replace(Regex("```\\w*\\n?"), "").replace("`", "")
        .replace(Regex("(?m)^#{1,6}\\s+"), "").replace(Regex("(?m)^\\s*[-*]\\s+"), "• ")

    // ------------------------------------------------------------------ talking to her

    private fun sendTyped() {
        val t = input.text.toString().trim()
        if (t.isEmpty() || busy) return
        input.setText("")
        (getSystemService(INPUT_METHOD_SERVICE) as InputMethodManager).hideSoftInputFromWindow(input.windowToken, 0)
        ask(t)
    }

    private fun ask(t: String) {
        if (base.isEmpty()) { askForAddress(); return }
        busy = true
        setBusy(true)
        stopSpeaking()
        forgetSpeech()
        bubble(t, mine = true)
        history.add(JSONObject().put("role", "user").put("content", t))
        saveHistory()
        val waiting = bubble(if (powerMode == false) "Thinking… (on the NUC's brain, the PC is off: this can take a minute)" else "Thinking…", mine = false)
        waiting.setTextColor(dim)

        val rid = java.util.UUID.randomUUID().toString().replace("-", "")
        setPending(rid)

        io.execute {
            var reply: String
            var meta = ""
            try {
                if (brainModel.isEmpty()) fetchInfo()
                val msgs = JSONArray()
                history.takeLast(12).forEach { msgs.put(it) }
                val body = JSONObject().put("model", brainModel).put("messages", msgs).put("stream", false)
                val (code, bytes) = http("POST", "/v1/chat/completions", body.toString().toByteArray(), "application/json", 300_000,
                    mapOf("X-Athena-Reply-Id" to rid))
                val r = parseReply(code, bytes)
                reply = r.first; meta = r.second
                history.add(JSONObject().put("role", "assistant").put("content", reply))
                saveHistory(); setPending(null)
            } catch (e: java.net.SocketTimeoutException) {
                reply = "That took over 5 minutes, so I stopped waiting. My brain may be busy (a game on the PC slows it down). Please try again."
                dropUnanswered(); setPending(null)
            } catch (e: ServerError) {
                reply = "Something went wrong on my side: ${e.message}"
                dropUnanswered(); setPending(null)
            } catch (e: IOException) {
                // Usually you left the app and Android cut the connection; she may still be answering.
                ui.post { waiting.text = "Lost the connection while I was thinking. Fetching my reply…" }
                val r = settle(fetchMissed(rid))
                reply = r.first; meta = r.second
            } catch (e: Exception) {
                reply = "Something went wrong on my side: ${e.message}"
                dropUnanswered(); setPending(null)
            }
            ui.post { show(waiting, reply, meta) }
        }
    }

    private fun show(waiting: TextView, reply: String, meta: String) {
        (waiting.parent as? View)?.let { transcript.removeView(it) }
        bubble(reply, mine = false, meta = meta)
        busy = false
        setBusy(false)
        checkServer()
        if (voiceOn && meta.isNotEmpty()) speak(reply)
    }

    /** Her reply and the small line under it (brain, tools used), from a chat completion. */
    private fun parseReply(code: Int, bytes: ByteArray): Pair<String, String> {
        val j = try { JSONObject(String(bytes)) } catch (_: Exception) { throw ServerError("error $code") }
        if (code != 200) throw ServerError(j.optString("detail", "error $code"))
        val m = j.getJSONArray("choices").getJSONObject(0).getJSONObject("message")
        val reply = m.optString("content", "").trim().ifEmpty { "(No reply.)" }
        val tools = mutableSetOf<String>()
        m.optJSONArray("tool_calls")?.let { arr ->
            for (i in 0 until arr.length()) arr.getJSONObject(i).optJSONObject("function")?.optString("name")?.let { if (it.isNotEmpty()) tools.add(it) }
        }
        val meta = listOf(j.optString("model"), if (tools.isEmpty()) "" else "used " + tools.joinToString(", ")).filter { it.isNotEmpty() }.joinToString(" · ")
        return reply to meta
    }

    // ------------------------------------------------------------------ replies you missed

    private class ServerError(msg: String) : IOException(msg)

    private sealed class Missed {
        class Got(val code: Int, val bytes: ByteArray) : Missed()
        object Lost : Missed()         // the gateway has no reply under that id (expired, or the NUC restarted)
        object Unreachable : Missed()  // can't reach the gateway right now; try again when you're back
    }

    private fun setPending(rid: String?) {
        val e = prefs.edit()
        if (rid == null) e.remove("pending").remove("pendingAt")
        else e.putString("pending", rid).putLong("pendingAt", System.currentTimeMillis())
        e.apply()
    }

    private fun dropUnanswered() {
        if (history.lastOrNull()?.optString("role") == "user") { history.removeAt(history.size - 1); saveHistory() }
    }

    /** Ask the gateway for the reply kept under [rid], waiting while she's still thinking. */
    private fun fetchMissed(rid: String): Missed {
        val since = prefs.getLong("pendingAt", 0L)
        if (System.currentTimeMillis() - since > 30 * 60_000L) return Missed.Lost
        var failures = 0
        while (true) {
            val (code, bytes) = try {
                http("GET", "/v1/reply/$rid", null, null, 10_000)
            } catch (e: IOException) {
                if (++failures >= 3) return Missed.Unreachable
                Thread.sleep(2_000); continue
            }
            when (code) {
                202 -> if (System.currentTimeMillis() - since > 340_000L) return Missed.Lost else Thread.sleep(3_000)
                404 -> return Missed.Lost
                else -> return Missed.Got(code, bytes)
            }
        }
    }

    /** What to show for a fetched missed reply; keeps it pending only if the gateway was unreachable. */
    private fun settle(m: Missed): Pair<String, String> = when (m) {
        is Missed.Got -> try {
            val r = parseReply(m.code, m.bytes)
            history.add(JSONObject().put("role", "assistant").put("content", r.first))
            saveHistory(); setPending(null)
            r
        } catch (e: Exception) {
            dropUnanswered(); setPending(null)
            "Something went wrong on my side: ${e.message}" to ""
        }
        Missed.Lost -> {
            dropUnanswered(); setPending(null)
            "I lost my reply to that one (the NUC may have restarted). Please ask again." to ""
        }
        Missed.Unreachable ->
            "I can't reach my server right now. Check that Tailscale is on on this phone, and that the NUC is on. I'll pick up my reply when you're back in the app." to ""
    }

    /** Coming back to the app: pick up a reply that arrived while the connection was gone. */
    private fun resumePending() {
        val rid = prefs.getString("pending", null) ?: return
        if (busy || base.isEmpty()) return
        if (history.lastOrNull()?.optString("role") != "user") { setPending(null); return }
        busy = true
        setBusy(true)
        val waiting = bubble("Picking up my reply…", mine = false)
        waiting.setTextColor(dim)
        io.execute {
            val r = try { settle(fetchMissed(rid)) } catch (e: Exception) { "Something went wrong on my side: ${e.message}" to "" }
            ui.post { show(waiting, r.first, r.second) }
        }
    }

    private fun setBusy(b: Boolean) {
        sendBtn.isEnabled = !b; micBtn.isEnabled = !b
        sendBtn.alpha = if (b) 0.4f else 1f; micBtn.alpha = if (b) 0.4f else 1f
    }

    // ------------------------------------------------------------------ status and Brain chip

    private fun fetchInfo() {
        val (code, bytes) = http("GET", "/v1/info", null, null, 6_000)
        if (code != 200) throw IOException("server answered $code")
        brainModel = JSONObject(String(bytes)).optString("model", brainModel)
    }

    private fun checkServer() {
        if (base.isEmpty()) return
        io.execute {
            var online = false
            var label = ""
            try {
                fetchInfo()
                online = true
                label = if (brainModel.isNotEmpty()) "Brain $brainModel" else ""
                try {
                    val (_, bytes) = http("GET", "/brain/athena/brain", null, null, 6_000)
                    val b = JSONObject(String(bytes))
                    powerMode = if (b.has("power_mode")) b.optBoolean("power_mode") else null
                    val last = b.optJSONObject("last_reply")
                    label = if (last != null && last.optString("model").isNotEmpty()) "Brain ${last.optString("model")} · ${last.optString("where")}"
                    else if (b.optString("model").isNotEmpty()) "Brain ${b.optString("model")} · ${b.optString("where")} (next)" else label
                } catch (_: Exception) { /* router status unavailable: keep the server's own default */ }
            } catch (_: Exception) { }
            ui.post {
                (statusDot.background as GradientDrawable).setColor(if (online) green else red)
                statusText.text = if (online) "Online · NUC" else "Offline"
                if (label.isNotEmpty()) brainChip.text = label
            }
        }
    }

    // ------------------------------------------------------------------ her voice

    // Her voice waits for you: if you've left the app (to open a file, say) when the audio is
    // ready, it plays when you come back; if leaving cut the connection while it was being
    // made, it's asked for again when you come back. A new message or New chat forgets it.
    private var inFront = false
    private var speechText: String? = null   // a reply still to be spoken
    private var speechReady: File? = null    // its audio, made but not yet played
    private var speechTry = 0                // bumped to forget an older reply's audio
    private var speechAsking = false         // a request for the audio is on its way

    private fun speak(reply: String) {
        val clean = reply.replace(Regex("```[\\s\\S]*?```"), " I've put the code on screen. ")
            .replace(Regex("[*_#`>|\\[\\]]"), "").take(3000)
        speechText = reply
        speechReady = null
        val attempt = ++speechTry
        speechAsking = true
        io.execute {
            try {
                val (code, bytes) = http("POST", "/v1/speech/synthesize", JSONObject().put("text", clean).toString().toByteArray(), "application/json", 120_000)
                if (code != 200) { ui.post { if (attempt == speechTry) { speechText = null; speechAsking = false } }; return@execute }
                val f = File(cacheDir, "reply-$attempt.wav").apply { writeBytes(bytes) }
                ui.post {
                    if (attempt != speechTry || !voiceOn) { f.delete(); return@post }
                    speechAsking = false
                    speechReady = f
                    if (inFront) playReady()   // otherwise onResume plays it
                }
            } catch (_: Exception) {
                // Usually the connection was cut because you left the app: keep speechText,
                // and onResume asks again. (If you're still here, there's no voice this time.)
                ui.post { if (attempt == speechTry) { speechAsking = false; if (inFront) speechText = null } }
            }
        }
    }

    private fun playReady() {
        val f = speechReady ?: return
        speechReady = null
        speechText = null
        stopSpeaking()
        try {
            player = MediaPlayer().apply {
                setDataSource(f.path)
                setOnCompletionListener { stopSpeaking(); f.delete() }
                prepare(); start()
            }
        } catch (_: Exception) { stopSpeaking() }
    }

    /** Coming back to the app: play a reply's voice that's waiting, or ask for it again. */
    private fun resumeSpeech() {
        if (!voiceOn) { forgetSpeech(); return }
        if (speechReady != null) playReady()
        else if (!speechAsking) speechText?.let { speak(it) }  // still on its way: it plays when ready
    }

    private fun forgetSpeech() {
        speechTry++
        speechAsking = false
        speechText = null
        speechReady?.delete()
        speechReady = null
    }

    private fun stopSpeaking() {
        player?.let { try { it.stop() } catch (_: Exception) {}; it.release() }
        player = null
    }

    // ------------------------------------------------------------------ listening

    private fun toggleMic() {
        if (recorder != null) { stopRecording(); return }
        if (busy) return
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), 1)
            return
        }
        stopSpeaking()
        val f = File(cacheDir, "speech.m4a")
        try {
            recorder = MediaRecorder(this).apply {
                setAudioSource(MediaRecorder.AudioSource.VOICE_RECOGNITION)
                setOutputFormat(MediaRecorder.OutputFormat.MPEG_4)
                setAudioEncoder(MediaRecorder.AudioEncoder.AAC)
                setAudioSamplingRate(16_000)
                setAudioChannels(1)
                setAudioEncodingBitRate(64_000)
                setOutputFile(f.path)
                prepare(); start()
            }
            recording = f
            micBtn.text = "■"
            micBtn.background = circle(red)
            note("Listening… tap ■ when you're done.")
        } catch (e: Exception) {
            recorder?.release(); recorder = null
            note("I can't use the microphone: ${e.message}")
        }
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        if (grantResults.firstOrNull() == PackageManager.PERMISSION_GRANTED) toggleMic()
        else note("I need the microphone permission to listen. You can still type.")
    }

    private fun stopRecording() {
        val r = recorder ?: return
        recorder = null
        micBtn.text = "🎤"
        micBtn.background = circle(panel, line)
        try { r.stop() } catch (_: Exception) { r.release(); note("That was too short. Tap the mic and speak."); return }
        r.release()
        val f = recording ?: return
        note("Transcribing…")
        io.execute {
            val said = try {
                val boundary = "athena" + System.nanoTime()
                val out = ByteArrayOutputStream()
                out.write("--$boundary\r\nContent-Disposition: form-data; name=\"file\"; filename=\"speech.m4a\"\r\nContent-Type: audio/mp4\r\n\r\n".toByteArray())
                out.write(f.readBytes())
                out.write("\r\n--$boundary--\r\n".toByteArray())
                val (code, bytes) = http("POST", "/v1/speech/transcribe", out.toByteArray(), "multipart/form-data; boundary=$boundary", 120_000)
                if (code == 200) JSONObject(String(bytes)).optString("text").trim() else ""
            } catch (_: Exception) { null }
            ui.post {
                when {
                    said == null -> note("I can't reach my server to listen. Is Tailscale on?")
                    said.isEmpty() -> note("I didn't catch that.")
                    else -> ask(said)
                }
            }
        }
    }

    // ------------------------------------------------------------------ files she made

    private val fileTypes = mapOf(
        "docx" to "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "xlsx" to "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "pptx" to "application/vnd.openxmlformats-officedocument.presentationml.presentation")

    /** File names in a reply like "…\Documents\Athena\Plan.docx", for a download button. */
    private fun madeFiles(reply: String): List<String> {
        if (!reply.contains("Athena", ignoreCase = true)) return emptyList()  // only replies about her folder
        val inPath = Regex("""Athena[\\/]([^\\/:*?"<>|`*\r\n]+?\.(?:docx|xlsx|pptx))""", RegexOption.IGNORE_CASE)
        val quoted = Regex("""[*`"]([^*`"\\/:?<>|\r\n]+?\.(?:docx|xlsx|pptx))[*`"]""", RegexOption.IGNORE_CASE)
        return (inPath.findAll(reply) + quoted.findAll(reply)).map { it.groupValues[1].trim() }.distinct().toList()
    }

    private fun showFiles() {
        if (base.isEmpty()) { askForAddress(); return }
        android.widget.Toast.makeText(this, "Getting the list from the PC…", android.widget.Toast.LENGTH_SHORT).show()
        io.execute {
            val msg: String
            val names = mutableListOf<String>()
            val labels = mutableListOf<String>()
            try {
                val (code, bytes) = http("GET", "/v1/files", null, null, 30_000)
                if (code != 200) throw IOException(try { JSONObject(String(bytes)).optString("detail") } catch (_: Exception) { "error $code" })
                val arr = JSONArray(String(bytes))
                for (i in 0 until arr.length()) {
                    val f = arr.getJSONObject(i)
                    names.add(f.getString("name"))
                    labels.add("${f.getString("name")}\n${f.optString("modified")} · ${f.optDouble("kb")} KB")
                }
                msg = if (names.isEmpty()) "Athena hasn't made any files yet. Ask her for a document, spreadsheet or slides." else ""
            } catch (e: Exception) {
                ui.post { AlertDialog.Builder(this).setTitle("Files").setMessage(e.message ?: "Couldn't get the list.").setPositiveButton("OK", null).show() }
                return@execute
            }
            ui.post {
                val d = AlertDialog.Builder(this).setTitle("Files Athena made")
                if (names.isEmpty()) d.setMessage(msg) else d.setItems(labels.toTypedArray()) { _, i -> download(names[i]) }
                d.setNegativeButton("Close", null).show()
            }
        }
    }

    /** Download one file from the PC (through the NUC) into Downloads/Athena, then open it. */
    private fun download(name: String) {
        if (base.isEmpty()) { askForAddress(); return }
        android.widget.Toast.makeText(this, "Downloading $name…", android.widget.Toast.LENGTH_SHORT).show()
        io.execute {
            try {
                val (code, bytes) = http("GET", "/v1/files/" + android.net.Uri.encode(name), null, null, 120_000)
                if (code != 200) throw IOException(try { JSONObject(String(bytes)).optString("detail") } catch (_: Exception) { "error $code" })
                val mime = fileTypes[name.substringAfterLast('.').lowercase()] ?: "application/octet-stream"
                val uri = save(name, mime, bytes)
                ui.post {
                    try {
                        startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW).apply {
                            setDataAndType(uri, mime)
                            addFlags(android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION)
                        })
                    } catch (_: Exception) {
                        android.widget.Toast.makeText(this, "Saved to Downloads/Athena. No app here opens this kind of file.", android.widget.Toast.LENGTH_LONG).show()
                    }
                }
            } catch (e: Exception) {
                ui.post { AlertDialog.Builder(this).setTitle("Couldn't download").setMessage(e.message ?: "Something went wrong.").setPositiveButton("OK", null).show() }
            }
        }
    }

    private fun save(name: String, mime: String, bytes: ByteArray): android.net.Uri {
        if (android.os.Build.VERSION.SDK_INT >= 29) {
            val values = android.content.ContentValues().apply {
                put(android.provider.MediaStore.MediaColumns.DISPLAY_NAME, name)
                put(android.provider.MediaStore.MediaColumns.MIME_TYPE, mime)
                put(android.provider.MediaStore.MediaColumns.RELATIVE_PATH, android.os.Environment.DIRECTORY_DOWNLOADS + "/Athena")
            }
            val uri = contentResolver.insert(android.provider.MediaStore.Downloads.EXTERNAL_CONTENT_URI, values)
                ?: throw IOException("Couldn't save to Downloads.")
            contentResolver.openOutputStream(uri)?.use { it.write(bytes) } ?: throw IOException("Couldn't save to Downloads.")
            return uri
        }
        throw IOException("Downloading files needs Android 10 or newer. They're also in OneDrive.")
    }

    // ------------------------------------------------------------------ plumbing

    private fun http(method: String, path: String, body: ByteArray?, type: String?, timeoutMs: Int,
                     headers: Map<String, String> = emptyMap()): Pair<Int, ByteArray> {
        val c = URL(base + path).openConnection() as HttpURLConnection
        c.requestMethod = method
        headers.forEach { (k, v) -> c.setRequestProperty(k, v) }
        c.connectTimeout = 10_000
        c.readTimeout = timeoutMs
        if (body != null) {
            c.doOutput = true
            c.setRequestProperty("Content-Type", type)
            c.setFixedLengthStreamingMode(body.size)
            c.outputStream.use { it.write(body) }
        }
        val code = c.responseCode
        val bytes = (if (code < 400) c.inputStream else c.errorStream)?.use { it.readBytes() } ?: ByteArray(0)
        c.disconnect()
        return code to bytes
    }

    private fun loadHistory() {
        try {
            val arr = JSONArray(prefs.getString("history", "[]"))
            for (i in 0 until arr.length()) {
                val m = arr.getJSONObject(i)
                history.add(m)
                bubble(m.optString("content"), mine = m.optString("role") == "user")
            }
        } catch (_: Exception) { }
    }

    private fun saveHistory() {
        val arr = JSONArray()
        history.takeLast(60).forEach { arr.put(it) }
        prefs.edit().putString("history", arr.toString()).apply()
    }

    private fun askForAddress() {
        val field = EditText(this).apply {
            setText(base.ifEmpty { "https://" })
            inputType = InputType.TYPE_TEXT_VARIATION_URI
            setSingleLine()
        }
        AlertDialog.Builder(this)
            .setTitle("Athena's address")
            .setMessage("Her address on your Tailscale network, like https://athena.<your tailnet>.ts.net")
            .setView(field)
            .setPositiveButton("Save") { _, _ ->
                prefs.edit().putString("url", field.text.toString().trim().trimEnd('/')).apply()
                brainModel = ""
                checkServer()
            }
            .setNegativeButton("Cancel", null)
            .show()
    }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    private fun small(s: String) = TextView(this).apply {
        text = s
        setTextColor(dim)
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
    }

    private fun pill(fill: Int, stroke: Int, radiusDp: Float = 999f) = GradientDrawable().apply {
        setColor(fill)
        setStroke(dp(1), stroke)
        cornerRadius = radiusDp * resources.displayMetrics.density
    }

    private fun circle(fill: Int, stroke: Int? = null) = GradientDrawable().apply {
        shape = GradientDrawable.OVAL
        setColor(fill)
        if (stroke != null) setStroke(dp(1), stroke)
    }

    private fun chipButton(label: String, onClick: () -> Unit) = Button(this).apply {
        text = label
        isAllCaps = false
        setTextColor(ink)
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
        background = pill(panel, line)
        minHeight = 0; minimumHeight = 0; minWidth = 0; minimumWidth = 0
        setPadding(dp(12), dp(6), dp(12), dp(6))
        stateListAnimator = null
        setOnClickListener { onClick() }
    }

    private fun roundButton(label: String, onClick: () -> Unit) = Button(this).apply {
        text = label
        setTextColor(ink)
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 18f)
        background = circle(panel, line)
        setPadding(0, 0, 0, 0)
        minHeight = 0; minimumHeight = 0; minWidth = 0; minimumWidth = 0
        stateListAnimator = null
        setOnClickListener { onClick() }
    }
}
