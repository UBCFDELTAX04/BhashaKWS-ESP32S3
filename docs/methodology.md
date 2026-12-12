# Methodology

## 1. Unified Bilingual Formulation
Instead of separate language-ID and keyword models, one **8-class DS-CNN** (`37,576` parameters) classifies:
- Auxiliary: `_silence_`, `_unknown_`
- English: `stop`, `no`, `go`
- Hindi: `बंद` (stop/off), `नहीं` (no), `शुरू` (start/go)

## 2. Dataset Construction & Leakage Prevention
- **English:** Google Speech Commands v0.02 (`CC BY 4.0`). Official `validation_list.txt` and `testing_list.txt` preserved unchanged.
- **Hindi:** AI4Bharat Kathbath (`CC BY 4.0`, gated). Because all 20 validation speakers also appear in Kathbath's train split, `train + valid` were pooled and re-split strictly by `speaker_id` (`70/15/15`, gender-stratified, `seed=59185`).
- **Hindi Word Alignment:** Forced alignment using `ctc-forced-aligner==0.3.0` (`MahmoudAshraf/mms-300m-1130-forced-aligner`, **CC BY-NC 4.0**) over NFC-normalized whole Devanagari tokens (`बंद`/`बन्द`, `नहीं`/`नही`, `शुरू`).
- **Clip Format:** `16 kHz`, mono, PCM16, `1.0 s` (`16,000` samples), word centered with surrounding audio, deterministic pad/trim, no loudness normalization.

## 3. Feature Extraction Parity
Both training (TensorFlow `audio_microfrontend_op`) and firmware (TFLM `FrontendConfig`) use identical parameters from `MODEL/configs/frontend_and_training.json`:
- `sample_rate=16000`, `window_size=30 ms`, `window_step=20 ms`, `num_channels=40`
- `lower_band_limit=125.0 Hz`, `upper_band_limit=7500.0 Hz`
- Noise reduction: `smoothing_bits=10`, `even_smoothing=0.025`, `odd_smoothing=0.06`, `min_signal_remaining=0.05`
- PCAN: enabled, `strength=0.95`, `offset=80.0`, `gain_bits=21`
- Log scaling: enabled, `scale_shift=6`, output scaled by `0.0390625` → shape `(49, 40)`

## 4. Training & Augmentation (Train Only)
- Time shift `±100 ms`, background noise mixing (`p=0.8`, `5–15 dB` SNR), gain jitter `±6 dB`, SpecAugment (`1` freq mask max width `6`, `1` time mask max width `8`).
- Balanced batch sampling + moderate class weights (`बंद=1.3`, `_unknown_=1.1`, `शुरू=1.05`, others `1.0`), `batch_size=64`, `80` steps/epoch, `45` epochs, `lr=0.001` (best epoch `38`).

## 5. Post-Training Full-Integer INT8 Quantization
- Representative dataset: `800` train-only clips (`100/class`, `seed=59185`).
- Verified TFLM ops: `CONV_2D`, `DEPTHWISE_CONV_2D`, `FULLY_CONNECTED`, `MEAN`, `SOFTMAX` (zero unsupported ops).
