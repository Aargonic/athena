# Athena on the NUC (Ubuntu Server)

The NUC becomes Athena's always-on home. She starts by herself when it powers
on, keeps her brain loaded, and uses your gaming PC's faster brain over a
direct cable whenever the PC is on ("power mode"). You talk to her from the PC
(and later your phone); the NUC needs no screen after setup.

Total time: about 1–2 hours, mostly downloads. You need the NUC, a monitor and
keyboard for the install, an Ethernet cable, and your 8 GB+ USB stick.

---

## Part 1: on the gaming PC (before touching the NUC)

1. **Prepare the PC's end of the cable.** Open PowerShell **as Administrator**
   in the `athena-ai` folder and run:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\cable-setup.ps1 -Role PC
   ```
   This works before the cable is plugged in. A warning about the network
   type is normal for now.
2. **Download Ubuntu Server 26.04 LTS** from <https://ubuntu.com/download/server>
   (about 3 GB, the `.iso` file).
3. **Make the USB stick** with Rufus (free, <https://rufus.ie>): pick the USB
   stick, pick the Ubuntu `.iso`, leave the defaults, click **Start**. This
   erases the USB stick.

## Part 2: install Ubuntu on the NUC

For the install, plug the NUC's Ethernet into your **router** (not the PC), so
it has internet. Connect a monitor and keyboard.

1. **BIOS settings first.** Switch the NUC on and press **F2**:
   - Set **After Power Failure** to **Power On**, so Athena comes back by
     herself after load shedding or a power cut.
   - Save and exit (F10).
2. **Boot from the USB stick:** power on and tap **F10** for the boot menu,
   then pick the USB stick. Choose **Try or Install Ubuntu Server**.
3. Go through the installer:

   | Screen | What to choose |
   |---|---|
   | Language / keyboard | English, your keyboard layout |
   | Type of install | **Ubuntu Server** (not minimized) |
   | Network | The wired connection gets an address by itself. **Write it down** (e.g. `192.168.1.50`). Skip Wi-Fi; the setup script does it. |
   | Proxy / mirror | Leave as they are |
   | Storage | **Use an entire disk**. This erases Windows on the NUC. Confirm. |
   | Profile | Your name; server name **`athena`**; username **`athena`**; a password you'll remember |
   | Ubuntu Pro | Skip for now |
   | SSH | **Tick "Install OpenSSH server"** (important) |
   | Featured snaps | Pick none |

4. When it says **Reboot now**, remove the USB stick when asked. Log in once
   with `athena` and your password to check it works. You can leave it at the
   login screen.

## Part 3: send Athena to the NUC (from the PC)

In a normal PowerShell window in the `athena-ai` folder, using the address
you wrote down:

```powershell
powershell -ExecutionPolicy Bypass -File .\deploy-to-nuc.ps1 -Address 192.168.1.50
```

It copies Athena over, brings your profile, memories and free API keys, then
runs the setup on the NUC. Along the way it asks for:
- the **NUC password** (for SSH once, then for `sudo`),
- your **Wi-Fi name and password** (the NUC's internet once its Ethernet goes
  to the PC).

It installs OpenJarvis, Ollama, Claude Code and the brain. With 16 GB of RAM
that's `qwen3.5:9b`; with 32 GB or more it picks `qwen3.5:35b-a3b`. Then it
sets up the background services and the firewall.

At the end it switches the NUC's Ethernet to the direct-cable address, and the
PowerShell session drops. That's expected.

## Part 4: move the cable and finish

1. Move the NUC's Ethernet cable **from the router to the gaming PC**.
2. Connect from the PC:
   ```powershell
   ssh athena@192.168.50.2
   ```
3. Sign in to Claude on the NUC once: run `claude`, type `/login`, open the
   link it shows **on your PC**, sign in, paste the code back, then `/exit`.
4. Check everything:
   ```bash
   athena services    # ollama, athena-router, athena-preload should be active
   athena power       # power mode on? (needs the PC on with Ollama running)
   athena check       # her AI team
   athena             # chat
   ```

## Every day

From the PC, `athena nuc` opens a chat with the NUC's Athena. The NUC runs
quietly on its own; you never need to sit at it.

## After the RAM upgrade

Install the 2 × 32 GB sticks (both slots, remove the old 16 GB), let it boot,
then from the PC run:
```powershell
powershell -ExecutionPolicy Bypass -File .\deploy-to-nuc.ps1
```
It detects the new RAM and switches the NUC to `qwen3.5:35b-a3b`. Your
memories and settings stay.

## If something goes wrong

- **Can't SSH after moving the cable:** check the PC side with `cable-setup.ps1
  -Role PC` (as Administrator) again now that the cable is connected.
- **No internet on the NUC:** the Wi-Fi name or password was wrong. Plug the
  NUC's Ethernet back into the router and run the deploy again with
  `-Address` set to its router address.
- **Locked out:** plug a monitor and keyboard into the NUC and log in directly;
  the firewall only blocks network access.
