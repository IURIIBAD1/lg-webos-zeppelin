![Zeppelin PRO 2.3.4 on LG webOS · Sample data](https://raw.githubusercontent.com/IURIIBAD1/lg-webos-zeppelin/v2.3.4/docs/events-en.png)

**[Installer / Установщик](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/download/v2.3.4/Zeppelin-PRO-2.3.4.tar.gz) · [SHA-256](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/download/v2.3.4/Zeppelin-PRO-2.3.4.tar.gz.sha256) · [Инструкция на русском](https://github.com/IURIIBAD1/lg-webos-zeppelin/blob/v2.3.4/README.md) · [English guide](https://github.com/IURIIBAD1/lg-webos-zeppelin/blob/v2.3.4/README.en.md)**

## Что нового в 2.3.4

- Если колонка ещё загружается или отвечает неоднозначно, приложение показывает ожидание. Если Zeppelin сообщает об активном входе, на главном экране видно его название, например Bluetooth или AirPlay.
- После обрыва служба проверяет, остался ли на колонке её собственный поток. Для завершения старого сеанса нужны совпадение с сохранённым отпечатком адреса, две проверки с интервалом примерно пять секунд и повторная проверка входа перед остановкой. Неизвестный поток не останавливается.
- **Сеть → Журнал подключений** показывает 20 последних событий с датой и временем. Журнал хранится на ТВ без аудио, адресов потоков и названий устройств. Для распознавания сеанса отдельно хранится отпечаток последнего адреса.

Обновление с версий 2.2.0–2.3.3 доступно в разделе **Настройки → Проверить обновления**. Звук ненадолго прервётся. Защита распознаёт сеансы, созданные начиная с 2.3.4. Она не сможет подтвердить принадлежность потока, оставшегося от более ранней версии.

## New in 2.3.4

- The app distinguishes a starting or unconfirmed player from an active source. When Zeppelin reports the active input, its name appears on the home screen.
- After an interruption, automatic cleanup requires a match with the fingerprint of the last TV stream, two checks about five seconds apart and a final input and address check. The service leaves unidentified streams alone.
- **Network → Connection history** shows the last 20 events with local timestamps. The TV stores no audio, stream addresses or device names in the log. It keeps a fingerprint of the last stream separately.

From versions 2.2.0 through 2.3.3, select **Settings → Check for updates** and confirm installation. Audio pauses briefly. Recovery can only identify sessions created with 2.3.4 or later.
