# Source Inventory (`D:\ESP_MODEL_TRAIN`)

**Audit Date:** 2026-12-12  
**Source Modification Policy:** STRICT READ-ONLY (zero files modified, deleted, moved, or renamed in `D:\ESP_MODEL_TRAIN`).

## Top-Level Directory & Size Summary

| Item | Approx Size | Disposition |
| --- | ---: | --- |
| `.venv/` (61,025 files) | `9.29 GB` | **Excluded** (reproducible via `MODEL/requirements.txt`) |
| `data/raw/kathbath_hindi/` (34 parquet shards) | `~17.2 GB` | **Excluded** (gated raw dataset; CC BY 4.0) |
| `data/raw/speech_commands_v0.02/` (105,872 files) | `~2.7 GB` | **Excluded** (raw dataset; CC BY 4.0) |
| `data/clips/` (10,676 files) | `342 MB` | **Excluded** (derived audio clips) |
| `data/interim/` (137 files) | `5.8 MB` | **Excluded** (interim/HF cache) |
| `backups/` (4 `.bak` files) | `1.1 MB` | **Excluded** (old backups) |
| `CLAUDE_REPORTS/` (~70 files) | `~1.3 MB` | **Excluded** (duplicates + stray numpy/validation files) |
| `configs/` (3 JSON files) | `<0.01 MB` | **Copied** to `MODEL/configs/` |
| `firmware/` (14 sketch folders) | `~0.9 MB` | **Copied** to `ESP32S3_FIRMWARE/firmware/` (excluding duplicate `keyword_identified.wav`) |
| `live_tests/` (13 files) | `0.4 MB` | **Excluded** (personal mic recordings) |
| `logs/` (empty) | `0 B` | **Excluded** |
| `manifests/` (7 CSV files) | `~11.6 MB` | **Copied** to `MODEL/manifests/` |
| `models/` (FP32 `.keras`, INT8 `.tflite`, `model.h`, `export_model.py`) | `~3.5 MB` | **Copied** to `MODEL/models/` & `ESP32S3_FIRMWARE/model/` |
| `reports/` (stage reports, plots, logs, pilot clips) | `~10 MB` | **Selectively copied** (excluded `.wav`, dataset clips, 3.45 MB raw log) |
| `src/` (11 Python scripts + `__pycache__`) | `~0.1 MB` | **Copied** (`.py` only; `__pycache__` excluded) |
| Root `.py` / `.csv` / `.wav` / `.md` / `.txt` | `~9.3 MB` | **Selectively copied** (excluded personal `.wav`, scratch probes, prior audit dumps, internal notes) |

See `FILE_CLASSIFICATION.csv` (193 copied files) and `EXCLUDED_FILES.csv` (excluded categories).
