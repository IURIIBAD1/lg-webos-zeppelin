![Zeppelin PRO 2.3.0 on LG webOS · Sample data](https://raw.githubusercontent.com/IURIIBAD1/lg-webos-zeppelin/v2.3.0/docs/language-en.png)

**[Installer / Установщик](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/download/v2.3.0/Zeppelin-PRO-2.3.0.tar.gz) · [SHA-256](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/download/v2.3.0/Zeppelin-PRO-2.3.0.tar.gz.sha256) · [Инструкция на русском](https://github.com/IURIIBAD1/lg-webos-zeppelin/blob/v2.3.0/README.md) · [English guide](https://github.com/IURIIBAD1/lg-webos-zeppelin/blob/v2.3.0/README.en.md)**

### Пульт LG и шкала Zeppelin

**Настройки → Скрывать индикатор LG** включено по умолчанию. Во время передачи на Zeppelin кнопки VOL− и VOL+ управляют колонкой. Шкала Zeppelin стала крупнее и смещена левее. Выключите переключатель, чтобы вернуть обычную обработку кнопок LG. Выбор сохраняется на ТВ.

Скрытие доступно для проверенной конфигурации Magic Remote на OLED77C5RLA с прошивкой 43.21.77. Служба временно получает исключительный доступ к одному входу пульта. Остальные события, включая стрелки, кнопки и указатель, передаются через второй совместимый вход LG без записи в журнал. Одновременное использование второго пульта не проверялось. При остановке передачи, потере связи или прекращении работы службы управление автоматически возвращается к LG. Во время переподключения значок LG может появиться. При несовпадении модели, прошивки или входов сохраняется обычный режим LG.

Для обновления с 2.2.0 или 2.2.1 откройте **Настройки → Проверить обновления** и подтвердите установку. Звук ненадолго прервётся. Привязка колонки и автозапуск сохранятся.

### LG remote and Zeppelin volume bar

**Settings → Hide LG volume indicator** is on by default. VOL− and VOL+ control the speaker while streaming. The Zeppelin bar is larger and sits farther left. Turn the switch off to restore normal LG handling. The TV remembers your choice.

Hiding is limited to the tested Magic Remote configuration on OLED77C5RLA with firmware 43.21.77. The service temporarily takes exclusive access to one remote input and forwards other keys and pointer events through a second compatible LG input without logging them. Simultaneous use of a second remote is untested. Stopping playback, losing contact or a service timeout returns control to LG automatically. The LG icon may appear during reconnection. Other models, firmware versions or incompatible inputs keep normal LG handling.

From 2.2.0 or 2.2.1, open **Settings → Check for updates** and confirm installation. Audio pauses briefly. The TV keeps pairing and autostart.

First installation requires a compatible TV, Homebrew and root SSH access. The service runs as root. See the installation guides above.
