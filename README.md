# BhashaKWS-ESP32S3

**Bilingual English–Hindi Keyword Spotting (KWS) using TinyML on ESP32-S3**

A single unified 8-class DS-CNN model quantized to full-integer INT8 (`65.48 KB`) for offline keyword spotting on an **ESP32-S3 N8R8** with an **INMP441** I2S microphone, **SSD1306** OLED display, **MAX98357A** I2S amplifier + speaker, and push buttons.

> **Two Independent Entry Points**
> - Want to **deploy on ESP32-S3 hardware**? Go directly to [`ESP32S3_FIRMWARE/README.md`](ESP32S3_FIRMWARE/README.md). **No datasets, no Python, no TensorFlow, and no training required.**
> - Want to **inspect, reproduce, or retrain the model**? Go to [`MODEL/README.md`](MODEL/README.md).

---

## A. Model and Research

See **[`MODEL/README.md`](MODEL/README.md)** for:
- Using the pre-trained FP32 (`.keras`) and INT8 (`.tflite` / `model.h`) artifacts.
- Reproducing the Python pipeline (dataset download instructions, preprocessing, feature extraction, training, evaluation, INT8 quantization, and C-header export).
- Dataset manifests, stage reports, and verified Python dependencies (`MODEL/requirements.txt`).

## B. ESP32-S3 Firmware

See **[`ESP32S3_FIRMWARE/README.md`](ESP32S3_FIRMWARE/README.md)** for:
- Minimum-step Arduino IDE / `arduino-cli` deployment using the bundled pre-trained `ESP32S3_FIRMWARE/model/model.h`.
- Verified hardware pin mapping (`ESP32S3_FIRMWARE/hardware/pin_configuration.md`) and wiring (`ESP32S3_FIRMWARE/hardware/wiring.md`).
- Firmware candidate comparison (`integrated/` vs `development/` vs `diagnostics/`).
- No raw datasets or Python training environment needed.

---

## Supported Classes (8)

| Index | Label | Language |
| ---: | --- | --- |
| 0 | `_silence_` | Auxiliary |
| 1 | `_unknown_` | Auxiliary |
| 2 | `stop` | English |
| 3 | `no` | English |
| 4 | `go` | English |
| 5 | `बंद` (band — stop/off) | Hindi |
| 6 | `नहीं` (nahi — no) | Hindi |
| 7 | `शुरू` (shuru — start/go) | Hindi |

---

## Hardware Overview

- **MCU:** ESP32-S3-WROOM-1U N8R8 (8 MB Flash, 8 MB Octal PSRAM)
- **Microphone:** INMP441 I2S MEMS (`I2S_NUM_0`, 16 kHz, 3.3V only)
- **Display:** SSD1306 OLED `128×64` I2C (`0x3C`)
- **Audio Output:** MAX98357A I2S Class-D Amp + 8 Ω Speaker (`I2S_NUM_1`, 16 kHz)
- **Controls:** 3 push buttons (`GPIO 10/11/12`, `INPUT_PULLUP`)

---

## Verified Model Metrics (Offline Host Evaluation)

From `results/selected_results/fp32_vs_int8_metrics.csv` and `MODEL/reports/s10_int8_quantisation/s10_final_report.md` (`n = 3,357` held-out test clips):

| Metric | FP32 (`.keras`) | INT8 (`.tflite`) | Delta |
| --- | ---: | ---: | ---: |
| Model Size | `564.86 KB` | `65.48 KB` | `-88.4%` |
| Test Accuracy | `0.8668` | `0.8648` | `-0.0021` |
| Macro F1 | `0.8559` | `0.8544` | `-0.0016` |
| Weighted F1 | `0.8667` | `0.8649` | `-0.0018` |
| Argmax Agreement (FP32 vs INT8) | — | `0.9899` | — |
| TFLM Tensor Arena Used | — | `72,092 / 131,072 B` | — |

> **Important Limitation:** Offline test metrics do **not** equal live on-device accuracy. During live INMP441 testing (`MODEL/reports/s12_peripheral_06a_investigation/s12_peripheral_06a_investigation_report.md`), live Hindi recognition scored `0/15` on the unmodified raw PCM path due to close-mic DC drift and acoustic domain shift. See [`docs/research_limitations.md`](docs/research_limitations.md).

---

## Repository Structure

```text
BhashaKWS-ESP32S3/
├── README.md
├── LICENSE
├── CITATION.cff
├── .gitignore
├── MODEL/                  # Research, training, quantization, export & reports
├── ESP32S3_FIRMWARE/       # Standalone ESP32-S3 deployment & diagnostics
├── docs/                   # Architecture, methodology, interface & limitations
├── results/selected_results/
└── AUDIT/                  # Inventory, classification, exclusions, security & validation
```

---

## Dataset Acknowledgements

- **Google Speech Commands v0.02** (CC BY 4.0) — Pete Warden, *Speech Commands: A Dataset for Limited-Vocabulary Speech Recognition* (arXiv:1804.03209).
- **AI4Bharat Kathbath** (CC BY 4.0, gated access) — Javed et al., *IndicSUPERB* (arXiv:2208.11761).

Raw datasets are **not** bundled in this repository. See [`MODEL/dataset/download_instructions.md`](MODEL/dataset/download_instructions.md).

## Citation & License

- Citation metadata: [`CITATION.cff`](CITATION.cff)
- License status: [`LICENSE`](LICENSE) (**decision pending** before any public release)
