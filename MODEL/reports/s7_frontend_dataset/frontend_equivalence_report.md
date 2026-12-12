# S7 — Frontend Equivalence & Numerical Comparison Report

## 1. Frozen Training & ESP32-S3 TFLite Micro Frontend Configuration
- **Sample rate:** `16000 Hz`, **Duration:** `1.0 s` (`16,000` `int16` samples)
- **Window:** `30 ms` (`480` samples), **Step:** `20 ms` (`320` samples), **Output shape:** `[49, 40]`
- **Mel filterbank:** `40` channels, `[125.0, 7500.0] Hz`
- **Noise reduction & PCAN:** `smoothing_bits=10`, `even=0.025`, `odd=0.06`, `enable_pcan=True`, `pcan_strength=0.95`, `pcan_offset=80.0`, `gain_bits=21`
- **Log & scaling:** `enable_log=True`, `scale_shift=6`, `out_scale=1`, `output_scale_factor=0.0390625` (`uint16 * 0.0390625 -> float32`)

## 2. Numerical Comparison Results (20 Hindi Clips)
- **MicroFrontend vs Reference TFLite Micro Op (`audio_microfrontend_op`):**
  - Shapes observed: `[(49, 40)]`
  - Value range: `[0.0000, 25.9766]`
  - Determinism MaxAbsError: **`0.000000e+00`** (exact `0.0` — training uses the exact TFLite Micro C++ op directly)
- **MicroFrontend vs Standard Float Log-Mel (`tf.signal` STFT + Mel):**
  - Mean Absolute Error (MAE): **`9.4659`** (range `7.5397` – `11.3946`)
  - Max Absolute Error: **`26.1091`**
  - **Systematic discrepancies:** Standard Log-Mel omits integer Hann/FFT scaling, 2-band noise reduction, PCAN auto-gain control, and `scale_shift` log scaling, producing completely different dynamic ranges and spectral envelopes. Therefore, standard `librosa`/`tf.signal` Log-Mel is **not** equivalent and must **not** be used.
