**[Установщик / Installer](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/download/v2.3.7/Zeppelin-PRO-2.3.7.tar.gz) · [SHA-256](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/download/v2.3.7/Zeppelin-PRO-2.3.7.tar.gz.sha256) · [Инструкция](https://github.com/IURIIBAD1/lg-webos-zeppelin/blob/v2.3.7/README.md) · [English guide](https://github.com/IURIIBAD1/lg-webos-zeppelin/blob/v2.3.7/README.en.md)**

## Что нового в 2.3.7

После короткого сбоя отправки проверка задержки могла оставаться недоступной до конца просмотра. Теперь служба оценивает темп передачи за последние 5–6 секунд. Позицию колонки она по-прежнему сравнивает со временем от начала сеанса.

Во время тишины, сразу после сбоя и при нестабильном потоке служба пропускает проверку. Для переподключения нужны два подтверждения крупного отставания. Счётчик колонки не измеряет синхронность речи с изображением. Формат стерео PCM 24 бит / 48 кГц и настройки громкости сохранены.

Для версий 2.2.0–2.3.6 откройте **Настройки → Проверить обновления**. При установке звук прервётся на несколько секунд.

## New in 2.3.7

A brief pause in packet transmission could disable delay checks for the rest of a session. The monitor now checks the last 5–6 seconds of packet timing and still compares the speaker position with elapsed time since the stream began.

The monitor skips checks during silence, immediately after a stall and while packet timing is unstable. Reconnecting still requires two confirmations of substantial lag. Speaker position cannot measure lip sync on the TV screen. Stereo 24-bit / 48 kHz PCM and volume settings are unchanged.

On versions 2.2.0–2.3.6, open **Settings → Check for updates**. Installation interrupts audio for a few seconds.
