# S5.5 — Automated ASR Cross-Validation & S5 Closure Report

**Date:** 2026-12-06  
**Workspace:** `D:\ESP_MODEL_TRAIN`  
**ASR Model:** `openai/whisper-small` (`language="hi"`, `task="transcribe"`, `torch.float16` on `NVIDIA GeForce RTX 3050 6GB Laptop GPU`)  
**Scope:** Independent supplementary ASR cross-check on all **64** accepted 1.0 s (`16,000 Hz`, mono PCM16) Hindi pilot clips from S5.2 and S5.3. No pilot WAVs were modified and no clips were rejected based on ASR output.

---

## 1. Overall Results

| Validation Status | Count | Share |
| --- | ---: | ---: |
| `EXACT_MATCH` | 0 | 0.0% |
| `CONTAINS_EXPECTED_KEYWORD` | 21 | 32.8% |
| `MISMATCH` | 43 | 67.2% |
| `UNCERTAIN` | 0 | 0.0% |
| `ASR_ERROR` | 0 | 0.0% |
| **Total** | **64** | **100.0%** |

- **Audio integrity:** `64 / 64` WAVs verified at `16,000 Hz`, mono, `16,000` samples (`0` errors).
- **Runtime & VRAM:** `187.55 s` total inference (`~2.93 s/clip`, including `compute_transition_scores`); `908.29 MB` peak allocated VRAM.

---

## 2. Per-Keyword Breakdown

| Expected Keyword | Total Clips | `EXACT_MATCH` | `CONTAINS_EXPECTED_KEYWORD` | `MISMATCH` | `UNCERTAIN` | `ASR_ERROR` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **नहीं** | 22 | 0 | **12** (54.5%) | 10 (45.5%) | 0 | 0 |
| **बंद** | 20 | 0 | **3** (15.0%) | 17 (85.0%) | 0 | 0 |
| **शुरू** | 22 | 0 | **6** (27.3%) | 16 (72.7%) | 0 | 0 |

---

## 3. Qualitative Error & Correlation Analysis

1. **Why `EXACT_MATCH` = 0 and `MISMATCH` = 43:**
   - **Expected surrounding sentence context:** Each 1.0 s window preserves real surrounding speech around the centered keyword, so Whisper-small transcribes adjacent syllables/words alongside the keyword (producing `CONTAINS_EXPECTED_KEYWORD` rather than isolated `EXACT_MATCH`).
   - **Whisper 1.0 s repetition-loop hallucinations:** Because Whisper pads 1.0 s clips to a 30 s mel spectrogram, `whisper-small` frequently entered autoregressive token repetition loops (e.g., `तो वो तो वो...`, `बाद बाद बाद...`).
   - **Phonetic near-misses on short plosives/clusters:** `बंद` was frequently transcribed as `बन` (dropping the final dental stop `/d/` in rapid speech), and `शुरू` as `श्व्रु` / `शुरूई`.
2. **Correlations with alignment/acoustic metrics:**
   - **Word duration (`word_dur_s`):** No meaningful negative correlation — matched mean `0.232 s` (median `0.24 s`) vs. mismatched mean `0.240 s` (median `0.22 s`).
   - **Alignment score (`align_score`):** Weak/inconclusive — matched median `-0.0646` (mean `-0.3818`) vs. mismatched median `-0.1323` (mean `-0.3566`); even the lowest-score clip (`-1.6111`) matched.
   - **Target span RMS (`span_rms`):** **Clear positive correlation** — matched clips were substantially louder/clearer (`mean=0.1087`, `median=0.0857`) than mismatched clips (`mean=0.0666`, `median=0.0610`).

---

## 4. Inventory Reconciliation Summary

- **Combined unique source recordings:** `45` (S5.2) + `18` (S5.3) = **`63`** (`0` duplicates/overlap).
- **Recordings with accepted clips:** **`61`** (`2` S5.2 recordings had all occurrences rejected: `844424930946952-736-f.m4a` for duration `> 1 s`, and `844424931062325-736-f.m4a` for mutual overlap).
- **Total accepted clips:** **`64`** (`58` recordings × `1` clip + `3` recordings × `2` non-overlapping clips).

---

## 5. S5 Closure Recommendation

- **Recommendation: CLOSE S5 AND PROCEED TO S6 (Full Hindi Dataset Extraction) UPON HUMAN APPROVAL.**
- **Rationale:**
  1. Human listening already verified that the pilot clips contain their intended keywords with natural background noise.
  2. Technical pipeline (PyAV decoding, `uroman` + MMS-300M CUDA `float16` forced alignment, no-truncation & overlap guards, `16 kHz` mono PCM16 export) achieved `64 / 67` (`95.5%`) acceptance with `0` crashes and `< 0.9 GB` peak VRAM.
  3. The `whisper-small` mismatches are explained by 1.0 s context framing, Whisper repetition-loop hallucinations, and `span_rms` sensitivity — not forced-alignment failure.
