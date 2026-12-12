# Final Validation Report

**Target Repository:** `D:\BhashaKWS-ESP32S3`  
**Validation Date:** 2026-12-12  
**Validation Scope:** Pre-commit verification including portable path refactoring, Python `py_compile`, JSON config validation, relative `#include` resolution, SHA-256 hash verification, secret/extension scan, **clean `arduino-cli` compilation**, and `git diff --check` / `git status`. **No physical ESP32-S3 flashing or live hardware testing was executed in this step.**

## Summary of Automated Verification

| Check | Result | Evidence |
| --- | --- | --- |
| Source directory untouched (`D:\ESP_MODEL_TRAIN`) | **PASS** | Read-only access only; zero modifications |
| Files copied (`FILE_CLASSIFICATION.csv`) | **PASS** | `193` source files copied (`217` total repo files, `19.37 MB`) |
| Large files > 50 MB | **PASS** | `0` files (largest is `4.36 MB`: `hindi_extraction_full.csv`) |
| Excluded extensions (`.wav`, `.bak`, `.pyc`, `.parquet`, `.gz`, `.bin`, `.elf`) | **PASS** | `0` files present |
| Secret / credential scan | **PASS** | `0` hits |
| Firmware absolute Windows paths (`.ino`) | **PASS** | `0` hits |
| `MODEL/` `.py` & `.json` absolute paths | **PASS** | `0` hits (replaced with `pathlib.Path(__file__).resolve()` + optional `BHASHAKWS_DATA_DIR`) |
| `MODEL/` Python syntax (`py_compile`) & JSON parse | **PASS** | All `19` `.py` files and all `3` `.json` configs passed |
| Firmware relative `#include` resolution (all 14 sketches) | **PASS** | All `18` relative `#include` paths verified `EXISTS=True` |
| INT8 `.tflite` SHA-256 (`MODEL/` & `ESP32S3_FIRMWARE/`) | **PASS** | `1E238C24CBB02A0099FD870B019F619693B049698218ACB46B3D536E64E6D7E9` |
| `model.h` SHA-256 (`MODEL/` & `ESP32S3_FIRMWARE/`) | **PASS** | `7E4A5676B41A41D1412A49462FBBD33DA09098B0B959583B0D1F5541AF6DA4B4` |
| Clean Arduino compile (`s12_peripheral_06_spk_fix.ino`) | **PASS** | Exit code `0`; `563,628 B` (`43%`) Flash / `1,310,720 B` max; `211,536 B` (`64%`) DRAM / `327,680 B` max; built outside repo |
| Firmware independence from `MODEL/` & datasets | **PASS** | `ESP32S3_FIRMWARE/` compiles standalone using local `model/model.h` and `firmware/include/s12d_test_vectors.h` |
| `.gitignore` safety | **PASS** | Does not globally ignore `.h`, `.ino`, `.cpp`, `.py`, `.csv`, `.keras`, or `.tflite` |
| Physical hardware flash / live speech / 3× power-cycle | **NOT VERIFIED** | Compilation is **not** hardware validation; awaits physical testing |
| Git staging / commit / push | **NOT PERFORMED** | Awaits explicit user approval |
