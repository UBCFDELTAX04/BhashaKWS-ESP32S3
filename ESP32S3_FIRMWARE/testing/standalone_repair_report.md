# S12-PERIPHERAL-06 — Standalone Boot, Power-Cycle & Input Responsiveness Repair Report

**Date:** 2026-12-07 | **Master Firmware:** `D:\ESP_MODEL_TRAIN\firmware\s12_peripheral_06_e2e\s12_peripheral_06_e2e.ino`  
**Board:** ESP32-S3-WROOM-1U N8R8 (`COM8`) | **Arduino Core:** `esp32:esp32 3.3.12`

---

## 1. Root Cause of the Frozen `_silence_` Screen

Inspection of `esp32:esp32 3.3.12` `HWCDC.cpp` and `s12_peripheral_06_e2e.ino` identified three compounding causes:
1. **Blocking USB-CDC `Serial.printf` (`HWCDC.cpp` lines 581–603):** With `USBMode=hwcdc,CDCOnBoot=cdc`, when USB is reconnected to a PC without an active Serial Monitor reading `COM8`, `HWCDC::write()` blocks for up to `20 × 100 ms = 2.0 seconds` per `Serial.printf()` call once the TX ring buffer fills—stalling `setup()` (`runRefCheck`) and `loop()` (`TRIAL`/`TELEM`).
2. **OLED Overwritten to `_SILENCE_ 0.0%`:** `loop()` called `updateOled("PROC", 0, 0.0f, oled_ms)` before every inference, immediately resetting the OLED to `_SILENCE_` / `0.0%` whenever `loop()` stalled.
3. **Button Polling Starvation:** `handleButtons()` was only called once per `loop()` iteration, outside `readExactWindowFromRing()` (`1,000 ms` blocking wait) and `Serial.printf()`, making `GPIO10/11/12` unresponsive.

---

## 2. Minimal Source Changes Applied

1. Added `Serial.setTxTimeoutMs(0);` after `Serial.begin(115200);` and reduced boot delay from `2000 ms` to `200 ms` (rail stabilization for cold power-on).
2. Added `INIT ERROR` OLED reporting if `ps_malloc`, `FrontendPopulateState`, `AllocateTensors`, `I2S0 RX`, or `I2S1 TX` fails.
3. Added `handleButtons()` inside `readExactWindowFromRing()`'s 5 ms poll loop so buttons respond immediately during normal listening.
4. Removed the `updateOled("PROC", 0, 0.0f)` reset so the OLED retains the active prediction/state instead of flashing `_SILENCE_ 0.0%`.

---

## 3. Hashes, Build & Flash Results

- **Pre-Fix Source Backup:** `D:\ESP_MODEL_TRAIN\backups\s12_peripheral_06_e2e_pre_standalone_fix\s12_peripheral_06_e2e.ino.bak` (SHA-256 `8B38782355D227654293E48447558EE9EC36C641126BC72C13B372BA0B9FA62F`)
- **Pre-Fix Binary Backup:** `D:\ESP_MODEL_TRAIN\backups\s12_peripheral_06_e2e_pre_standalone_fix\s12_peripheral_06_e2e.ino.bin.bak` (SHA-256 `DDFB21AF00FA313AD7EBFB511980C68154013094CF35C89D9D3747FD8342FEE6`)
- **Repaired Source:** `s12_peripheral_06_e2e.ino` (SHA-256 `DCF496E6DF290BA4B7A48204A41E8D14CC588023845FCEAF1777003A8088E65B`)
- **Compiled Binary:** `s12_peripheral_06_e2e.ino.bin` (`562,636 B` Flash = `42%`, `211,536 B` DRAM = `64%`, SHA-256 `5B652DA61123176A3B31603C198884F5E41162DC5A99A9CF15F117778DC40CD7`)
- **Flash & Serial Boot:** **PASS** (`COM8`, no full-chip erase, `Hash of data verified`, `OLED_INIT: OK`, `TFLM_INIT: OK | arena_used=72092/131072`, live loop running at `free_int=107,616 B`, `rx_err=0`, `tx_err=0`, `ovf=0`, `drop=0`).

---

## 4. Physical 3× USB Power-Cycle Standalone Test (Pending User Confirmation)

*Pending user execution of 3× USB disconnect/reconnect cycles without Arduino IDE or Serial Monitor open, verifying OLED readiness, `GPIO10/11/12` responsiveness, live keywords, and `"Keyword identified."` speaker output.*
