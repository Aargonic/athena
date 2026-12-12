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
import android.widget.FrameLayout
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
 * /v1/files to list and download the files she made (Word/Excel/PowerPoint, kept on the PC), and
 * /v1/saves for the To-do and Watch later tabs (your Instagram saves, sorted on the NUC).
 *
 * Missed replies: if you leave the app while she's thinking, Android may cut the connection. Each
 * message carries an id (X-Athena-Reply-Id); the gateway keeps her reply under it for 30 minutes,
 * and the app fetches it when the connection drops or when you come back.
 */
class MainActivity : Activity() {

    // Her colours: the goddess look from the PC (design/athena-design.json).
    private val top = Color.parseColor("#1A0B36")
    private val bg = Color.parseColor("#07030F")
    private val panel = Color.parseColor("#1A1029")
    private val line = Color.parseColor("#3A2A55")
    private val violet = Color.parseColor("#B56CFF")
    private val deep = Color.parseColor("#5A2FC4")
    private val lilac = Color.parseColor("#C99CFF")
    private val gold = Color.parseColor("#D8B46A")
    private val glassFill = Color.parseColor("#14FFFFFF")
    private val glassLine = Color.parseColor("#26FFFFFF")
    private val ink = Color.parseColor("#ECEFF6")
    private val dim = Color.parseColor("#AAB3C5")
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
    // The goddess look (design/athena-design.json): deep violet, her hologram above the
    // conversation, glass bubbles and chips, a gold Greek-key edge, and tabs for your saves.

