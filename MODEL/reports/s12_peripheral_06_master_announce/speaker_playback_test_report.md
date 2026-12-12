# S12-PERIPHERAL-06 — Master Firmware Minimal Speaker Announcement Report

**Date:** 2026-12-07 | **Master Firmware:** `D:\ESP_MODEL_TRAIN\firmware\s12_peripheral_06_e2e\s12_peripheral_06_e2e.ino`  
**Board:** ESP32-S3-WROOM-1U N8R8 (`COM8`) | **Arduino Core:** `esp32:esp32 3.3.12` | **TFLM:** `Chirale_TensorFLowLite 2.0.0`

---

## 1. Rollback Backups & File Hashes

| Artifact | Path | Size (B) | SHA-256 |
| --- | --- | ---: | --- |
| Original Source Backup | `D:\ESP_MODEL_TRAIN\backups\s12_peripheral_06_e2e_master\s12_peripheral_06_e2e.ino.bak` | 19,470 | `9F4878FD968D30CFF624898C80EE2D9D85B0D18559F829946A8F67FA9DCE9C27` |
| Original Binary Backup | `D:\ESP_MODEL_TRAIN\backups\s12_peripheral_06_e2e_master\s12_peripheral_06_e2e.ino.bin.bak` | 528,384 | `81FEE67D617EFF4E1396AAEAE38A423D605065FFD0B72EF1F7F858AE45DA5D13` |
| Modified Source | `D:\ESP_MODEL_TRAIN\firmware\s12_peripheral_06_e2e\s12_peripheral_06_e2e.ino` | — | `8B38782355D227654293E48447558EE9EC36C641126BC72C13B372BA0B9FA62F` |
| Flash Audio Header | `D:\ESP_MODEL_TRAIN\firmware\s12_peripheral_06_e2e\keyword_identified_audio.h` | — | `6EBFD4A2C29436FD09EE2B26E1073D37D6F84AB20346C005A1475CE30904D39F` |
| Compiled Binary | `C:\Users\adity\AppData\Local\arduino\sketches\A7B1668AB044604996A36E276BA87DE5\s12_peripheral_06_e2e.ino.bin` | 562,388 | `DDFB21AF00FA313AD7EBFB511980C68154013094CF35C89D9D3747FD8342FEE6` |

---

## 2. Build, Memory & Pipeline Verification (Section 7)

- **Files Modified / Added:** `s12_peripheral_06_e2e.ino` (modified in-place), `keyword_identified_audio.h` (flash `const int16_t` array, `17,064` samples = `1.067 s` @ `16 kHz` mono PCM16, `34,128 B` Flash `.rodata`), `keyword_identified.wav` (reference WAV).
- **Compilation Result (`compile_log.txt`):** `0` errors. Program `562,388 B` (`42%` of `1,310,720 B`, `+34,160 B` Flash for embedded audio).
- **New RAM / PSRAM Usage:** **`0` bytes** (`Global variables use 211520 bytes`, identical to original `211,520 B`; `free_int=107,632 B`, `free_dma=99,872 B`, `free_psram=8,352,548 B`).
- **I2S Playback Implementation:** Reuses `I2S_NUM_1` TX (`GPIO 15/16/17`, `16 kHz`, `16-bit` stereo) via `playPcmAnnouncement()`, conservatively scaled by `kVolAmps[g_vol] / 29000.0f` (`LOW=800`, `MED=1400`, `MUTE=0`), muting mic ingestion (`g_mute_until_us`) during playback + `150 ms` tail, with `1,500 ms` + continuous-class lockout (`g_last_announced_cls`).
- **Inference Pipeline Confirmation:** S11 `model.h`, S7 MicroFrontend, INT8 quantisation, 8-class ordering, `I2S_NUM_0` RX, OLED, buttons, and tensor arena (`72,092 / 131,072 B`) remain **completely unchanged**.

---

## 3. Flash & Post-Flash Validation (`flash_log.txt`, `serial_validation_log.txt`)

- **Flash Result:** **PASS** (`COM8`, no full-chip erase, `Hash of data verified`).
- **Boot & Init:** `OLED_INIT: OK`, `TFLM_INIT: OK | arena_used=72092/131072`, `REF_CHECK_DONE pass=10/10` (`309.69–309.91 ms`), `E2E_LIVE_READY`.
- **Announcement Playback (`TEST_ANNOUNCE`):** `TEST_ANNOUNCE ok=true spk_ms=950.39 tx_err=0`, followed by clean resume to `_silence_` (`0.9727–0.9961`), `rx_err=0`, `tx_err=0`, `ovf=0`, `und=0`, `drop=0`, `rst=USB_RESET`.
- **Silence Test:** `11 / 11` live silence windows predicted `_silence_` (`0.9727–0.9961`), `accepted=0` (no announcement).
- **Live Speech Tests (1–6, 8–9):** Firmware is live on `COM8` for user speech & listening confirmation of `"Keyword identified."` on `stop`, `no`, `go`, `बंद`, `नहीं`, `शुरू`, unknown speech, and continuous-hold lockout.
