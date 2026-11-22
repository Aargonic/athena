# Faults that need your hands

`run_faults.py` injects the software faults by itself. These four need you. For each one:
1. Start the probe in a PowerShell window on the PC, from `C:\Users\sempa\Athena`.
2. Do the fault.
3. Undo it after the time given.
4. Leave the probe running until it shows `ok` again.

The probe prints a line every few seconds, with the exact message the app would show you.

```powershell
& "$env:LOCALAPPDATA\OpenJarvis\src\.venv\Scripts\python.exe" athena-ai\tests\faults\run_faults.py --app-link --watch 600 | Tee-Object athena-ai\tests\faults\results\manual-<name>.log
```

| Fault | What to do | Undo after | Target |
|---|---|---|---|
| **cable** | Unplug the network cable between the PC and the NUC | 60 s: plug it back in | back within 2 min of plugging in; a clear message meanwhile |
| **nuc_power** | First set the NUC's BIOS to *After Power Failure → Power On* (also owed in step A). Then pull the NUC's power plug | 30 s: plug it back in | back within 2 min of the NUC finishing booting |
| **wifi** | From the PC: `ssh -t athena@192.168.50.2 "sudo systemd-run --unit=athena-wifi-test sh -c 'ip link set wlo1 down; sleep 120; ip link set wlo1 up'"` (Athena's internet: web search, cloud AIs). It switches the Wi-Fi back on by itself after 120 s, even if the window is closed | by itself | chat keeps working (local); web-dependent tools say so plainly |
| **game** | Start a game (e.g. Aniimo) while the probe runs, play 5 minutes | quit the game | replies keep coming, or a clear "slower brain" message |

The Wi-Fi interface name may differ: check with `ip -br link` on the NUC.

Tell me when you've done one; I read the log and add it to `docs/STEP-E.md`.
