![Zeppelin PRO 2.3.3 on LG webOS · Sample data](https://raw.githubusercontent.com/IURIIBAD1/lg-webos-zeppelin/v2.3.3/docs/language-en.png)

**[Installer / Установщик](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/download/v2.3.3/Zeppelin-PRO-2.3.3.tar.gz) · [SHA-256](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/download/v2.3.3/Zeppelin-PRO-2.3.3.tar.gz.sha256) · [Инструкция на русском](https://github.com/IURIIBAD1/lg-webos-zeppelin/blob/v2.3.3/README.md) · [English guide](https://github.com/IURIIBAD1/lg-webos-zeppelin/blob/v2.3.3/README.en.md)**

## Что нового в 2.3.3

Приложение следит за счётчиком воспроизведения Zeppelin по UPnP. Если колонка устойчиво отстаёт, служба переподключает свой поток. При этом звук прерывается на несколько секунд. Микрофон не используется. Приложение не измеряет рассинхрон губ и речи и не исправляет сдвиг в самом ролике.

После первых 12 секунд служба проверяет позицию примерно раз в 12 секунд при наличии сигнала. Для переподключения нужны две согласованные серии по три перехода секундного счётчика с паузой 4 секунды между сериями. Порог в 1,2 секунды относится к разнице счётчиков. Медленные ответы, пауза, смена источника и неподтверждённые показания не запускают восстановление.

Между автоматическими попытками должно пройти не менее 10 минут. Допускаются максимум две попытки за час в пределах одной загрузки LG. Служба проверяет восстановление и блокирует повторные разрывы, пока не увидит нормальные показания. Если приёмник не поддерживает нужные данные, звук продолжает передаваться как прежде.

С версий 2.2.0–2.3.2 откройте **Настройки → Проверить обновления** и подтвердите установку. Привязка колонки и автозапуск сохранятся.

## New in 2.3.3

The app monitors the speaker’s UPnP playback position. If the speaker falls persistently behind, the service reconnects its own stream. Audio pauses for several seconds during recovery. No microphone is used. This feature cannot measure lip sync or correct timing in the original video.

After a 12-second warmup, the service normally checks position every 12 seconds while audio is present. Recovery requires two consistent groups of three second transitions with a four-second pause between groups. The 1.2-second threshold applies to the counter difference. Slow responses, pauses, a different source or inconclusive readings do not trigger recovery.

Automatic attempts are at least 10 minutes apart and limited to two per hour within a single TV boot. After reconnecting, the service waits for a normal reading before allowing another automatic recovery. If the receiver does not provide usable data, playback continues as before.

From versions 2.2.0 through 2.3.2, open **Settings → Check for updates** and confirm installation. Pairing and autostart are preserved.
