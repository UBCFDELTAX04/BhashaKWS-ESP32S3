# Dataset Download & Preparation Instructions

Raw datasets are **not** bundled in this repository. Firmware users do **not** need these datasets.

---

## 1. Google Speech Commands v0.02 (English + Background Noise)

- **Publisher:** Google / Pete Warden
- **Official Hugging Face URL:** https://huggingface.co/datasets/google/speech_commands
- **Configuration / Version:** `v0.02` (35 words, 16 kHz mono WAV; official `validation_list.txt` and `testing_list.txt` used unchanged)
- **Target Classes Used:** `stop`, `no`, `go`, other words sampled into `_unknown_`, `_background_noise_` used for `_silence_` and noise augmentation.
- **License:** **CC BY 4.0** (attribution required)
- **Access Requirements:** Public, no gating.
- **Citation:**
  ```bibtex
  @article{speechcommandsv2,
    author  = {Warden, Pete},
    title   = {Speech Commands: A Dataset for Limited-Vocabulary Speech Recognition},
    journal = {arXiv preprint arXiv:1804.03209},
    year    = {2018},
    url     = {https://arxiv.org/abs/1804.03209}
  }
  ```
- **Expected Local Structure:** `data/raw/speech_commands_v0.02/` (containing word folders, `_background_noise_/`, `validation_list.txt`, `testing_list.txt`).
- **Preparation Script:** `MODEL/src/preprocessing/s3_extract_speech_commands.py` (verifies SHA-256 of official split lists during extraction).

---

## 2. AI4Bharat Kathbath (Hindi)

- **Publisher:** AI4Bharat
- **Official Hugging Face URL:** https://huggingface.co/datasets/ai4bharat/Kathbath
- **Subset / Shards Used:** `hindi/train-00000-of-00032.parquet` .. `00031` (~16 GB) and `hindi/valid-00000-of-00002.parquet` .. `00001` (~0.6 GB). Audio is `.m4a` (AAC) sentence-level recordings.
- **Important Split Note:** All 20 validation speakers in Kathbath also appear in `train`. This project pools `train + valid` and re-splits strictly by `speaker_id` (`70/15/15`, gender-stratified, `seed=59185`) to prevent speaker leakage. See `MODEL/manifests/hindi_speaker_split.csv`.
- **Target Classes Used:** Canonical whole-token matching (Unicode NFC): `बंद` (variants `बंद`, `बन्द`), `नहीं` (`नहीं`, `नही`), `शुरू` (`शुरू`). Non-target words sampled for `_unknown_`.
- **License:** **CC BY 4.0** (attribution required)
- **Access Requirements:** **Gated dataset on Hugging Face.** You must log in to Hugging Face, visit the dataset page directly, accept the authors' terms and conditions, and authenticate locally (`huggingface-cli login`) before running download scripts. Never commit your HF token.
- **Citation:**
  ```bibtex
  @misc{javed2022indicsuperb,
    title  = {IndicSUPERB: A Speech Processing Universal Performance Benchmark for Indian languages},
    author = {Javed, Tahir and Bhogale, Kaushal Santosh and Raman, Abhigyan and Kunchukuttan, Anoop and Kumar, Pratyush and Khapra, Mitesh M.},
    year   = {2022},
    url    = {https://arxiv.org/abs/2208.11761}
  }
  ```
- **Expected Local Structure:** `data/raw/kathbath_hindi/hindi/*.parquet`.
- **Preparation & Extraction Scripts:**
  1. `MODEL/src/preprocessing/s6_download_and_split.py`
  2. `MODEL/src/preprocessing/s6_extract_hindi_clips.py` (uses `MahmoudAshraf/mms-300m-1130-forced-aligner` — note **CC BY-NC 4.0** license!)
  3. `MODEL/src/preprocessing/s8_prepare_aux_clips.py`

---

## 3. Redistribution & Provenance Notice

- Do **not** assume identical redistribution terms across datasets, forced-alignment models, trained weights, and user recordings.
- The forced aligner `MahmoudAshraf/mms-300m-1130-forced-aligner` is licensed **CC BY-NC 4.0** (non-commercial). Verify compatibility before any commercial use.
- Verify dataset integrity against the metadata manifests in `MODEL/manifests/` (`hindi_speaker_split.csv`, `hindi_accepted_clips.csv`, `s9_bilingual_dataset_manifest.csv`).
