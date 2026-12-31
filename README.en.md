# Zeppelin PRO 2.3.7 for LG webOS

[Русский](README.md) · **English** · [Download 2.3.7](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/tag/v2.3.7)

![Preview with simulated values](docs/home-en.png)

Play audio from LG TV apps on a **Bowers & Wilkins Zeppelin Pro Edition** over your home network. Use the LG remote to control volume. The TV app lets you connect the speaker, toggle automatic startup and inspect network statistics.

**Version 2.3.7 · Stereo PCM · 24-bit / 48 kHz · RTP L24**

This independent, experimental project runs a background service as root. It requires a compatible TV with Homebrew and root SSH access already configured. Review the code and check your hardware before installing. The app remembers your language choice. By default it uses Russian for Russian TV locales and English otherwise. This project is unaffiliated with LG and Bowers & Wilkins.

## Compatibility

| Component | Tested configuration |
|---|---|
| TV | LG OLED77C5RLA, webOS 26, firmware 43.21.77 |
| Speaker | Zeppelin Pro Edition, firmware 1.12.1.1 |
| Network | TV on Ethernet and speaker on 5 GHz Wi-Fi, both on the same trusted LAN |
| TV apps | YouTube, Kinopoisk and VK Video |
| Capture | ALSA `hw:0,13`, S32_LE, 48 kHz, stereo |

Other models, firmware versions, apps and HDMI inputs remain unverified. Device numbers can refer to different audio sources on other TVs. Confirm that `hw:0,13` captures the correct stereo signal before using this package.

Automatic reconnection and volume control worked on the tested system. VK Video sometimes drifted out of sync, including on the built-in speakers. End-to-end sync within 50 ms has not been verified. Simultaneous playback through the TV speakers and Zeppelin is unsupported.

## Install from Windows

1. Connect the TV and speaker to the same trusted IPv4 LAN. Allow local UPnP discovery. Audio is unencrypted. Keep ports private.
2. On the TV, select **TV Speaker** as the sound output. Pause playback and disconnect other sources such as AirPlay from the Zeppelin. Set the speaker volume to a comfortable level.
3. Save the [2.3.7 installer](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/download/v2.3.7/Zeppelin-PRO-2.3.7.tar.gz) and its [SHA-256 file](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/download/v2.3.7/Zeppelin-PRO-2.3.7.tar.gz.sha256) in the same folder. Leave the installer archive compressed.
4. Open PowerShell in that folder. You need OpenSSH with `ssh` and `scp -O`. Run the following block and enter the TV address when prompted. Verify the TV's SSH host key on first connection. The installer does not need your Wi-Fi password.

```powershell
$tv = [ipaddress]::Parse((Read-Host 'LG TV IPv4')).IPAddressToString
if ($tv -notmatch '^[0-9.]+$') { throw 'Enter the TV IPv4 address' }
ssh "root@$tv" 'id -u && test -f /var/lib/webosbrew/startup.sh && test -d /var/lib/webosbrew/init.d && test -d /proc/asound/card0/pcm13c && /usr/bin/python3 -V && command -v arecord && command -v luna-send && command -v luna-send-pub && command -v nohup && command -v tar && command -v mktemp && echo READY'
```

Only continue if you see user ID `0`, Python 3.9 or newer and `READY`. Homebrew startup hooks and the webOS app installation service must work. Back up any existing installation. Installing interrupts an active Zeppelin stream.

5. Run the entire block below in the same PowerShell window. It checks the archive before transferring it to the TV.

