# S3 — ESPHome 2.3 canonical build and Python BOT/VirtualESP regression

**Дата:** 2026-12-01, HOME-PC/WSL2 Ubuntu 24.04, source HEAD `02d72b94c88ae01bd7cbd14843dbeeef78b31709`. Этот отчёт **не** означает приёмку физической ESP8266, а только подтверждает, что исходники текущего BOT и текущего ESPHome source tree успешно проходят статическую и компиляционную проверку.

## Реально выполненная сборка

1. Прочитан `esphome/build_firmware.sh`: канонический ESPHome `2026.9.1`, цель `esphome/rd6018.yaml`, `esp01_1m`, `2.3-ha-canonical`, native output owner и все четыре пакета safety/telemetry/intrinsic/live adoption.
2. Создана изолированная локальная сборочная среда WSL2 `/tmp/rd6018-s3-esphome-venv`, строго с ESPHome 2026.9.1; исходники скопированы в `/tmp/rd6018-s3-buildrepo/esphome` с HEAD выше. Для **только** программной сборки использован `ESPHOME_SECRETS_MODE=example` с временным случайным API Noise key, никаких производственных паролей/ключей не копировалось и не считывалось. Временный `secrets.yaml` удалён самим build script; удаление подтверждено.
3. `esphome/build_firmware.sh --validate-only`: **PASS**, Configuration valid, все зависимости и пакеты YAML разрешились.
4. **Полная настоящая C++/PlatformIO компиляция** `esphome/build_firmware.sh`: **SUCCESS**, в том числе пользовательский `rd6018_output_owner/output_owner.cpp` и Arduino ESP8266 runtime. Компилятор сообщил SUCCESS за ~79 сек; бинарный ESP8266 образ создан, 486288 bytes, SHA256 `041c5fe70b5deb859754d8f3ffa250e55845b0c421c6dd34bb0b3a8c977968c2`. Путь только локальной dummy-secrets сборки: `/tmp/rd6018-s3-dist/rd6018-controller-2.3-ha-canonical.bin`. **НЕ ДЛЯ OTA / физического устройства**: в бинарном образе временные фиктивные данные конфигурации, не рабочие адреса/секреты. Это также не доказательство бит-в-бит воспроизводимости при новых временных ключах и build timestamps.
5. Имеющееся предупреждение ESPHome о неэффективности OTA password не обрабатывал изменением принимаемого механизма: не мигрировать OTA протокол и не выводить владельца устройства из текущего безопасного режима ради lint.

## Совместная программная приёмка BOT ↔ ожидаемый Native контракт

В текущем репозитории на этом же HEAD запускались:

`tests/test_esphome_full_target_contract.py`, `test_esphome_safety_lease_contract.py`, `test_esphome_intrinsic_safety_contract.py`, `test_esphome_live_adoption_contract.py`, `test_esphome_hands_off_release_contract.py`, `test_esphome_telemetry_v2_contract.py`, `test_esphome_ha23_release.py`, `test_node104_d106_firmware_identity.py`, `test_rd6018_full_stack_dryrun.py`, `test_virtual_devices_dryrun.py`, `test_d177_scenario_dryrun.py`.

**82 Python tests PASS, 38 subtests PASS**. Сценарии включают имеющиеся 900s managed dead-man, 5s Modbus protection, reboot quarantine, AUTONOMOUS/HANDS_OFF, Native callback type/epoch, Python ExecutionPort model, потерю связности, OFF request и нарушенный ACK, стандартный многошаговый рецепт. Полная предыдущая D08/D18/D19/D32/START регрессия до сборки: 285 PASS /296 subtests.

## Строгое ограничение доказательства и следующий шаг

Скомпилированный C++ образ **не выполнялся** внутри эмулятора CPU ESP8266 и не соответствует рабочим секретам, реально прошитому node104 образу либо EEPROM/persistent epoch. `VirtualESP` выполняет модель поведения, не байты firmware. Поэтому S3 остается **PARTIAL / NOT_COMPLETE** до source-matched binary/Native API replay и end-to-end протокола с настоящим ESP/механизмом возврата OFF. Полный hardware acceptance на BW600/XH также отдельно не установлен. Никаких OTA, GPIO, USB, Modbus, R18 или node104 команд не выполнялось. Собранный образ **не** добавлять в Git и не предлагать как производственный OTA.

Дальше: провести source/firmware identity reconciliation с текущим установленным ESP read-only; при физической приёмке измерить actual OFF latency, lease/reboot and source freshness. Только затем допускать изменение боевой прошивки. Работы над RD-only FINISH/DESULF и BW600 не требуют изменения канонических ESP safety 900s/5s защит.
