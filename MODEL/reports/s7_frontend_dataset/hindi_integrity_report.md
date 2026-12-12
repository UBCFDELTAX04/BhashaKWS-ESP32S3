# S7 — Hindi Dataset Integrity Report (All 8,766 Accepted Clips)

## 1. Manifest & File Consistency
- **Manifest rows:** 8,766
- **WAV files on disk:** 8,766
- **Missing on disk:** 0
- **Extra unindexed WAVs on disk:** 0

## 2. Speaker-Disjoint Split Leakage Check
- `train ∩ val`: **0**
- `train ∩ test`: **0**
- `val ∩ test`: **0**
- **Status:** **PASS (0 leakage)**

## 3. Audio Integrity Checks (8,766 WAVs)
- **Sample rate != 16,000 Hz:** 0
- **Channel count != 1 (mono):** 0
- **Sample count != 16,000:** 0
- **Non-finite samples (NaN/Inf):** 0
- **Zero-RMS clips:** 0
- **Clips with peak >= 0.999 (full-scale/near-clipping):** 61 (0.70%)
- **RMS (min / p5 / median / p95 / max):** 0.00367 / 0.02033 / 0.06470 / 0.16923 / 0.31529
- **Peak (min / median / max):** 0.02258 / 0.32062 / 1.00000
