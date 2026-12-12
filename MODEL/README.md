# MODEL — Research, Training, Quantization & Export

This directory contains the Python pipeline, configurations, dataset manifests, evaluation reports, and trained artifacts for the unified 8-class English–Hindi keyword spotting model.

> **Deploying to ESP32-S3?** You do **not** need this directory, Python, or any datasets. Go to [`../ESP32S3_FIRMWARE/README.md`](../ESP32S3_FIRMWARE/README.md).

---

## Directory Layout

- `configs/` — Single-source-of-truth JSON configs (`frontend_and_training.json`, `s6_hindi_extraction.json`, `s9_bilingual_config.json`).
- `src/preprocessing/` — Frontend, augmentation, dataset pipeline, Speech Commands extraction, Kathbath download/split, Hindi forced alignment extraction, aux clip builder.
- `src/training/` — `s8_train_hindi_baseline.py`, `s8_1_experiments.py`, `s9_train_bilingual.py`.
- `src/evaluation/` — Host live mic evaluation & signal investigation scripts.
- `src/export/` — `s10_quantise_int8.py`, `export_model.py`.
- `models/fp32/` — Trained FP32 Keras models (`s9_bilingual_8class.keras` + S8/S8.1 baselines).
- `models/int8/` — Deployed INT8 TFLite model (`s10_bilingual_8class_int8.tflite`, `67,056 B`).
- `models/metadata/` — Exported `model.h` copy + frontend/quantization JSON snapshots.
- `manifests/` — CSV metadata manifests (no raw audio).
- `reports/` — Stage-by-stage evaluation and verification reports.
- `dataset/` — Dataset provenance, licensing, and download instructions.

---

## Workflow A — Use the Existing Pre-Trained Model (No Training)

Pre-trained artifacts are already included:
- **INT8 TFLite:** `models/int8/s10_bilingual_8class_int8.tflite` (`67,056 B`, SHA-256 `1e238c24cbb02a0099fd870b019f619693b049698218acb46b3d536e64e6d7e9`)
- **Embedded C Header:** `models/metadata/model.h` (identical copy at `ESP32S3_FIRMWARE/model/model.h`)
- **FP32 Keras Model:** `models/fp32/s9_bilingual_8class.keras` (`578,420 B`, SHA-256 `9fe9c5b6c9fb086596ef1e32a760505cceb24665f174fc41c5e455e1f29f14b6`)

To run host-side inspection/export only, install the core dependencies from [`requirements.txt`](requirements.txt) (no PyTorch or forced aligner needed).

---

## Workflow B — Reproduce Model Development

> **Portable Paths:** All scripts in `src/` and configs in `configs/` now use portable repository-relative paths (`pathlib.Path(__file__).resolve()`) and support an optional `BHASHAKWS_DATA_DIR` environment variable to point to raw datasets outside the repository (default: `MODEL/dataset/`). Note that `src/evaluation/` live microphone scripts also import `sounddevice` (optional, not required for training/export).

### 1. Python Environment Setup
Verified environment: **Windows 11, Python 3.12.10** (TensorFlow training is CPU-only on native Windows).

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r MODEL\requirements.txt
```

For full Hindi dataset extraction from raw Kathbath `.m4a` shards, also install the optional dataset/alignment packages listed at the bottom of `MODEL/requirements.txt`.

### 2. Obtain Datasets
Follow [`dataset/download_instructions.md`](dataset/download_instructions.md) to download:
- Google Speech Commands v0.02 (CC BY 4.0)
- AI4Bharat Kathbath Hindi (CC BY 4.0, gated Hugging Face access)

### 3. Prepare Data & Features
After updating path constants in each script to match your local dataset folder:
1. `python MODEL/src/preprocessing/s3_extract_speech_commands.py` — Extracts Speech Commands v0.02 and verifies SHA-256 of official `validation_list.txt` and `testing_list.txt`.
2. `python MODEL/src/preprocessing/s6_download_and_split.py` — Downloads Kathbath Hindi shards (requires HF token) and builds speaker-disjoint 70/15/15 splits (`seed=59185`).
3. `python MODEL/src/preprocessing/s6_extract_hindi_clips.py` — Decodes `.m4a` via PyAV and extracts 1.0 s Hindi target clips via `ctc-forced-aligner`.
4. `python MODEL/src/preprocessing/s8_prepare_aux_clips.py` — Prepares non-target Hindi unknown clips and silence/background segments.

Feature extraction (`src/preprocessing/frontend.py`) uses `tensorflow.lite.experimental.microfrontend` with parameters in `configs/frontend_and_training.json` (`16 kHz`, `30 ms` window, `20 ms` step, `40` channels, `125–7500 Hz`, PCAN, log, `scale_shift=6`, output shape `[49, 40]`).

### 4. Train Model
```powershell
# Optional Hindi-only 5-class pipeline check (S8)
python MODEL/src/training/s8_train_hindi_baseline.py

# Optional Hindi balancing experiments (S8.1)
python MODEL/src/training/s8_1_experiments.py

# Final unified bilingual 8-class DS-CNN training (S9)
python MODEL/src/training/s9_train_bilingual.py
```
Expected output: `s9_bilingual_8class.keras` and evaluation CSV/MD reports (verified test acc `0.8668`, macro F1 `0.8559` on `n = 3,357` clips).

### 5. Quantize to INT8 (S10)
```powershell
python MODEL/src/export/s10_quantise_int8.py
```
Uses 800 train-only representative samples (100/class, `seed=59185`). Expected output: `s10_bilingual_8class_int8.tflite` (`67,056 B`, test acc `0.8648`, macro F1 `0.8544`).

### 6. Export Embedded C Header (S11)
```powershell
python MODEL/src/export/export_model.py
```
Generates `model.h` (`const uint8_t g_kws_model_data[]`, 16-byte aligned) and verifies reconstructed SHA-256 matches the `.tflite` binary byte-for-byte.

### 7. Optional Host Evaluation Utilities
`src/evaluation/evaluate_windows_mic_baseline.py`, `live_keyword_test.py`, `random_10_keyword_test.py`, `repeated_60_keyword_test.py` are Windows microphone evaluation scripts archived for reference (NOT required for training or ESP32-S3 deployment).
