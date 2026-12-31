**[Установщик / Installer](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/download/v2.3.6/Zeppelin-PRO-2.3.6.tar.gz) · [SHA-256](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/download/v2.3.6/Zeppelin-PRO-2.3.6.tar.gz.sha256) · [Инструкция](https://github.com/IURIIBAD1/lg-webos-zeppelin/blob/v2.3.6/README.md) · [English guide](https://github.com/IURIIBAD1/lg-webos-zeppelin/blob/v2.3.6/README.en.md)**

## Что нового в 2.3.6

- Кинопоиск и VK Видео используют RTP по TCP с сетевыми часами. При отказе TCP служба возвращается на UDP. В остальных приложениях после подтверждённого отставания UDP служба пробует TCP до перехода ТВ в режим ожидания. Формат остаётся PCM 24 бит / 48 кГц, стерео.
- Устранена блокировка третьего восстановления за час. Между попытками проходит минимум три минуты. После двух попыток за полчаса или при неподтверждённом восстановлении интервал увеличивается до десяти минут. Каждый раз требуются свежие подтверждения задержки и проверка источника. Переподключение прерывает звук на несколько секунд.
- Изменение AV Sync или Bypass при том же оптическом выходе LG сохраняет соединение. Ручная поправка действует до завершения просмотра или перехода ТВ в ожидание. Если выбрать другой выход звука, управление остаётся у LG. После возврата на динамики ТВ нажмите «Подключить».
- В разделе **Сеть → Журнал подключений** показаны попытки восстановления и возврат счётчика в норму. Счётчик помогает выявить крупное отставание потока. Точность синхронизации речи с изображением он не измеряет.

Обновление с версий 2.2.0–2.3.5 доступно в разделе **Настройки → Проверить обновления**.

## New in 2.3.6

- Kinopoisk and VK Video use RTP over TCP with a network clock and UDP fallback. In other apps, a confirmed UDP delay prompts a TCP recovery attempt for the current viewing session. Audio stays stereo 24-bit / 48 kHz PCM.
- A third recovery in one hour is now possible. The minimum interval is three minutes, increasing to ten minutes after two attempts in half an hour or until recovery is confirmed. Each attempt requires fresh delay measurements and source checks. Reconnecting interrupts audio for a few seconds.
- Changing AV Sync or Bypass on the same optical output keeps the stream connected. Manual adjustments take precedence during the session. Selecting another output still releases control to LG. After returning to TV Speaker, select Connect.
- **Network → Connection history** includes recovery attempts and normal position readings after a restart. The receiver position helps detect large delays but cannot measure lip sync.

To update from 2.2.0 through 2.3.5, select **Settings → Check for updates**.