    private lateinit var holo: ImageView
    private lateinit var holoBox: FrameLayout
    private lateinit var chatPage: LinearLayout
    private lateinit var savesPage: ScrollView
    private lateinit var savesList: LinearLayout
    private lateinit var bar: LinearLayout
    private val tabViews = mutableListOf<TextView>()
    private var tab = 0                 // 0 chat, 1 to-do, 2 watch later
    private var chatHidden = false
    private var saves: JSONObject? = null
    private var holoAnim: android.animation.ObjectAnimator? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.statusBarColor = top
        window.navigationBarColor = bg
        voiceOn = prefs.getBoolean("voice", true)
        chatHidden = prefs.getBoolean("chatHidden", false)

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, intArrayOf(top, Color.parseColor("#12072A"), bg))
        }

        // Header: crest, name and motto; then status and Brain chips.
        val header = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(16), dp(12), dp(16), dp(6))
        }
        val titleRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        val mark = ImageView(this).apply {
            setImageBitmap(BitmapFactory.decodeResource(resources, R.mipmap.ic_launcher))
            layoutParams = LinearLayout.LayoutParams(dp(38), dp(38))
        }
        val names = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(12), 0, 0, 0) }
        names.addView(TextView(this).apply {
            text = "ATHENA"
            setTextColor(ink)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 20f)
            typeface = Typeface.create(Typeface.SERIF, Typeface.BOLD)
            letterSpacing = 0.3f
            setOnLongClickListener { askForAddress(); true }
        })
        names.addView(TextView(this).apply {
            text = "WISDOM · STRATEGY · CRAFT"
            setTextColor(lilac)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 9f)
            letterSpacing = 0.3f
        })
        titleRow.addView(mark)
        titleRow.addView(names)
        header.addView(titleRow)

        val chips = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(0, dp(10), 0, 0)
        }
        val statusChip = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            background = glass()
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
            background = glass()
            setPadding(dp(10), dp(5), dp(10), dp(5))
            maxLines = 1
            ellipsize = android.text.TextUtils.TruncateAt.END
        }
        chips.addView(statusChip)
        chips.addView(brainChip, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f).apply { leftMargin = dp(8) })
        header.addView(chips)
        root.addView(header)

        // Tabs: Chat, To-do, Watch later.
        val tabs = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            background = glass(18f)
            setPadding(dp(4), dp(4), dp(4), dp(4))
        }
        listOf("Chat", "To-do", "Watch later").forEachIndexed { i, label ->
            val t = TextView(this).apply {
                text = label
                gravity = Gravity.CENTER
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f)
                setPadding(0, dp(8), 0, dp(8))
                setOnClickListener { showTab(i) }
            }
            tabViews.add(t)
            tabs.addView(t, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        }
        root.addView(tabs, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply {
            leftMargin = dp(16); rightMargin = dp(16); bottomMargin = dp(6)
        })

        val pages = FrameLayout(this)

        // Chat page: her hologram on its projector, the chat's own buttons, then the conversation.
        chatPage = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        holoBox = FrameLayout(this).apply {
            background = GradientDrawable().apply {
                gradientType = GradientDrawable.RADIAL_GRADIENT
                colors = intArrayOf(Color.parseColor("#665A2FC4"), Color.TRANSPARENT)
                gradientRadius = dp(170).toFloat()
                setGradientCenter(0.5f, 0.55f)
            }
            setOnClickListener { toggleMic() }
        }
        holo = ImageView(this).apply {
            setImageResource(R.drawable.athena_holo)
            scaleType = ImageView.ScaleType.FIT_CENTER
            adjustViewBounds = true
            contentDescription = "Athena"
        }
        holoBox.addView(holo, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT).apply {
            topMargin = dp(4); bottomMargin = dp(4)
        })
        val actions = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.END
            setPadding(0, dp(4), dp(12), 0)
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
        val gap = { LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(6) } }
        actions.addView(voiceBtn)
        actions.addView(newChat, gap())
        actions.addView(files, gap())
        holoBox.addView(actions, FrameLayout.LayoutParams(FrameLayout.LayoutParams.WRAP_CONTENT, FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.END or Gravity.TOP))
        chatPage.addView(holoBox, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 0.9f))

        transcript = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(12), dp(4), dp(12), dp(8))
        }
        scroll = ScrollView(this).apply { addView(transcript); isFillViewport = true; isVerticalFadingEdgeEnabled = true; setFadingEdgeLength(dp(24)) }
        chatPage.addView(scroll, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1.1f))
        pages.addView(chatPage)

        // Saves pages (To-do, Watch later): one list, filled by showTab.
        savesList = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(14), dp(4), dp(14), dp(14))
        }
        savesPage = ScrollView(this).apply { addView(savesList); visibility = View.GONE }
        pages.addView(savesPage)
        root.addView(pages, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f))

        // Input bar: text, mic, send.
        bar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(10), dp(6), dp(10), dp(6))
        }
        input = EditText(this).apply {
            hint = "Ask Athena anything…"
            setHintTextColor(dim)
            setTextColor(ink)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f)
            background = GradientDrawable().apply {
                setColor(glassFill); setStroke(dp(1), Color.parseColor("#80B56CFF")); cornerRadius = dp(24).toFloat()
            }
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
        sendBtn = roundButton("➤") { sendTyped() }.apply { background = sendCircle() }
        bar.addView(input, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        bar.addView(micBtn, LinearLayout.LayoutParams(dp(48), dp(48)).apply { leftMargin = dp(8) })
        bar.addView(sendBtn, LinearLayout.LayoutParams(dp(48), dp(48)).apply { leftMargin = dp(8) })
        root.addView(bar)
        root.addView(Meander(), LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(12)).apply {
            leftMargin = dp(16); rightMargin = dp(16); bottomMargin = dp(6)
        })

        setContentView(root)

        loadHistory()
        if (history.isEmpty()) note("Good to see you. Type below, or tap me or the mic to talk.")
        applyChatHidden()
        showTab(0)
        setHoloState("idle")
        if (base.isEmpty()) askForAddress()
    }

    // ------------------------------------------------------------------ her hologram's states

    /** idle: slow breathing glow; thinking: quick pulse; speaking: brighter, quicker breathing. */
    private fun setHoloState(state: String) {
        holoAnim?.cancel()
        val (low, ms) = when (state) { "thinking" -> 0.55f to 700L; "listening" -> 0.65f to 1200L; "speaking" -> 0.8f to 450L; else -> 0.82f to 2600L }
        holoAnim = android.animation.ObjectAnimator.ofFloat(holo, "alpha", 1f, low).apply {
            duration = ms
            repeatMode = android.animation.ValueAnimator.REVERSE
            repeatCount = android.animation.ValueAnimator.INFINITE
            start()
        }
    }

    // ------------------------------------------------------------------ tabs

    private fun showTab(i: Int) {
        tab = i
        tabViews.forEachIndexed { j, t ->
            if (j == i) {
                t.background = GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, intArrayOf(Color.parseColor("#C99CFF"), deep)).apply { cornerRadius = dp(14).toFloat() }
                t.setTextColor(Color.WHITE)
            } else { t.background = null; t.setTextColor(dim) }
        }
        chatPage.visibility = if (i == 0) View.VISIBLE else View.GONE
        bar.visibility = if (i == 0) View.VISIBLE else View.GONE
        savesPage.visibility = if (i == 0) View.GONE else View.VISIBLE
        if (i != 0) { (getSystemService(INPUT_METHOD_SERVICE) as InputMethodManager).hideSoftInputFromWindow(input.windowToken, 0); fillSaves() }
    }

    // ------------------------------------------------------------------ "hide chat" / "show chat"

    // Handled on the phone at once, never sent to her brain (the same words as on the PC).
    private val chatCmd = Regex("""^\s*(?:hey\s+)?(?:athena[\s,!.]*)?(?:please\s+|can you\s+|could you\s+)?(hide|close|put away|minimi[sz]e|show|open|unhide|restore|bring back|bring)\s+(?:the\s+|my\s+)?(?:chat|conversation|messages)(?:\s+back)?(?:\s+please)?[\s.!?]*$""", RegexOption.IGNORE_CASE)

    private fun chatCommand(t: String): Boolean {
        val m = chatCmd.find(t) ?: return false
        chatHidden = m.groupValues[1].lowercase() in setOf("hide", "close", "put away", "minimise", "minimize")
        prefs.edit().putBoolean("chatHidden", chatHidden).apply()
        applyChatHidden()
        android.widget.Toast.makeText(this, if (chatHidden) "Chat hidden · say or type \"show chat\" to bring it back" else "Chat shown", android.widget.Toast.LENGTH_SHORT).show()
        return true
    }

    private fun applyChatHidden() {
        scroll.visibility = if (chatHidden) View.GONE else View.VISIBLE
        (holoBox.layoutParams as LinearLayout.LayoutParams).weight = if (chatHidden) 2f else 0.9f
        holoBox.requestLayout()
    }

    // ------------------------------------------------------------------ your saves (To-do, Watch later)

    private val doTitles = linkedMapOf("try" to "TOOLS TO TRY", "learn" to "THINGS TO LEARN", "cook" to "RECIPES TO COOK",
        "workout" to "WORKOUTS", "visit" to "PLACES TO VISIT", "buy" to "THINGS TO BUY")
    private var shown = 60

    private fun fillSaves() {
        val s = saves
        if (s == null) {
            savesList.removeAllViews()
            savesList.addView(small("Getting your saves from the NUC…").apply { setPadding(dp(4), dp(16), dp(4), 0) })
            io.execute {
                try {
                    val (code, bytes) = http("GET", "/v1/saves", null, null, 30_000)
                    if (code != 200) throw IOException(try { JSONObject(String(bytes)).optString("detail") } catch (_: Exception) { "error $code" })
                    val j = JSONObject(String(bytes))
                    ui.post { saves = j; shown = 60; if (tab != 0) fillSaves() }
                } catch (e: Exception) {
                    ui.post {
                        savesList.removeAllViews()
                        savesList.addView(small("Couldn't get your saves: ${e.message}. Is Tailscale on?").apply { setPadding(dp(4), dp(16), dp(4), 0) })
                        savesList.addView(chipButton("Try again") { fillSaves() })
                    }
                }
            }
            return
        }
        savesList.removeAllViews()
        val items = s.optJSONArray(if (tab == 1) "todo" else "watch") ?: JSONArray()
        val head = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        head.addView(small(if (tab == 1) "${items.length()} saves you meant to act on · newest first" else "${items.length()} videos you saved to watch · newest first"),
            LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        head.addView(chipButton("Refresh") { saves = null; fillSaves() })
        savesList.addView(head, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { bottomMargin = dp(8) })
        if (items.length() == 0) {
            savesList.addView(small(if (tab == 1) "Nothing here yet. On the NUC: athena saves digest" else "Nothing saved to watch."))
            return
        }
        // To-do is grouped by what to do; Watch later is one list.
        val groups = if (tab == 1) doTitles.keys.toList() else listOf("watch")
        var count = 0
        for (g in groups) {
            val rows = (0 until items.length()).map { items.getJSONObject(it) }.filter { tab != 1 || it.optString("do") == g }
            if (rows.isEmpty()) continue
            if (tab == 1) savesList.addView(TextView(this).apply {
                text = "${doTitles[g]} · ${rows.size}"
                setTextColor(lilac)
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 11f)
                typeface = Typeface.create(Typeface.SERIF, Typeface.BOLD)
                letterSpacing = 0.2f
                setPadding(dp(4), dp(12), dp(4), dp(6))
            })
            for (r in rows) {
                if (count >= shown) break
                savesList.addView(saveRow(r), LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { bottomMargin = dp(8) })
                count++
            }
            if (count >= shown) break
        }
        if (count < items.length()) savesList.addView(chipButton("Show more (${items.length() - count} left)") { shown += 100; fillSaves() })
    }

    private fun saveRow(r: JSONObject): LinearLayout = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        background = glass(16f)
        setPadding(dp(14), dp(10), dp(14), dp(10))
        addView(TextView(this@MainActivity).apply {
            text = r.optString("summary").replaceFirstChar { it.uppercase() }
            setTextColor(ink)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f)
        })
        val saved = r.optString("saved").let { d ->
            try { java.time.LocalDate.parse(d).format(java.time.format.DateTimeFormatter.ofPattern("d MMM yyyy")) } catch (_: Exception) { d }
        }
        addView(small("@${r.optString("by")} · saved $saved · ${r.optString("topic").replace('_', ' ')}").apply { setPadding(0, dp(3), 0, 0) })
        val link = r.optString("link")
        setOnClickListener {
            if (link.startsWith("https://")) try {
                startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(link)))
            } catch (_: Exception) { android.widget.Toast.makeText(this@MainActivity, "No app here opens that link.", android.widget.Toast.LENGTH_SHORT).show() }
        }
    }

    // ------------------------------------------------------------------ the gold Greek key

    private inner class Meander : View(this@MainActivity) {
        private val paint = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply {
            color = gold; alpha = 130; style = android.graphics.Paint.Style.STROKE; strokeWidth = dp(1).toFloat()
        }
        override fun onDraw(c: android.graphics.Canvas) {
            val h = height.toFloat(); val u = h / 14f; val w = 30 * u
            var x = 0f
            val p = android.graphics.Path()
            p.moveTo(0f, 13 * u); p.lineTo(width.toFloat(), 13 * u)
            while (x < width) {
                p.moveTo(x + 22 * u, 13 * u); p.lineTo(x + 22 * u, u); p.lineTo(x + 6 * u, u)
                p.lineTo(x + 6 * u, 9 * u); p.lineTo(x + 14 * u, 9 * u); p.lineTo(x + 14 * u, 5 * u)
                x += w
            }
            c.drawPath(p, paint)
        }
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
            background = if (mine) GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, intArrayOf(Color.parseColor("#73B56CFF"), Color.parseColor("#595A2FC4"))).apply {
                cornerRadii = floatArrayOf(18f, 18f, 18f, 18f, 6f, 6f, 18f, 18f).map { it * resources.displayMetrics.density }.toFloatArray()
                setStroke(dp(1), Color.parseColor("#73B56CFF"))
            } else GradientDrawable().apply {
                setColor(glassFill); setStroke(dp(1), glassLine)
                cornerRadii = floatArrayOf(18f, 18f, 18f, 18f, 18f, 18f, 6f, 6f).map { it * resources.displayMetrics.density }.toFloatArray()
            }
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
        if (chatCommand(t)) return
        if (base.isEmpty()) { askForAddress(); return }
        busy = true
        setBusy(true)
        stopSpeaking()
        forgetSpeech()
        val voice = if (voiceOn) LiveVoice().also { liveVoice = it } else null
        bubble(t, mine = true)
        history.add(JSONObject().put("role", "user").put("content", t))
        saveHistory()
        setHoloState("thinking")
        val waiting = bubble(if (powerMode == false) "Thinking… (on the NUC's brain, the PC is off: this can take a minute)" else "Thinking…", mine = false)
        waiting.setTextColor(dim)

        val rid = java.util.UUID.randomUUID().toString().replace("-", "")
        setPending(rid)
        val liveStop = java.util.concurrent.atomic.AtomicBoolean(false)
        watchLive(waiting, liveStop, voice)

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
            liveStop.set(true)
            ui.post { show(waiting, reply, meta, voice) }
        }
    }

    /** Her reply as she writes it: the gateway's GET /v1/live (the brain router's live feed),
     *  shown in the "Thinking…" bubble until the finished reply replaces it. Each brain call is a
     *  numbered generation; only ones started after this message are shown. */
    private fun watchLive(waiting: TextView, stop: java.util.concurrent.atomic.AtomicBoolean, voice: LiveVoice?) {
        Thread {
            try {
                val (c0, b0) = http("GET", "/v1/live?seq=-1", null, null, 5_000)
                if (c0 != 200) return@Thread
                val s0 = JSONObject(String(b0)).getInt("seq")
                var seq = s0
                var len = 0
                var shown = ""
                while (!stop.get()) {
                    val (c, b) = try {
                        http("GET", "/v1/live?seq=$seq&len=$len", null, null, 25_000)
                    } catch (e: IOException) {
                        Thread.sleep(1000); continue
                    }
                    if (stop.get()) break
                    if (c != 200) { Thread.sleep(1000); continue }
                    val st = JSONObject(String(b))
                    val s = st.getInt("seq")
                    val text = st.optString("text", "")
                    if (s > s0 && text.isNotBlank() && text != shown) {
                        shown = text
                        voice?.feed(text)
                        ui.post {
                            if (!stop.get()) { waiting.text = plain(text); waiting.setTextColor(ink); scrollDown() }
                        }
                    }
                    seq = s
                    len = if (s > s0) text.length else 0
                }
            } catch (e: Exception) {
                // No live words then; the finished reply still arrives as before.
            }
        }.apply { isDaemon = true }.start()
    }

    private fun show(waiting: TextView, reply: String, meta: String, voice: LiveVoice? = null) {
        (waiting.parent as? View)?.let { transcript.removeView(it) }
        bubble(reply, mine = false, meta = meta)
        if (chatHidden) android.widget.Toast.makeText(this, reply.take(160), android.widget.Toast.LENGTH_LONG).show()
        setHoloState("idle")
        busy = false
        setBusy(false)
        checkServer()
        if (voiceOn && meta.isNotEmpty()) {
            // Already speaking the live words: queue the rest. Otherwise (left the app, no live
            // words) the old way, which waits for you to come back.
            if (voice != null && inFront && !voice.stopped) voice.feed(reply, final = true)
            else { voice?.stop(); speak(reply) }
        } else voice?.stop()
    }

    // ------------------------------------------------------------------ voice while she writes

    private var liveVoice: LiveVoice? = null

    /** Her voice sentence by sentence while she's still writing: each finished sentence goes to
     *  her server's voice at once (~0.1 s a word) and the next is made while one plays. Speaking
     *  only once the whole reply was finished left the voice 3-5 s behind the words on screen. */
    private inner class LiveVoice {
        @Volatile var stopped = false
        @Volatile private var finished = false
        private var said = 0
        private var text = ""
        private var n = 0
        private val pending = java.util.concurrent.atomic.AtomicInteger(0)
        private val maker = java.util.concurrent.Executors.newSingleThreadExecutor()
        private val ready = ArrayDeque<File>()   // made, waiting to play (UI thread only)
        private var mp: MediaPlayer? = null
        private val sentence = Regex("[\\s\\S]*?(?:[.!?\u2026]+[\"'\u201D\u2019)\\]]*(?=\\s)|\\n+)")

        private fun sayable(t: String): String {
            var x = t.replace(Regex("```[\\s\\S]*?```"), " I've put the code on screen. ")
            val open = x.indexOf("```")
            if (open >= 0) x = x.substring(0, open) + " I've put the code on screen. "
            return x.trimStart()
        }
        private fun clean(t: String) = t.replace(Regex("[*_#`>|\\[\\]]"), "").replace(Regex("\\s+"), " ").trim()

        /** Queue the complete sentences of [t] not queued yet; with [final], the rest too. */
        @Synchronized fun feed(t: String, final: Boolean = false) {
            if (stopped) return
            val x = sayable(t)
            if (!x.startsWith(text.substring(0, said))) said = 0   // a different text: from the top
            text = x
            var chunk = StringBuilder()
            var pos = said
            while (pos < x.length) {
                val m = sentence.find(x, pos) ?: break
                if (m.value.isEmpty() || m.range.first != pos) break
                chunk.append(m.value); pos = m.range.last + 1
                if (clean(chunk.toString()).length >= (if (n == 0) 12 else 40)) { say(chunk.toString()); chunk = StringBuilder(); said = pos }
            }
            if (final) {
                val left = x.substring(said)
                if (clean(left).isNotEmpty()) say(left)
                said = x.length; finished = true
                if (pending.get() == 0) ui.post { if (mp == null) playNext() }
            }
        }

        private fun say(chunk: String) {
            val t = clean(chunk).take(1500)
            if (t.isEmpty()) return
            n++
            pending.incrementAndGet()
            try {
                maker.execute {
                    var f: File? = null
                    if (!stopped) try {
                        val (code, bytes) = http("POST", "/v1/speech/synthesize", JSONObject().put("text", t).toString().toByteArray(), "application/json", 120_000)
                        if (code == 200) f = File(cacheDir, "live-${System.nanoTime()}.wav").apply { writeBytes(bytes) }
                    } catch (_: Exception) {}
                    ui.post {
                        pending.decrementAndGet()
                        if (f != null && !stopped) ready.addLast(f) else f?.delete()
                        if (mp == null) playNext()
                    }
                }
            } catch (_: java.util.concurrent.RejectedExecutionException) { pending.decrementAndGet() }
        }

        private fun playNext() {
            if (stopped) return
            val f = ready.removeFirstOrNull()
            if (f == null) {
                mp = null
                setHoloState(if (busy) "thinking" else "idle")
                if (finished && pending.get() == 0) { maker.shutdown(); if (liveVoice === this) liveVoice = null }
                return
            }
            try {
                mp = MediaPlayer().apply {
                    setDataSource(f.path)
                    setOnCompletionListener { it.release(); f.delete(); mp = null; playNext() }
                    prepare(); start()
                }
                setHoloState("speaking")
            } catch (_: Exception) { f.delete(); mp = null; playNext() }
        }

        fun stop() {
            stopped = true
            maker.shutdownNow()
            ui.post {
                mp?.let { try { it.stop() } catch (_: Exception) {}; it.release() }
                mp = null
                ready.forEach { it.delete() }; ready.clear()
            }
        }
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
            setHoloState("speaking")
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
        liveVoice?.stop(); liveVoice = null
        if (player != null && ::holo.isInitialized && !busy) setHoloState("idle")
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
            setHoloState("listening")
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
        micBtn.background = circle(glassFill, glassLine)
        setHoloState("idle")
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

    /** Frosted glass: a faint white fill with a fine light edge. */
    private fun glass(radiusDp: Float = 999f) = GradientDrawable().apply {
        setColor(glassFill)
        setStroke(dp(1), glassLine)
        cornerRadius = radiusDp * resources.displayMetrics.density
    }

    private fun sendCircle() = GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, intArrayOf(lilac, deep)).apply {
        shape = GradientDrawable.OVAL
        setStroke(dp(1), Color.parseColor("#4DFFFFFF"))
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
        background = glass()
        minHeight = 0; minimumHeight = 0; minWidth = 0; minimumWidth = 0
        setPadding(dp(12), dp(6), dp(12), dp(6))
        stateListAnimator = null
        setOnClickListener { onClick() }
    }

    private fun roundButton(label: String, onClick: () -> Unit) = Button(this).apply {
        text = label
        setTextColor(ink)
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 18f)
        background = circle(glassFill, glassLine)
        setPadding(0, 0, 0, 0)
        minHeight = 0; minimumHeight = 0; minWidth = 0; minimumWidth = 0
        stateListAnimator = null
        setOnClickListener { onClick() }
    }
}
