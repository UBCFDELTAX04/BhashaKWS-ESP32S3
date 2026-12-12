# ESP32S3_FIRMWARE — Minimum-Step Hardware Deployment

Deploy the pre-trained bilingual English–Hindi INT8 keyword spotting model (`65.48 KB`) directly onto an **ESP32-S3 N8R8**.

> **Zero Training Required.** You do **not** need the raw research datasets, Python, TensorFlow, or model conversion. The pre-trained embedded model header is already at `model/model.h`.

---

## Recommended Firmware

**Primary deployment sketch:** [`firmware/integrated/s12_peripheral_06_spk_fix/s12_peripheral_06_spk_fix.ino`](firmware/integrated/s12_peripheral_06_spk_fix/s12_peripheral_06_spk_fix.ino)

Why this candidate was selected (verified by source comparison, not filename):
- Uses the exact unmodified S11 INT8 model (`model/model.h`, `67,056 B`, SHA-256 `1e238c24...`) via **relative path** (`../../../model/model.h`).
- Includes all 5 required TFLite Micro operators (`Conv2D`, `DepthwiseConv2D`, `FullyConnected`, `Mean`, `Softmax`).
- Matches exact S7 MicroFrontend parameters (`16 kHz`, `30/20 ms`, `40 ch`, `125–7500 Hz`, PCAN, Log, `scale_shift=6`).
- Includes the **standalone USB-CDC boot fix** (`Serial.setTxTimeoutMs(0)`, `200 ms` rail delay, OLED `INIT ERROR` screen, button polling inside ring-buffer wait).
- Uses **500 ms sliding hop** (`kHopSamples = 8000`) over a `1.0 s` window.
- Includes **boot speaker self-test chime** (440 Hz) and embedded `"Keyword identified."` confirmation audio (`keyword_identified_audio.h`).

> **Status:** Functional prototype — **not** labeled production-ready. Physical 3× USB power-cycle confirmation and live Hindi recognition domain-shift mitigation remain open (see `../docs/research_limitations.md`).

### Other Firmware Versions (Preserved History)
- `firmware/development/s12_peripheral_06_e2e/` — Master E2E sketch (1.0 s non-overlapping window, standalone fix, spoken announcement; no boot chime).
- `firmware/development/s12_integrated_kws/` — Earlier integrated baseline (`ENABLE_SPOKEN_CONFIRMATION = 0`).
- `firmware/development/s12_peripheral_05b_integrated/` — Integration checkpoint `05b`.
- `firmware/development/s12_peripheral_06a_diag/` — Live recognition failure investigation diagnostic.
- `firmware/diagnostics/` — Individual hardware & ML stage diagnostics (`oled`, `inmp441`, `max98357a`, `button`, `s12b_model_load_test`, `s12c1_frontend_test`, `s12d_controlled_inference`).

---

## Quick Start (Arduino IDE)

1. **Clone** this repository (keep the folder structure intact so relative `#include "../../../model/model.h"` resolves).
2. **Install toolchain & libraries** listed in [`requirements.md`](requirements.md):
   - In Arduino IDE **Preferences → Additional Boards Manager URLs**, add `https://espressif.github.io/arduino-esp32/package_esp32_index.json`
   - Board package: `esp32` by Espressif Systems (`3.3.12` verified)
   - Libraries: `Chirale_TensorFLowLite` (`2.0.0`), `Adafruit SSD1306` (`2.5.17`), `Adafruit GFX Library` (`1.13.0`), `Adafruit BusIO` (`1.17.4`)
3. **Wire hardware** according to [`hardware/pin_configuration.md`](hardware/pin_configuration.md) and [`hardware/wiring.md`](hardware/wiring.md).
4. **Open** `ESP32S3_FIRMWARE/firmware/integrated/s12_peripheral_06_spk_fix/s12_peripheral_06_spk_fix.ino` in Arduino IDE.
5. **Select board settings:**
   - Board: **ESP32S3 Dev Module**
   - PSRAM: **OPI PSRAM**
   - Flash Size: **8MB (64Mb)**
   - Partition Scheme: **Default 4MB with spiffs (1.2MB APP/1.5MB SPIFFS)** *(verified: max app `1,310,720 B`, sketch uses `563,628 B` / `43%`)*
   - USB Mode: **Hardware CDC and JTAG**
   - USB CDC On Boot: **Enabled**
   - Exact FQBN: `esp32:esp32:esp32s3:PSRAM=opi,FlashSize=8M,USBMode=hwcdc,CDCOnBoot=cdc`
   - *CLI compile alternative:*
     ```powershell
     arduino-cli compile --clean --fqbn "esp32:esp32:esp32s3:PSRAM=opi,FlashSize=8M,USBMode=hwcdc,CDCOnBoot=cdc" "ESP32S3_FIRMWARE/firmware/integrated/s12_peripheral_06_spk_fix/s12_peripheral_06_spk_fix.ino"
     ```
6. **Select serial port** (e.g., `COM8` on Windows) and click **Upload**.
7. **Open Serial Monitor** at **115200 baud** (`E2E_LIVE_READY` confirms boot; `REF_CHECK_DONE pass=10/10` confirms INT8 model integrity).
8. **Speak keywords:** English (`stop`, `no`, `go`) and Hindi (`बंद`, `नहीं`, `शुरू`). OLED displays detected class & confidence; speaker plays confirmation when accepted (`conf >= 0.65`, not muted).

### Serial Commands
- `REF` — Re-run 10-vector model integrity check (`s12d_test_vectors.h`).
- `TEST_ANNOUNCE` — Play embedded confirmation audio on MAX98357A.
- `PAUSE` / `LIVE` — Pause or resume live microphone inference.

### Physical Controls
- `GPIO 10` — Cycle speaker volume (`MUTE` / `LOW` / `MED`).
- `GPIO 11` — Toggle operating mode (`CONT` continuous / `TRIG` single-shot trigger).
- `GPIO 12` — Toggle OLED display on/off.
