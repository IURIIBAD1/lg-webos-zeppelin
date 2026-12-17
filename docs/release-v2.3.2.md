![Zeppelin PRO 2.3.2 on LG webOS · Sample data](https://raw.githubusercontent.com/IURIIBAD1/lg-webos-zeppelin/v2.3.2/docs/language-en.png)

**[Installer / Установщик](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/download/v2.3.2/Zeppelin-PRO-2.3.2.tar.gz) · [SHA-256](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/download/v2.3.2/Zeppelin-PRO-2.3.2.tar.gz.sha256) · [Инструкция на русском](https://github.com/IURIIBAD1/lg-webos-zeppelin/blob/v2.3.2/README.md) · [English guide](https://github.com/IURIIBAD1/lg-webos-zeppelin/blob/v2.3.2/README.en.md)**

## Что нового в 2.3.2

Исправлено повторное появление перечёркнутого круга LG после перезагрузки. При подключении к колонке приложение находит оба входа Magic Remote по системным именам и проверяет их характеристики. Порядок регистрации Bluetooth и пульта может меняться.

Если входы ещё не готовы, приложение повторяет поиск через 1, 2 и 4 секунды. При неоднозначном результате управление остаётся у LG. Звуковой тракт и расположение шкалы не изменились.

Скрытие доступно для проверенной конфигурации Magic Remote на OLED77C5RLA с прошивкой 43.21.77. Служба временно получает исключительный доступ к одному входу пульта. Остальные события, включая стрелки, кнопки и указатель, передаются через второй совместимый вход LG без записи в журнал. Одновременное использование второго пульта не проверялось. При остановке передачи, потере связи или прекращении работы службы управление автоматически возвращается к LG. Во время переподключения значок LG может появиться. При несовпадении модели, прошивки или входов сохраняется обычный режим LG.

Для обновления с 2.2.0, 2.2.1, 2.3.0 или 2.3.1 откройте **Настройки → Проверить обновления** и подтвердите установку. Звук ненадолго прервётся. Привязка колонки и автозапуск сохранятся.

## New in 2.3.2

Fixed a recurring LG volume symbol after a TV restart. When connecting to the speaker, the app identifies both Magic Remote inputs by their system names and validates the devices. The remote and Bluetooth devices can register in a different order each time the TV starts.

If the inputs are missing, the app retries after 1, 2 and 4 seconds. LG keeps control if the inputs cannot be identified uniquely. The audio path and volume bar position are unchanged.

Hiding is limited to the tested Magic Remote configuration on OLED77C5RLA with firmware 43.21.77. The service temporarily takes exclusive access to one remote input and forwards other keys and pointer events through a second compatible LG input without logging them. Simultaneous use of a second remote is untested. Stopping playback, losing contact or a service timeout returns control to LG automatically. The LG icon may appear during reconnection. Other models, firmware versions or incompatible inputs keep normal LG handling.

From 2.2.0, 2.2.1, 2.3.0 or 2.3.1, open **Settings → Check for updates** and confirm installation. Audio pauses briefly. The TV keeps pairing and autostart.
