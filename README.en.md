# Zeppelin PRO for LG webOS

[Русский](README.md) · **English** · [Release v2.0.0](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/tag/v2.0.0)

![Zeppelin PRO v2.0.0 for LG webOS, 24-bit PCM at 48 kHz](docs/cover-v2.png)

Play audio from LG TV apps on a **Bowers & Wilkins Zeppelin Pro Edition** over your home network. Use the LG remote to control volume. The TV app lets you connect the speaker, toggle automatic startup and inspect network statistics.

**Version 2.0.0 · Stereo PCM · 24-bit / 48 kHz · RTP L24**

This independent, experimental project runs a background service as root. It requires a compatible TV with Homebrew and root SSH access already configured. Review the code and check your hardware before installing. The app interface is in Russian. The controls are translated below. This project is unaffiliated with LG and Bowers & Wilkins.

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

1. Give the TV and speaker distinct private IPv4 addresses that remain stable. DHCP reservations work well. Check that the devices can reach each other. Keep this on a trusted network. Audio travels unencrypted. Do not forward ports from the internet.
2. On the TV, select **TV Speaker** as the sound output. Pause playback and disconnect other sources such as AirPlay from the Zeppelin. Set the speaker volume to a comfortable level.
3. Save [Zeppelin-PRO-2.0.0.tar.gz](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/download/v2.0.0/Zeppelin-PRO-2.0.0.tar.gz) and [its SHA-256 file](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/download/v2.0.0/Zeppelin-PRO-2.0.0.tar.gz.sha256) in the same folder. Keep the original filenames and **leave the archive compressed**. The GitHub Source code downloads are for developers.
4. Open PowerShell in that folder. You need OpenSSH with `ssh` and `scp -O`. Run the following block and enter both addresses when prompted. Verify the TV's SSH host key on first connection. The installer does not need your Wi-Fi password.

```powershell
$tv = [ipaddress]::Parse((Read-Host 'LG TV IPv4')).IPAddressToString
$speaker = [ipaddress]::Parse((Read-Host 'Zeppelin IPv4')).IPAddressToString
if ($tv -notmatch '^[0-9.]+$' -or $speaker -notmatch '^[0-9.]+$' -or $tv -eq $speaker) { throw 'Enter two different IPv4 addresses' }
ssh "root@$tv" 'id -u && test -f /var/lib/webosbrew/startup.sh && test -d /var/lib/webosbrew/init.d && test -d /proc/asound/card0/pcm13c && /usr/bin/python3 -V && command -v arecord && command -v luna-send && command -v luna-send-pub && command -v nohup && command -v tar && command -v mktemp && echo READY'
```

Only continue if you see user ID `0`, Python 3.9 or newer and `READY`. Homebrew startup hooks and the webOS app installation service must work. Back up any existing installation. Installing interrupts an active Zeppelin stream.

5. Run the entire block below in the same PowerShell window. It checks the archive before transferring it to the TV.

```powershell
$file = 'Zeppelin-PRO-2.0.0.tar.gz'
$expected = ((Get-Content -LiteralPath "$file.sha256" -Raw -ErrorAction Stop) -split '\s+')[0]
if ($expected -notmatch '^[0-9a-f]{64}$' -or (Get-FileHash -LiteralPath $file -Algorithm SHA256 -ErrorAction Stop).Hash -ne $expected) { throw 'SHA-256 mismatch' }
$stage = (ssh "root@$tv" 'umask 077; mktemp -d /tmp/zeppelin.XXXXXX') | Select-Object -Last 1
if ($LASTEXITCODE -ne 0 -or $stage -notmatch '^/tmp/zeppelin\.[a-zA-Z0-9]{6}$') { throw 'Cannot create temporary folder' }
scp -O "./$file" "root@${tv}:$stage/"
if ($LASTEXITCODE -ne 0) { throw 'Transfer failed' }
ssh "root@$tv" "cd $stage && tar -xzf $file && sh install.sh $tv $speaker"
if ($LASTEXITCODE -ne 0) { throw 'Installation failed. Check the TV audio output.' }
```

Wait for `APP VERIFIED 2.0.0`. The TV checks the installation files against `SHA256SUMS`, validates the local TV address, stores both addresses in `devices.json` and builds a device-specific IPK. Download both files from the trusted release page. Matching checksums help detect corruption.

6. Open **Home → Zeppelin PRO**, then start a video. Listen for audio from the Zeppelin. A connected status or increasing packet count alone cannot confirm audible playback.

## Controls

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

UPnP starts playback. The default transport is RTP over UDP. VK Video can use interleaved TCP with fallback to UDP. The sender requests traffic priority on its own socket. The software leaves router settings and factory speaker DSP unchanged.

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

Removing the tile leaves the service installed. Disabling playback retains the app, local panel and Homebrew hooks. On first installation the installer creates `/var/lib/webosbrew/zeppelin-pro-backup-v1` for prior files. Its hooks are `65-zeppelin-pcm24` and `66-zeppelin-panel` under `/var/lib/webosbrew/init.d/`. Firmware and system libraries stay in place.

## Offline checks

Run these commands from a source checkout with Python 3.9 or newer. No TV, speaker or internet access is required.

```sh
python3 -B tests/selftest.py
python3 -B tests/test_autostart.py
python3 -B tests/test_package.py
python3 -B tools/build_release.py
```

The public package adds configurable addresses and enables the tested network profiles during installation. Packaging has been tested with simulated devices. Installation from the public archive on a clean TV is still unverified.
