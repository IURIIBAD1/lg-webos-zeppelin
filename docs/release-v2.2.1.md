![Zeppelin PRO 2.2.1 on LG webOS · Sample data](https://raw.githubusercontent.com/IURIIBAD1/lg-webos-zeppelin/v2.2.1/docs/home-en.png)

**[Installer / Установщик](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/download/v2.2.1/Zeppelin-PRO-2.2.1.tar.gz) · [SHA-256](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/download/v2.2.1/Zeppelin-PRO-2.2.1.tar.gz.sha256) · [Инструкция на русском](https://github.com/IURIIBAD1/lg-webos-zeppelin/blob/v2.2.1/README.md) · [English guide](https://github.com/IURIIBAD1/lg-webos-zeppelin/blob/v2.2.1/README.en.md)**

### Боковая шкала громкости

При нажатии VOL− и VOL+ поверх видео появляется прозрачная вертикальная шкала с уровнем Zeppelin от 0 до 50. Цифра и полоса меняются в одном окне. Через две секунды после последнего изменения индикатор исчезает. Это отдельное окно приложения. Системная громкость LG остаётся без изменений.

**Обновление с 2.2.0** доступно с пульта через **Zeppelin PRO → Настройки → Проверить обновления**. Выберите «Установить обновление», затем «Установить». Временно прервётся звук. Привязка колонки и автозапуск сохранятся. Подписанный пакет содержит вспомогательное веб-приложение `local.zeppelin.volume` без отдельной плитки. Если webOS отклонит запуск индикатора, используется уведомление.

Для первой установки или перехода с 2.1.1 и более ранних версий нужны компьютер, совместимый LG с Homebrew и root-доступ по SSH. Служба запускается с правами root. Сохраните резервную копию и следуйте инструкции выше.

### Live volume meter

Use VOL− or VOL+ to see the speaker level from 0 to 50. A transparent side panel updates the number and bar in place and disappears about two seconds after the last change. LG speaker volume is unchanged.

**From 2.2.0**, use **Zeppelin PRO → Settings → Check for updates**, select **Review update**, then **Install**. Audio pauses briefly. The on-TV update keeps pairing and autostart. The signed package installs a companion web app, `local.zeppelin.volume`, without a launcher tile. If webOS rejects the launch, the app falls back to a notification.

Initial installation and upgrades from 2.1.1 or earlier require a computer, a compatible TV with Homebrew and root SSH access. The service runs as root. Back up your installation and follow the guide linked above.
