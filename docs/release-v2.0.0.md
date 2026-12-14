![Zeppelin PRO v2.0.0 for LG webOS](https://raw.githubusercontent.com/IURIIBAD1/lg-webos-zeppelin/v2.0.0/docs/cover-v2.png)

**[Download the installer](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/download/v2.0.0/Zeppelin-PRO-2.0.0.tar.gz) · [SHA-256](https://github.com/IURIIBAD1/lg-webos-zeppelin/releases/download/v2.0.0/Zeppelin-PRO-2.0.0.tar.gz.sha256) · [English guide](https://github.com/IURIIBAD1/lg-webos-zeppelin/blob/v2.0.0/README.en.md) · [Инструкция на русском](https://github.com/IURIIBAD1/lg-webos-zeppelin/blob/v2.0.0/README.md)**

### Listen to your LG TV through Zeppelin

Stream 24-bit / 48 kHz stereo PCM from LG webOS to a Bowers & Wilkins Zeppelin Pro Edition over your local network. Control volume with the LG remote, choose automatic startup and check packet loss and jitter on the TV. The app interface is in Russian.

**Before installing** — This independent project requires a compatible TV with Homebrew and root SSH access already configured. The service runs as root. The reference setup used LG OLED77C5RLA with webOS 26 (43.21.77) and Zeppelin Pro Edition firmware 1.12.1.1.

Save both files above in one folder and follow the English guide. The TV builds its own IPK. Leave the installer archive compressed. Source code archives are for developers.

### Звук телевизора LG через Zeppelin

Передача стерео PCM 24 бит / 48 кГц по домашней сети, громкость с пульта LG, автоподключение и статистика сети на экране телевизора.

**Для установки нужны Homebrew и настроенный root-доступ по SSH.** Скачайте архив и файл SHA-256 по ссылкам сверху и откройте русскую инструкцию. Распаковывать архив на компьютере не нужно. Телевизор создаст персональный IPK.

### Limitations / Ограничения

- VK Video can drift out of sync. Sync within 50 ms has not been verified. / В VK Видео возможен рассинхрон. Точность до 50 мс не подтверждена.
- TV speakers and Zeppelin cannot play together. / Одновременный вывод на динамики ТВ и Zeppelin не поддерживается.
- The package passed offline tests. A clean installation on a second TV remains unverified. / Пакет прошёл автономные тесты. Установка на другом телевизоре пока не проверена.
