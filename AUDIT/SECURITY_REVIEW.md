# Security, Privacy & Licensing Review

**Repository:** `D:\BhashaKWS-ESP32S3` (PRIVATE initially)  
**Audit Date:** 2026-12-12

## Automated Checks Performed
1. **Secret / Token Scan** (`.py`, `.ino`, `.h`, `.md`, `.json`, `.txt`, `.csv`, `.cff`):
   - Patterns checked: Hugging Face (`hf_...`), GitHub (`ghp_...`), OpenAI (`sk-...`), Google API (`AIza...`), PEM private keys.
   - Result: **0 hits**.
2. **Excluded File Extensions Check** (`.wav`, `.bak`, `.pyc`, `.parquet`, `.gz`, `.bin`, `.elf`):
   - Result: **0 files present**.
3. **Personal Audio Privacy Review**:
   - All laptop microphone recordings (`mic_loud_speech.wav`, `mic_normal_speech.wav`, `mic_silence.wav`, `windows_mic_test.wav`, `live_tests/`) excluded.
   - All INMP441 personal speech captures (`s12_peripheral_02a_controlled/*.wav`, `s12_peripheral_02_inmp441/*.wav`, `s12_peripheral_06a_pcm_captures/*.wav`) excluded.
   - All raw Kathbath dataset excerpt clips (`s5_2_pilot/clips/`, `s5_3_pilot/clips/`) excluded.
4. **Hardcoded Machine Paths in Firmware (`.ino`)**:
   - Replaced all 13 absolute `D:/ESP_MODEL_TRAIN/...` `#include` directives with relative repository paths (`../../../model/model.h`, `../../include/s12d_test_vectors.h`, `../../integrated/s12_peripheral_06_spk_fix/keyword_identified_audio.h`).
   - Post-fix scan across all `.ino` files: **0 hits** for `ESP_MODEL_TRAIN`, `D:\`, `D:/`, `C:\`, `C:/`, `adity`.
5. **Licensing & Provenance Notes**:
   - `google/speech_commands` (`v0.02`): **CC BY 4.0** (not bundled).
   - `ai4bharat/Kathbath` (Hindi, gated): **CC BY 4.0** (not bundled; user must accept terms on Hugging Face).
   - `MahmoudAshraf/mms-300m-1130-forced-aligner` (used during S6 Hindi extraction only): **CC BY-NC 4.0** (non-commercial). Flagged in `LICENSE`, `MODEL/requirements.txt`, `MODEL/dataset/download_instructions.md`, and `docs/research_limitations.md`.
   - Repository `LICENSE` left as a decision-required notice until the owner selects the project license.
