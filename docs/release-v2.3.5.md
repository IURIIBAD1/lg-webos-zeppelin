**[Установщик / Installer](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/download/v2.3.5/Zeppelin-PRO-2.3.5.tar.gz) · [SHA-256](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/download/v2.3.5/Zeppelin-PRO-2.3.5.tar.gz.sha256) · [Инструкция](https://github.com/IURIIBAD1/lg-webos-zeppelin/blob/v2.3.5/README.md) · [English guide](https://github.com/IURIIBAD1/lg-webos-zeppelin/blob/v2.3.5/README.en.md)**

## Что нового в 2.3.5

Исправлена блокировка автоподключения, когда Zeppelin сохраняет паузу в UPnP после остановки внутреннего плеера. В 2.3.4 в такой ситуации приложение могло бесконечно проверять прошлое подключение ТВ.

Теперь служба дважды проверяет состояние с интервалом примерно пять секунд и ещё раз сверяет его перед запуском. Для восстановления нужны остановленный плеер, свободные входы и адрес прошлого потока этого ТВ либо пустой адрес. Если есть чужая дорожка или часть входов не ответила, восстановление откладывается. В меню **Сеть → Журнал подключений** появится запись о попытке восстановления.

С версий 2.2.0–2.3.4 выберите **Настройки → Проверить обновления** и подтвердите установку. Звук ненадолго прервётся.

## New in 2.3.5

Fixes a blocked automatic connection when Zeppelin's UPnP transport remains paused after its player stops. Version 2.3.4 could keep checking the previous TV session indefinitely.

The service checks twice about five seconds apart and verifies the state again just before starting. Recovery requires a stopped player, inactive inputs and either a verified previous TV stream or an empty address. A foreign track or an incomplete input check defers recovery. The attempt appears under **Network → Connection history**.

From versions 2.2.0 through 2.3.4, select **Settings → Check for updates** and confirm installation. Audio pauses briefly.
