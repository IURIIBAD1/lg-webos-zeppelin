![Zeppelin PRO 2.2.0 on LG webOS · Sample data](https://raw.githubusercontent.com/IURIIBAD1/lg-webos-zeppelin/v2.2.0/docs/language-en.png)

**[Installer / Установщик](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/download/v2.2.0/Zeppelin-PRO-2.2.0.tar.gz) · [SHA-256](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/download/v2.2.0/Zeppelin-PRO-2.2.0.tar.gz.sha256) · [Инструкция на русском](https://github.com/IURIIBAD1/lg-webos-zeppelin/blob/v2.2.0/README.md) · [English guide](https://github.com/IURIIBAD1/lg-webos-zeppelin/blob/v2.2.0/README.en.md)**

### Обновления с пульта и громкость поверх видео

- **Zeppelin PRO проверяет GitHub после запуска и каждые шесть часов**, пока LG включён. Для установки следующей подписанной версии откройте приложение и выберите «Установить». По умолчанию выбрано «Позже». Вернуться к предложению можно через настройки.
- При изменении громкости с пульта системное уведомление webOS показывает уровень, подтверждённый Zeppelin, от 0 до 50. При выводе через оптику штатная шкала динамиков LG может оставаться недоступной.
- Перед установкой телевизор сверяет SHA-256 и цифровую подпись, затем создаёт резервную копию. На время обновления звук прервётся. Не выключайте ТВ до завершения установки.

**Первый переход с 2.1.1 и более ранних версий** требует компьютера. Сохраните копию предыдущей установки, скачайте архив и файл SHA-256 и следуйте инструкции. Нужен совместимый LG с Homebrew и настроенным root-доступом по SSH. Служба работает с правами root. Для последующих обновлений нужен OpenSSL с поддержкой ECDSA.

### On-TV updates and volume feedback

- **Zeppelin PRO checks GitHub at startup and every six hours** while the TV is active. Open the app and choose **Install** to accept the next signed release. **Later** is selected by default. You can reopen the offer in Settings.
- The webOS notification shows the speaker's confirmed volume from 0 to 50 over video when you use the LG remote. The native LG speaker slider may be unavailable on optical output.
- The TV checks the SHA-256 digest and digital signature and backs up the current installation before applying the update. Playback pauses briefly. Leave the TV on until installation finishes.

**First upgrade from 2.1.1 or earlier** requires a computer. Back up your existing installation, download the archive and SHA-256 file, and follow the English guide. A compatible LG TV with Homebrew and root SSH access is required. The service runs as root. Subsequent on-TV updates require OpenSSL with ECDSA support.
