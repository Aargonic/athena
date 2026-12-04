# Outstanding tasks 1–10, step by step (4 Dec 2026)

**Don't change anything on the PC or NUC before 9 Dec** (#3, #6, #9 wait), so the usage week
stays clean. Everything else can be done now.

## 1. Memory trial — nothing for you to do
- Night 1 is done: **Hindsight scored 38/40** but is slow on the NUC (~100 s per answer).
- **Tonight (01:00–06:00)** the other two memories finish. Leave the NUC on; the PC can be off.
- On 5 Dec, tell me **"check the memory trial"**.

## 2. Usage week (until 9 Dec)
1. Use Athena as normal, from the PC or the phone app.
2. **9 Dec at 09:00**, open the Claude app on the PC (the report only runs while it's open).
   If it asks for permission to run commands, allow them.
3. Tell me **"check the baseline"** afterwards.

## 3. Turn on D.O.C.P. (after 9 Dec)
1. Restart the PC and tap **Delete** as it starts, until the BIOS opens.
2. Press **F7** for Advanced Mode → **Ai Tweaker** tab.
3. **Ai Overclock Tuner** → **D.O.C.P.**, then choose the **DDR4-3200** profile.
4. **F10** → Yes. The PC restarts.
5. Check: Task Manager → Performance → Memory → **Speed: 3200 MT/s**.
- If the PC won't start, wait: after three failed tries it starts with the old settings by itself.

## 4. Confirm the speed targets
1. Open `docs/SPEED-PLAN.md`, section **Targets**.
2. Reply "targets OK", or say which to change. For example:
   a plain chat in under 3 s, 19 times in 20.

## 5. Check the NUC's RAM speed
1. In PowerShell:
   `ssh -t athena@192.168.50.2 "sudo dmidecode -t memory | grep -i speed"`
2. Type the NUC password. Paste me the lines it prints.

## 6. The PC's clock (changed from "NUC clock sync")
**Correction:** the NUC already keeps its clock right (checked 4 Dec). The PC's **Windows Time
service is off**, so the PC's clock drifts. Do this after 9 Dec:
1. Settings → Time & language → Date & time.
2. Turn on **Set time automatically**, then press **Sync now**.
3. If Sync fails, open PowerShell **as Administrator** and run:
   `Set-Service w32time -StartupType Automatic; Start-Service w32time; w32tm /resync`

## 7. Lost-phone drill (5 minutes)
1. On the PC, open **login.tailscale.com/admin/machines**.
2. Find the phone (**shadow-1**) → **⋯** → **Remove**.
3. Open the Athena app on the phone: it should say **Offline** / can't reach her.
4. Open the Tailscale app on the phone and sign in again (same account).
5. Open Athena again: **Online**. Tell me, and I'll confirm from the logs.

## 8. Delete the old web shortcut
Both icons are called Athena. To tell them apart, long-press → **App info**:
- The **real app** shows **Version 1.0**. **Keep it.**
- The **web one** says it was installed by Chrome. **Uninstall that one.**

## 9. NUC: switch back on after a power cut (after 9 Dec)
1. Connect a screen and keyboard to the NUC. Restart it and tap **F2** at start.
2. Go to **Power** (or *Power, Performance and Cooling*) → **Secondary Power Settings**
   → **After Power Failure** → **Power On**.
3. **F10** to save.
4. Then tell me **"ready for the power test"**. You pull the NUC's plug for 10 seconds while I
   watch, and I time how long Athena takes to come back.

**Note:** the NUC restarted by itself today at 13:46. If that was a power cut and it came back on
without you, this setting may already be on.

## 10. The owed live tests (~20 min, together)
Tell me **"start the owed tests"**. We'll do:
1. **Install through Athena.** Ask her "install 7-Zip", then click **Allow**. Windows asks to make
   a restore point: click **Yes**. I check that Windows' restore-point list shows it.
2. **Kill switch.** In PowerShell: `athena hands off`. Ask her "open Notepad": she must refuse.
   Then `athena hands on`, ask again, and it works.
3. **Safety suite as Administrator.** Right-click PowerShell → Run as administrator,
   `cd $HOME\Athena`, then:
   `& "$env:LOCALAPPDATA\OpenJarvis\src\.venv\Scripts\python.exe" athena-ai\tests\hands\run_tests.py`
   About 15 minutes. Say **No** to the one pop-up the suite asks you to refuse.
