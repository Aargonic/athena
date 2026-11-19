# ActivityWatch: what you actually do, logged locally for 7 days

ActivityWatch is free and open source. It records which app and window are active and when
you're away from the PC. **Everything stays on this PC**, in a local database served at
http://localhost:5600. Nothing is uploaded. Athena uses it later for the capability spec
(how you really spend PC time) and, in step 3, to know when you're gaming or busy.

## Install (5 minutes)
1. In PowerShell (normal, not admin):
   ```powershell
   winget install --id ActivityWatch.ActivityWatch -e
   ```
2. Start **ActivityWatch** from the Start menu. An owl icon appears in the tray. In the tray
   menu, tick **"Start on login"** if offered (otherwise: Settings > Startup apps > ActivityWatch: On).
3. Open http://localhost:5600 after a few minutes: you should see **"window"** and **"afk"**
   (away-from-keyboard) data on the Activity page.

## Privacy settings (recommended before the week starts)
Window **titles** can contain private things (document names, chat names, web page titles).
- **Option A, titles kept** (better spec, still local): do nothing.
- **Option B, apps only:** in the web UI, open **Settings** and add a rule or category for
  anything you want masked. Or edit the watcher's config so titles matching a pattern are
  skipped:
  `%LOCALAPPDATA%\activitywatch\activitywatch\aw-watcher-window\aw-watcher-window.toml`
  → `exclude_title = true` (records the app name only). Restart ActivityWatch afterwards.

Pause it any time from the tray icon. Data stays in
`%LOCALAPPDATA%\activitywatch\activitywatch\aw-server\` and can be deleted from the web UI.

## What gets read after the week
Only aggregates: time per app, per hour of day and per day; gaming and full-screen
stretches; how long you're away. The raw window titles are never sent to cloud AIs. The
analysis runs locally against `http://localhost:5600/api/0/buckets/`.
