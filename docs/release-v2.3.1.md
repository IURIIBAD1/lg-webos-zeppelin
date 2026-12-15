![Zeppelin PRO 2.3.1 on LG webOS · Sample data](https://raw.githubusercontent.com/IURIIBAD1/lg-webos-zeppelin/v2.3.1/docs/language-en.png)

**[Installer / Установщик](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/download/v2.3.1/Zeppelin-PRO-2.3.1.tar.gz) · [SHA-256](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/download/v2.3.1/Zeppelin-PRO-2.3.1.tar.gz.sha256) · [Инструкция на русском](https://github.com/IURIIBAD1/lg-webos-zeppelin/blob/v2.3.1/README.md) · [English guide](https://github.com/IURIIBAD1/lg-webos-zeppelin/blob/v2.3.1/README.en.md)**

## Что нового в 2.3.1

Исправлена регулировка выше 28. Кнопки VOL− и VOL+ и экранные кнопки приложения используют шкалу B&W от 0 до 50. Раньше команда UPnP для 29 могла вернуть 28.

Во время передачи на совместимом LG приложение автоматически скрывает штатный значок. Переключатель убран. Крупная шкала Zeppelin теперь находится справа в области индикатора LG. Ожидание ответа колонки больше не блокирует обработку пульта.

Скрытие доступно для проверенной конфигурации Magic Remote на OLED77C5RLA с прошивкой 43.21.77. Служба временно получает исключительный доступ к одному входу пульта. Остальные события, включая стрелки, кнопки и указатель, передаются через второй совместимый вход LG без записи в журнал. Одновременное использование второго пульта не проверялось. При остановке передачи, потере связи или прекращении работы службы управление автоматически возвращается к LG. Во время переподключения значок LG может появиться. При несовпадении модели, прошивки или входов сохраняется обычный режим LG.

Для обновления с 2.2.0, 2.2.1 или 2.3.0 откройте **Настройки → Проверить обновления** и подтвердите установку. Звук ненадолго прервётся. Привязка колонки и автозапуск сохранятся.

## New in 2.3.1

The volume control now goes past 28. Both the remote and the app use the speaker’s native 0–50 scale. Previously, the UPnP command for 29 could leave the speaker at 28.

On compatible TVs the LG symbol is hidden automatically while streaming. The settings switch has been removed. The large Zeppelin bar now sits on the right in the LG indicator area. Waiting for the speaker no longer blocks remote handling.

Hiding is limited to the tested Magic Remote configuration on OLED77C5RLA with firmware 43.21.77. The service temporarily takes exclusive access to one remote input and forwards other keys and pointer events through a second compatible LG input without logging them. Simultaneous use of a second remote is untested. Stopping playback, losing contact or a service timeout returns control to LG automatically. The LG icon may appear during reconnection. Other models, firmware versions or incompatible inputs keep normal LG handling.

From 2.2.0, 2.2.1 or 2.3.0, open **Settings → Check for updates** and confirm installation. Audio pauses briefly. The TV keeps pairing and autostart.
