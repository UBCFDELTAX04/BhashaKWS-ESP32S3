# S12 — Integrated Bilingual TinyML Hardware Validation Report

**Date:** 2026-12-07 | **Board:** ESP32-S3-WROOM-1U N8R8 (`COM8`) | **Arduino Core:** `esp32:esp32 3.3.12`  
**Firmware:** `D:\ESP_MODEL_TRAIN\firmware\s12_integrated_kws\s12_integrated_kws.ino` (+ `confirmation_audio.h`)  
**Model:** Unmodified S11 `model.h` (`67,056 B`, reconstructed SHA-256 `1e238c24cbb02a0099fd870b019f619693b049698218acb46b3d536e64e6d7e9`)

---

## 1. Pre-Flash Inspection & Spoken Confirmation Check

- **Existing Peripheral & ML Reports Verified:** S12B/S12C.1/S12D, S12-PERIPHERAL-01 (OLED), S12-PERIPHERAL-02/02A/02B (INMP441), S12-PERIPHERAL-03 (MAX98357A telemetry; physical listening/thermal check noted as user-verified prior to 05B), S12-PERIPHERAL-04 (Buttons), S12-PERIPHERAL-05B (Integration checkpoints), and S12-PERIPHERAL-06A (Live recognition failure investigation).
- **Spoken Confirmation Audio Check (Section 5):** Searched `D:\ESP_MODEL_TRAIN\firmware\` and project folders; **no dedicated prerecorded spoken-confirmation audio files exist yet** for `stop`, `no`, `go`, `बंद`, `नहीं`, `शुरू`. Accordingly, `confirmation_audio.h` keeps `#define ENABLE_SPOKEN_CONFIRMATION 0` (modularly disabled) until the six curated audio samples are provided.
- **GPIO Assignment Check:** `OLED (8,9)`, `INMP441 (4,5,6)`, `MAX98357A (15,16,17)`, `Buttons (10,11,12)` — zero conflicts.
- **Build Footprint (`compile_log.txt`):** Program `528,656 B` (`40%` of `1,310,720 B`), Static DRAM `211,520 B` (`64%` of `327,680 B`, `116,160 B` remaining).

---

## 2. Post-Flash Validation Results (`serial_validation_log.txt`)

| # | Check | Result | Observed Evidence |
| --- | --- | --- | --- |
| 1 | **Boot & Serial Output** | **PASS** | Clean boot on `COM8`, `reset_reason=USB_RESET`, `S12_INTEGRATED_READY` |
| 2 | **TFLM Model Allocation** | **PASS** | `TFLM_INIT: OK | arena_used=72092/131072 | model_len=67056`; `REF_CHECK_DONE pass=10/10` (`309.71–309.95 ms`) |
| 3 | **MicroFrontend Init** | **PASS** | `FRONTEND_INIT: OK`; live `49 × 40` extraction `26.28–26.68 ms` |
| 4 | **OLED Init & Refresh** | **PASS** | `OLED_INIT: OK` (`0x3C`, `128×64`, `100 kHz`); refresh `26.42–26.45 ms`, `0` mic drops |
| 5 | **INMP441 Mic Capture** | **PASS** | `I2S0_RX_INIT: OK`; `351,744` samples captured continuously in `500 ms` sliding-window mode (`16,000`-sample windows), `rx_err=0`, `ovf=0`, `und=0`, `drop=0` |
| 6 | **MAX98357A Speaker** | **PASS** | `I2S1_TX_INIT: OK`; `TEST_SPK ok=true spk_ms=246.00 tx_err=0` (with mic mute + `150 ms` tail + clean resume) |
| 7 | **English Recognition** | **READY / PENDING LIVE TRIALS** | `500 ms` sliding window + `0.65` threshold + `1500 ms` lockout active; `stop/no/go` live trials on this restored firmware await interactive user testing |
| 8 | **Hindi Recognition** | **KNOWN LIMITATION (06A)** | Per `s12_peripheral_06a_investigation_report.md`, unmodified raw PCM path + current S10 weights scored `0/15` on live INMP441 Hindi captures (`बंद/नहीं/शुरू`) due to close-mic DC drift and domain shift |
| 9 | **Buttons (`10/11/12`)** | **IMPLEMENTED (POLLING)** | `40 ms` debounced polling (`GPIO10` 4-level volume, `GPIO11` mode `CONT/TRIG`, `GPIO12` OLED toggle); awaits interactive press check on this sketch |
| 10 | **Spoken Confirmation** | **MODULARLY DISABLED** | `ENABLE_SPOKEN_CONFIRMATION = 0` (`confirmation_audio.h`); requires the 6 prerecorded keyword audio samples before enabling |
| 11 | **Stability & Memory** | **PASS (25 s Run)** | `free_int=107,876 B`, `min_int=107,648 B`, `free_dma=100,116 B`, `free_psram=8,352,548 B`, `0 B` leak, `0` resets/brownouts |

---

## 3. Deliverables
- Firmware: `D:\ESP_MODEL_TRAIN\firmware\s12_integrated_kws\s12_integrated_kws.ino` & `confirmation_audio.h`
- Dependency docs: `D:\ESP_MODEL_TRAIN\reports\s12_integrated_validation\dependencies_and_libraries.md`
- Compile log: `D:\ESP_MODEL_TRAIN\reports\s12_integrated_validation\compile_log.txt`
- Flash log: `D:\ESP_MODEL_TRAIN\reports\s12_integrated_validation\flash_log.txt`
- Serial validation log: `D:\ESP_MODEL_TRAIN\reports\s12_integrated_validation\serial_validation_log.txt`
- Hardware test report: `D:\ESP_MODEL_TRAIN\reports\s12_integrated_validation\integrated_hardware_test_report.md`