```powershell
$file = 'Zeppelin-PRO-2.3.7.tar.gz'
$expected = ((Get-Content -LiteralPath "$file.sha256" -Raw -ErrorAction Stop) -split '\s+')[0]
if ($expected -notmatch '^[0-9a-f]{64}$' -or (Get-FileHash -LiteralPath $file -Algorithm SHA256 -ErrorAction Stop).Hash -ne $expected) { throw 'SHA-256 mismatch' }
$stage = (ssh "root@$tv" 'umask 077; mktemp -d /tmp/zeppelin.XXXXXX') | Select-Object -Last 1
if ($LASTEXITCODE -ne 0 -or $stage -notmatch '^/tmp/zeppelin\.[a-zA-Z0-9]{6}$') { throw 'Cannot create temporary folder' }
scp -O "./$file" "root@${tv}:$stage/"
if ($LASTEXITCODE -ne 0) { throw 'Transfer failed' }
ssh "root@$tv" "cd $stage && tar -xzf $file && sh install.sh"
if ($LASTEXITCODE -ne 0) { throw 'Installation failed. Check the TV audio output.' }
```

Wait for `APP VERIFIED 2.3.7`. The installer verifies the payload and builds a private IPK. Installing without IP addresses clears the speaker selection, including when upgrading from 2.0.0, 2.1.0 or 2.1.1.

6. Open **Home → Zeppelin PRO → Choose speaker**. Select the room with the LG remote. Play a video and listen for audio on Zeppelin.

## New in 2.3.7

A brief pause in packet transmission could disable delay checks for the rest of a session. The monitor now checks the last 5–6 seconds of packet timing and still compares the speaker position with elapsed time since the stream began.

The monitor skips checks during silence, immediately after a stall and while packet timing is unstable. Reconnecting still requires two confirmations of substantial lag. Speaker position cannot measure lip sync on the TV screen. Stereo 24-bit / 48 kHz PCM and volume settings are unchanged.

On versions 2.2.0–2.3.6, open **Settings → Check for updates**. Installation interrupts audio for a few seconds.

## New in 2.3.6

- Kinopoisk and VK Video use RTP over TCP with a network clock and UDP fallback. In other apps, a confirmed UDP delay prompts a TCP recovery attempt for the current viewing session. Audio stays stereo 24-bit / 48 kHz PCM.
- A third recovery in one hour is now possible. The minimum interval is three minutes, increasing to ten minutes after two attempts in half an hour or until recovery is confirmed. Each attempt requires fresh delay measurements and source checks. Reconnecting interrupts audio for a few seconds.
- Changing AV Sync or Bypass on the same optical output keeps the stream connected. Manual adjustments take precedence during the session. Selecting another output still releases control to LG. After returning to TV Speaker, select Connect.
- **Network → Connection history** includes recovery attempts and normal position readings after a restart. The receiver position helps detect large delays but cannot measure lip sync.

To update from 2.2.0 through 2.3.5, select **Settings → Check for updates**.

## New in 2.3.5

Fixes a blocked automatic connection when Zeppelin's UPnP transport remains paused after its player stops. Version 2.3.4 could keep checking the previous TV session indefinitely.

The service checks twice about five seconds apart and verifies the state again just before starting. Recovery requires a stopped player, inactive inputs and either a verified previous TV stream or an empty address. A foreign track or an incomplete input check defers recovery. The attempt appears under **Network → Connection history**.

From versions 2.2.0 through 2.3.4, select **Settings → Check for updates** and confirm installation. Audio pauses briefly.

## New in 2.3.4

- The app distinguishes a starting or unconfirmed player from an active source. When Zeppelin reports the active input, its name appears on the home screen.
- After an interruption, automatic cleanup requires a match with the fingerprint of the last TV stream, two checks about five seconds apart and a final input and address check. The service leaves unidentified streams alone.
- **Network → Connection history** shows the last 20 events with local timestamps. The TV stores no audio, stream addresses or device names in the log. It keeps a fingerprint of the last stream separately.

From versions 2.2.0 through 2.3.3, select **Settings → Check for updates** and confirm installation. Audio pauses briefly. Recovery can only identify sessions created with 2.3.4 or later.

![Zeppelin PRO 2.3.4](docs/events-en.png)

## New in 2.3.3

