# Athena on your phone

Your phone reaches Athena through **Tailscale**, a private network between your own devices.
Nothing is opened to the internet: the address only works on a device signed in to your own
Tailscale account.

```mermaid
flowchart LR
  phone["Phone<br/>(Tailscale app + browser)"] -- "HTTPS, private to your tailnet" --> ts["tailscale serve<br/>on the NUC"]
  ts -- "adds who is asking" --> gw["athena_phone.py<br/>127.0.0.1:8090"]
  gw -- "4 calls, + server key" --> server["her server<br/>127.0.0.1:8000"]
  gw -- "Brain chip" --> router["router status<br/>127.0.0.1:11436"]
  server --> brain["PC brain (if on) or NUC brain"]
  server -- "PC actions, over the cable" --> hands["hands on the PC"]
```

## Setting it up (once)
1. On the NUC: `sudo bash ~/nuc-phone-setup.sh` (from PowerShell:
   `ssh -t athena@192.168.50.2 "sudo bash ~/nuc-phone-setup.sh"`). It installs Tailscale from
   its official repository, installs the `athena-phone` service, joins the NUC to your
   Tailscale as **athena** (open the sign-in link it prints), and turns on `tailscale serve`.
2. On the phone: install **Tailscale** from the app store, sign in with the same account.
3. Open `https://athena.<your tailnet>.ts.net/?via=phone`, then the browser menu →
   **Add to Home screen**. It opens like an app, with Athena's icon.
4. In the Tailscale admin page, turn off **key expiry** for the NUC, so it doesn't drop off the
   network after 180 days.

## The Android app

**Files Athena made** (app 1.2+): the **Files** button lists the Word, Excel and PowerPoint files she
made (Documents\Athena on the PC), and a reply that names one gets a **⬇ download** button. Tapping
one saves it to Downloads/Athena on the phone and opens it. The files stay on the PC: the gateway
fetches them from her hands (a signed look action: only .docx/.xlsx/.pptx in that one folder, at most
20 MB). If the PC is off, the app says so; the same files are in OneDrive.

**Leaving the app while she's thinking** (app 1.1+): each message carries an id, and the gateway keeps
her reply in memory for 30 minutes. If Android cuts the connection, the app fetches the reply when
it's back ("Picking up my reply…"). Nothing is written to disk; a gateway restart forgets them.
Her **voice** waits the same way (app 1.3+): audio that's ready while you're away plays when you
come back, and audio cut off by leaving is asked for again.
`android/` is a native Android app (not a web page): chat bubbles, voice in and out, the
status and Brain chips, Voice on/off and New chat, in her colours. The conversation is kept on the
phone between launches (last 60 messages; New chat clears it). It uses the same gateway and the
same five calls as the page, so the phone still never holds her key, and it only works while
the phone's Tailscale is on.

- **Build** (no downloads; uses the Android SDK, Gradle 8.7 and plugins already on the PC):
  put `sdk.dir=C:/Users/sempa/AppData/Local/Android/Sdk` and `athena.url=https://athena.<your tailnet>.ts.net`
  in `android/local.properties` (not in git), then from `android/`:
  `& "$env:USERPROFILE\.gradle\wrapper\dists\gradle-8.7-bin\<id>\gradle-8.7\bin\gradle.bat" --offline assembleDebug`.
  The app is `android/app/build/outputs/apk/debug/app-debug.apk`.
- **Install:** copy it to the NUC as `~/.openjarvis/app/Athena.apk`; the gateway then offers it
  at `https://athena.<your tailnet>.ts.net/Athena.apk` (same Tailscale + allow-list check as
  everything else). Open that on the phone, open the download, and allow "install unknown apps"
  for the browser when Android asks. (Tailscale's own file sending didn't get through to the
  phone on 1 Dec.)
- **Change the address:** long-press **ATHENA** at the top.
- **Updates** must be built on this PC: Android only accepts an update signed with the same
  key (this PC's `~/.android/debug.keystore`).

## What it can and can't do
- **Can:** chat, voice (the phone's mic works because the page is HTTPS), PC actions when the PC
  is on (the NUC reaches the PC's hands over the cable, with or without the PC app open), and
  the Brain chip. With the PC off, the NUC's 35b answers.
- **Can't:** anything else on her server. The gateway passes on only the four calls the
  interface makes (`/v1/info`, chat, speak, listen) and refuses all other paths.

## How it's protected
| Risk | What stops it |
|---|---|
| Someone on the internet finds the address | It isn't on the internet: `tailscale serve`, not Funnel. Only devices in your tailnet can connect. |
| Another account added to your tailnet later | The gateway only lets in logins listed in `~/.config/athena/phone.json` on the NUC. Others get "Not allowed". |
| The phone is stolen and the key copied from it | The phone never has the key. The gateway adds it on the NUC. |
| A lost phone | Lost-phone drill below; one click. |
| A program on the NUC itself | It could already read the key; the gateway listens on 127.0.0.1 only. |

Tailscale itself is the one outside service in the path. It sets up the encrypted connection
between your devices but can't read the traffic.

## Lost-phone drill
1. On any device: **login.tailscale.com/admin/machines** → the phone → **Remove**. The phone
   can't reach Athena from that moment.
2. Optional: also sign the lost phone out of your Google account as usual.
3. Practise it once: remove the phone, check that the Athena icon no longer loads, then sign in
   again on the phone to re-add it.

## Usage log
Every call through the gateway is logged on the NUC in `~/.openjarvis/logs/phone.log`: time,
which call, status and seconds; never message text. `bench/usage_baseline.py` uses it to count
which requests came from the phone.

## Removing it
`sudo bash ~/nuc-phone-setup.sh --remove` stops the service and turns off `tailscale serve`.
Tailscale stays installed (`sudo tailscale down` disconnects it).
