# S12-PERIPHERAL-02B — INMP441 DC Offset & Frontend-Domain Signal Investigation

**Date:** 2026-12-06 | **Board:** ESP32-S3 N8R8 (`COM8`) | **GPIO:** `BCLK=4, WS=5, DOUT=6, L/R=GND`  
**Scope:** Offline diagnostic on existing S12-PERIPHERAL-02A recordings. No model, training output, or production firmware modified.

---

## 1. Input Recording Verification

All five WAV files in `D:\ESP_MODEL_TRAIN\reports\s12_peripheral_02a_controlled\` were verified:
- **Format:** `16,000 Hz`, `1` channel (mono), `16-bit` signed little-endian PCM (`PCM16`), `16,000` samples (`1.000 s`), `comptype=NONE`.
- **Integrity:** Every sample array matches the `WAV_START ... WAV_END` dumps in `inmp441_controlled_signal_log.txt` bit-for-bit (`log_exact_match=True` for all 5 files).

---

## 2. Recalculated Time-Domain Measurements (`float64` Intermediates)

| Recording | Group | Mean (DC) | Raw RMS | AC RMS (Mean-Subtracted) | Std Dev | Min | Max | Peak Abs | Zero % | Clip % |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `1_quiet_room.wav` | Silence | -480.84 | 672.95 | 470.80 | 470.80 | -1426 | 364 | 1426 | 0.0500% | 0.00% |
| `2_english_speech.wav` | Speech | -53.82 | 213.07 | 206.16 | 206.16 | -1076 | 555 | 1076 | 0.2437% | 0.00% |
| `3_hindi_speech.wav` | Speech | 136.04 | 334.40 | 305.47 | 305.47 | -1046 | 1230 | 1230 | 0.1625% | 0.00% |
| `4_quiet_room_2.wav` | Silence | -180.44 | 1213.90 | 1200.42 | 1200.42 | -9337 | 8856 | 9337 | 0.1063% | 0.00% |
| `5_speech_30cm.wav` | Speech | -23.61 | 129.37 | 127.19 | 127.19 | -681 | 374 | 681 | 0.2938% | 0.00% |

- **WAV-level Raw Speech/Silence RMS Ratio:** `225.61 / 943.43 = 0.2391x`
- **WAV-level AC (Mean-Subtracted) Speech/Silence RMS Ratio:** `212.94 / 835.61 = 0.2548x`
- **Key finding:** Subtracting only the 1-second scalar mean **does not** resolve the inversion, for two distinct reasons:
  1. `1_quiet_room.wav` contains a large **sub-Hz / 1–3 Hz baseline wander** (drifting from `+364` down to `-1426` within 1 s), leaving `AC RMS = 470.80` even after mean subtraction.
  2. `4_quiet_room_2.wav` contains **two real broadband acoustic bursts** (`100–350 ms`, `peak=9337` at `0.149 s`; and `720–1000 ms`, `peak=5247`), giving `AC RMS = 1200.42`.

![Time-Domain Raw vs Mean-Subtracted](plot_time_domain_raw_vs_ac.png)

---

## 3. Frequency-Domain Investigation (`rfft`, Unwindowed Parseval Energy Partition)

| Recording | Total MS Energy | DC (0 Hz) % | Near-DC (1–20 Hz) % | Below 125 Hz Total % | 125–7500 Hz % | 125–7500 Hz RMS | Above 7500 Hz % | Top AC Peaks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `1_quiet_room.wav` | 452,858.08 | 51.05% | 48.80% | **99.99%** | **0.01%** | **7.79** | 0.00% | `1 Hz (41.84%); 3 Hz (4.31%); 2 Hz (0.92%)` |
| `2_english_speech.wav` | 45,398.18 | 6.38% | 28.85% | 56.88% | 43.11% | **139.90** | 0.01% | `1 Hz (16.49%); 2 Hz (6.18%); 95 Hz (4.43%)` |
| `3_hindi_speech.wav` | 111,821.65 | 16.55% | 37.42% | 79.55% | 20.44% | **151.20** | 0.01% | `1 Hz (20.22%); 98 Hz (8.39%); 3 Hz (6.61%)` |
| `4_quiet_room_2.wav` | 1,473,561.48 | 2.21% | 8.65% | 11.04% | **87.96%** | **1138.49** | 1.00% | `2 Hz (3.39%); 1030 Hz (3.35%); 3492 Hz (2.29%)` |
| `5_speech_30cm.wav` | 16,735.77 | 3.33% | 34.09% | 60.70% | 39.29% | **81.09** | 0.01% | `2 Hz (7.75%); 9 Hz (5.43%); 10 Hz (5.02%)` |

- **DC & near-DC dominance in `1_quiet_room.wav`:** `99.99%` of total energy is `< 125 Hz` (`51.05%` at `0 Hz` + `48.80%` at `1–20 Hz`). In the `125–7500 Hz` speech passband, `1_quiet_room.wav` has an RMS of only **`7.79` LSB** — **10.4× to 19.4× quieter** than speech (`81.09` to `151.20` LSB, +20 to +26 dB).
- **Ambient transient in `4_quiet_room_2.wav`:** The `±50 ms` burst around `0.149 s` has `96.82%` of its energy in `125–7500 Hz` (only `1.60%` `< 125 Hz`), with harmonic/ringing peaks spaced ~`500 Hz` apart (`1030 Hz`, `1550 Hz`, `2100 Hz`, `2600 Hz`, `3492 Hz`). It is a **broadband acoustic transient**, not DC or low-frequency electrical interference.
- **Narrowband mains/clock interference:** No dominant `50 Hz` or `60 Hz` mains hum or high-frequency I2S clock spur appears in `1_quiet_room.wav`.

![Frequency-Domain Spectra](plot_frequency_spectra.png)

---

## 4. Exact S7 MicroFrontend Comparison (`49 × 40`, Unmodified PCM16)

Processed using `src.frontend.compute_microfrontend()` (`configs/frontend_and_training.json`: `sample_rate=16000`, `window_size=30`, `window_step=20`, `num_channels=40`, `lower_band_limit=125.0`, `upper_band_limit=7500.0`, `enable_pcan=True`, `pcan_strength=0.95`, `pcan_offset=80.0`, `gain_bits=21`, `enable_log=True`, `scale_shift=6`, `output_scale_factor=0.0390625`).

| Recording | Group | Mean | Std Dev | Min | Max | Median | P90 | L2 Energy Sum | Frame-Mean Range | Temporal Std |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `1_quiet_room.wav` | Silence | 7.5061 | 5.7046 | 0.00 | 20.1562 | 8.6719 | 14.7656 | 174,213.47 | 14.4209 | 3.8548 |
| `2_english_speech.wav` | Speech | 7.3087 | 7.8785 | 0.00 | 25.3516 | 5.1953 | 18.6719 | 226,354.78 | 19.5615 | 5.5847 |
| `3_hindi_speech.wav` | Speech | 7.6713 | 7.9515 | 0.00 | 25.1172 | 6.9141 | 18.5234 | 239,268.16 | 20.2744 | 6.0813 |
| `4_quiet_room_2.wav` | Silence | 6.8278 | 8.5587 | 0.00 | 25.7812 | 0.0000 | 19.5312 | 234,943.53 | 24.2598 | 7.3232 |
| `5_speech_30cm.wav` | Speech | 8.3996 | 7.6593 | 0.00 | 24.2188 | 9.2188 | 18.4023 | 253,269.67 | 18.5879 | 5.8454 |

- **Why `fe_mean` looks similar (`~7.3–8.4` vs `7.51`):** The S7 frontend applies **PCAN** (`enable_pcan=True`, `pcan_strength=0.95`, `pcan_offset=80.0`) + **Log** (`enable_log=True`), which acts as automatic gain control and raises stationary quiet-room noise floor toward ~`7.5`.
- **Measurable separation in S7 domain:** Comparing clean silence (`1_quiet_room.wav`) against all three speech recordings, speech exhibits clearly higher feature dispersion (`fe_std` `7.66–7.95` vs `5.70`), higher peak activation (`fe_max` `24.22–25.35` vs `20.16`), `+30% to +45%` higher L2 feature energy (`226k–253k` vs `174k`), `+45% to +58%` higher temporal modulation (`temporal_std` `5.58–6.08` vs `3.85`), and clear formant/syllable structure in the `49 × 40` spectrogram. `4_quiet_room_2.wav` also triggers strong `49 × 40` activations at frames `5–12` and `36–46` because its `125–7500 Hz` transient bursts are real in-band acoustic events.

![Exact S7 MicroFrontend Heatmaps](plot_s7_microfrontend_heatmaps.png)

---

## 5. Reconciliation of S12-PERIPHERAL-02A Aggregate Calculation

- **Root cause found:** `inmp441_controlled_signal_log.txt` starts with a UTF-8 BOM (`0xEF 0xBB 0xBF` before `COND 1_quiet_room WIN=0`). The S12-PERIPHERAL-02A report script opened the log with `encoding="utf-8"` instead of `encoding="utf-8-sig"`, causing `re.match` to fail on line 1 (`WIN=0`, `rms=952.80`).
- **Original (14-window buggy parse):**
  - `1_quiet_room` averaged only Win 1 & Win 2: `(694.19 + 672.95) / 2 = 683.57`.
  - `4_quiet_room_2` averaged Win 0–2: `(282.21 + 523.39 + 1213.90) / 3 = 673.17`.
  - Combined silence mean was computed as the **arithmetic mean of the two condition means**: `(683.57 + 673.1667) / 2 = 678.37` (a pooled 5-window mean would have been `677.33`).
- **Corrected (all 15 logged windows, `utf-8-sig`):**
  - `1_quiet_room` (3 windows): `(952.80 + 694.19 + 672.95) / 3 = 773.31`
  - `4_quiet_room_2` (3 windows): `(282.21 + 523.39 + 1213.90) / 3 = 673.17`
  - **Combined Silence Mean (both arithmetic mean of condition means and pooled 6-window mean):** **`723.24`**
  - **Combined Speech Mean (9 windows across 3 conditions):** **`278.86`**
  - **Corrected Raw Speech-to-Silence RMS Ratio:** **`0.3856x`** (vs `0.411x` reported).

---

## 6. Microphone Extraction Audit (`raw32 >> 16`)

Inspected `inmp441_controlled_test.ino`:
- **I2S config:** `I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO)` with `slot_mask = I2S_STD_SLOT_LEFT` and `L/R` tied to `GND` (Left channel).
- **INMP441 frame format:** Standard Philips I2S, 24-bit signed two's complement MSB-first with 1-BCLK delay, occupying bits `[31:8]` of the 32-bit `int32_t` DMA word (`bits [7:0]` zero-padded).
- **Extraction:** `(int16_t)(dma_buf[i] >> 16)` performs a signed arithmetic right shift by 16 bits on `int32_t`, preserving the sign bit (bit 31) and retaining the upper 16 bits `[31:16]` of the 24-bit audio word (dropping the lowest 8 noise/LSB bits).
- **Verification on captured samples:** Recorded waveforms show smooth symmetric oscillations around local baselines (`-1426` to `+1912` in speech/quiet, up to `-9337/+8856` on the transient), zero sign-wrap glitches, and clean `125–7500 Hz` speech harmonics (`~95–98 Hz` fundamental in `2_english_speech` / `3_hindi_speech`). **No extraction bug is present.**

---

## 7. Approval Gate Answers

1. **Does DC offset explain the raw RMS inversion?** **Partially (alongside low-frequency drift and an acoustic transient):** `0 Hz` DC offset + `1–20 Hz` sub-Hz baseline wander account for `99.99%` of `1_quiet_room.wav` energy (`raw_rms=672.95`), while `4_quiet_room_2.wav` (`raw_rms=1213.90`) was dominated by a real broadband acoustic transient (`87.96%` in `125–7500 Hz`, `peak=9337`).
2. **Do speech and silence become distinguishable after DC removal?** **Not by scalar mean subtraction alone** (because `1_quiet_room.wav` retains `1–3 Hz` drift `AC RMS = 470.80` and `4_quiet_room_2.wav` retains the transient `AC RMS = 1200.42`). However, removing `< 125 Hz` (band-limiting to `125–7500 Hz`) drops `1_quiet_room.wav` to **`7.79` RMS** vs **`81.09–151.20` RMS** for speech (**10.4×–19.4× separation**).
3. **Are speech and silence distinguishable in the exact S7 frontend domain?** **Yes, between clean silence and speech:** The S7 frontend (`125–7500 Hz` + PCAN + Log) completely rejects the `< 125 Hz` DC/drift of `1_quiet_room.wav` and shows clear differences in `49 × 40` L2 energy (`226k–253k` vs `174k`), feature std (`7.66–7.95` vs `5.70`), temporal modulation (`5.58–6.08` vs `3.85`), and formant structure. (`4_quiet_room_2.wav` still activates the frontend because its `1030–3492 Hz` transient is real in-band sound.)
4. **Is I2S PCM extraction correct?** **Yes.** `I2S_DATA_BIT_WIDTH_32BIT` + `I2S_STD_SLOT_LEFT` + `(int16_t)(dma_buf[i] >> 16)` is properly sign-extended and bit-aligned for the INMP441.
5. **Is any further hardware investigation needed?** **No blocking hardware issue.** Optionally, checking physical mic mounting/airflow shielding (to minimize breath/sub-Hz pressure drift) and repeating a clean `quiet_room_2` capture without a room transient can be done if desired, but **no production filter or I2S driver change is needed** before moving to the next approved stage.

---

### Deliverables
- Report: `inmp441_signal_quality_investigation.md`
- CSVs: `inmp441_time_domain_recalc.csv`, `inmp441_frequency_analysis.csv`, `inmp441_frontend_feature_analysis.csv`, `inmp441_corrected_rms_summary.csv`
- Script: `analyze_inmp441.py`
- Plots: `plot_time_domain_raw_vs_ac.png`, `plot_frequency_spectra.png`, `plot_s7_microfrontend_heatmaps.png`