The app monitors the speaker’s UPnP playback position. If the speaker falls persistently behind, the service reconnects its own stream. Audio pauses for several seconds during recovery. No microphone is used. This feature cannot measure lip sync or correct timing in the original video.

After a 12-second warmup, the service normally checks position every 12 seconds while audio is present. Recovery requires two consistent groups of three second transitions with a four-second pause between groups. The 1.2-second threshold applies to the counter difference. Slow responses, pauses, a different source or inconclusive readings do not trigger recovery.

Versions 2.3.3 through 2.3.5 limited recovery to two attempts per hour. Version 2.3.6 replaces this limit with spaced retries and fresh measurements.

From versions 2.2.0 through 2.3.2, open **Settings → Check for updates** and confirm installation. Pairing and autostart are preserved.

## New in 2.3.2

Fixed a recurring LG volume symbol after a TV restart. When connecting to the speaker, the app identifies both Magic Remote inputs by their system names and validates the devices. The remote and Bluetooth devices can register in a different order each time the TV starts.

If the inputs are missing, the app retries after 1, 2 and 4 seconds. LG keeps control if the inputs cannot be identified uniquely. The audio path and volume bar position are unchanged.

Hiding is limited to the tested Magic Remote configuration on OLED77C5RLA with firmware 43.21.77. The service temporarily takes exclusive access to one remote input and forwards other keys and pointer events through a second compatible LG input without logging them. Simultaneous use of a second remote is untested. Stopping playback, losing contact or a service timeout returns control to LG automatically. The LG icon may appear during reconnection. Other models, firmware versions or incompatible inputs keep normal LG handling.

## New in 2.3.1

The volume control now goes past 28. Both the remote and the app use the speaker’s native 0–50 scale. Previously, the UPnP command for 29 could leave the speaker at 28.

On compatible TVs the LG symbol is hidden automatically while streaming. The settings switch has been removed. The large Zeppelin bar now sits on the right in the LG indicator area. Waiting for the speaker no longer blocks remote handling.

## New in 2.2.1

Use VOL− or VOL+ to see the speaker level from 0 to 50. A transparent side panel updates the number and bar in place and disappears about two seconds after the last change. LG speaker volume is unchanged.

**From 2.2.0**, use **Zeppelin PRO → Settings → Check for updates**, select **Review update**, then **Install**. Audio pauses briefly. The on-TV update keeps pairing and autostart. The signed package installs a companion web app, `local.zeppelin.volume`, without a launcher tile. If webOS rejects the launch, the app falls back to a notification.

Initial installation and upgrades from 2.1.1 or earlier require a computer, a compatible TV with Homebrew and root SSH access. The service runs as root. Back up your installation and follow the guide linked above.

## New in 2.2.0

- **Zeppelin PRO checks GitHub at startup and every six hours** while the TV is active. Open the app and choose **Install** to accept the next signed release. **Later** is selected by default. You can reopen the offer in Settings.
- The TV checks the SHA-256 digest and digital signature and backs up the current installation before applying the update. Playback pauses briefly. Leave the TV on until installation finishes.

**First upgrade from 2.1.1 or earlier** requires a computer. Back up your existing installation, download the archive and SHA-256 file, and follow the English guide. A compatible LG TV with Homebrew and root SSH access is required. The service runs as root. Subsequent on-TV updates require OpenSSL with ECDSA support.

## New in 2.1.1

Open **Settings → Check for updates**. Green means you have the latest version. Orange shows the available version. Red means the check failed. Try again in a minute. If the installed version is newer than the public release, the app says so.

## New in 2.1.0

- **Settings → Find speaker** discovers up to six compatible devices over Ethernet or Wi-Fi. Disconnect first to change speakers. The paired UPnP ID lets the sender recognize the same unit after a DHCP address change. If multicast is blocked, the alternative command on the TV is `sh install.sh TV_IP SPEAKER_IP` with actual private addresses. Manual mode uses fixed addresses.
- The home screen shows the active video app reported by LG, network name, band and signal level. Unavailable data displays as a dash. The panel polls the speaker roughly every eight seconds.
- **Network** shows current session values and a rolling hour of in-memory samples. Each bar covers one minute. Grey means missing data, teal indicates no observed loss, amber indicates sender gaps over 12 ms and red marks an increase in reported loss, a capture overrun or an observed transition to retry. These events cannot establish audible interruptions. Panel restart clears the history.
- **Settings → Check for updates** also supports an on-demand check once a minute.

## Controls

Open **Settings** at the top right. Under **App language**, select **Same as TV**, **Русский** or **English** with the remote or pointer. Changes take effect immediately and leave the TV language untouched.

![App language selector](docs/language-en.png)

| TV control | What it does |
|---|---|
| Подключить | Connect the speaker |
| Подключено | Disconnect and restore the previous LG audio output |
| VOL− / VOL+ | Adjust the speaker volume with a compatible LG remote |
| Speaker icon beside + | Mute or unmute |
| Автозапуск | Toggle automatic startup. It defaults to on. Switching it off leaves the current session running |
| Сеть | Show receiver reports, jitter, packet loss and capture health |

## How audio reaches the speaker

The service saves the LG sound settings and selects the optical output profile. It turns Bypass off and applies AV sync compensation. No optical cable is required. The values `-100` and `-45` are LG settings. They do not measure lip-sync error in milliseconds.

The sender reads stereo PCM through `arecord` and packs the top 24 bits of each 32-bit sample in network byte order. The lowest eight bits were zero on the tested TV. Source content and TV processing determine effective bit depth. Each RTP packet carries 4 ms of audio for a payload rate of 2.304 Mbit/s.

UPnP starts playback. Kinopoisk and VK Video use interleaved TCP with UDP fallback. Other apps start with RTP over UDP. The sender requests traffic priority on its own socket. The software leaves router settings and factory speaker DSP unchanged.

The control service listens on `127.0.0.1:18764`. Each installation gets a local token. Keep the generated IPK, installed service directory, backups and raw logs private.

## Troubleshooting and restoring TV audio

For silence, check the TV output, speaker volume, network address and competing sources. If someone changed the TV output, select **TV Speaker** and reconnect. For dropouts, check how recently the speaker sent a report. On one 5 GHz YouTube session the TV sent 710,301 packets in 47 minutes and the latest receiver report showed zero lost. Results vary with network load. [Measurements in Russian](docs/measurements.md).

To check status, run this in the same PowerShell window.

```powershell
ssh "root@$tv" 'python3 -B /var/lib/webosbrew/zeppelin-pcm24/manager.py status'
```

To stop streaming, disable automatic connection and request restoration of the previous audio settings, run the following command.

```powershell
ssh "root@$tv" 'python3 -B /var/lib/webosbrew/zeppelin-pcm24/manager.py disable'
```

Look for `STOPPED RESTORED` and check the LG output. If restoration is pending, keep `restore.json` and try again when the TV is fully awake. Use **Подключить** to reconnect.

Removing the tile leaves the service installed. Disabling playback retains the app, local panel and Homebrew hooks. On first installation the installer creates `/var/lib/webosbrew/zeppelin-pro-backup-before-2.3.7` for prior files. Its hooks are `65-zeppelin-pcm24` and `66-zeppelin-panel` under `/var/lib/webosbrew/init.d/`. Firmware and system libraries stay in place.

## Offline checks

Run these commands from a source checkout with Python 3.9 or newer. No TV, speaker or internet access is required.

```sh
python3 -B tests/test_features.py
python3 -B tests/selftest.py
python3 -B tests/test_autostart.py
python3 -B tests/test_package.py
python3 -B tools/build_release.py
```

The UI test uses Node.js, Playwright and Edge. Run `node tests/ui.cjs` to simulate remote control input. The preview images use sample data.

To build the installer from source, run `python3 -B tools/build_release.py` from the project root. The archive and checksum appear in `dist`.

[Release signing](docs/signing.md)
