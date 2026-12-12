import json
import pathlib
import numpy as np
import pandas as pd
import soundfile as sf

from augment import (
    apply_gain_jitter_pcm16,
    mix_background_noise_pcm16,
    spec_augment,
    time_shift_pcm16,
)
from frontend import compute_microfrontend, load_frontend_config


def load_pcm16_wav(path: str | pathlib.Path) -> np.ndarray:
    data, sr = sf.read(str(path), dtype="int16")
    if sr != 16000 or data.ndim != 1 or data.shape[0] != 16000:
        raise ValueError(f"Invalid clip {path}: sr={sr}, shape={data.shape}")
    return data


def featurize_clip(
    pcm: np.ndarray,
    is_training: bool,
    aug_cfg: dict,
    fe_cfg: dict,
    rng: np.random.Generator,
    noise_pool: list[np.ndarray] | None = None,
) -> np.ndarray:
    """Convert 1.0s PCM16 waveform to (49, 40) MicroFrontend features.

    Augmentation is strictly restricted to is_training=True.
    """
    wav = pcm
    if is_training:
        wav = time_shift_pcm16(wav, max_shift_ms=float(aug_cfg["time_shift_ms"]), rng=rng)
        if noise_pool and rng.random() < float(aug_cfg["noise_mix_prob"]):
            n_src = noise_pool[int(rng.integers(0, len(noise_pool)))]
            start = int(rng.integers(0, max(1, len(n_src) - 16000 + 1)))
            n_seg = n_src[start : start + 16000]
            snr = float(rng.uniform(aug_cfg["noise_snr_db_min"], aug_cfg["noise_snr_db_max"]))
            wav = mix_background_noise_pcm16(wav, n_seg, snr_db=snr)
        wav = apply_gain_jitter_pcm16(
            wav,
            min_db=float(aug_cfg["gain_jitter_db_min"]),
            max_db=float(aug_cfg["gain_jitter_db_max"]),
            rng=rng,
        )

    feats = compute_microfrontend(wav, fe_cfg)
    if is_training:
        sa = aug_cfg["spec_augment"]
        feats = spec_augment(
            feats,
            freq_mask_max=int(sa["freq_mask_max_width"]),
            num_freq_masks=int(sa["num_freq_masks"]),
            time_mask_max=int(sa["time_mask_max_width"]),
            num_time_masks=int(sa["num_time_masks"]),
            rng=rng,
        )
    return feats


def check_split_disjoint(df: pd.DataFrame) -> None:
    tr = set(df.loc[df["assigned_split"] == "train", "speaker_id"])
    va = set(df.loc[df["assigned_split"] == "val", "speaker_id"])
    te = set(df.loc[df["assigned_split"] == "test", "speaker_id"])
    if (tr & va) or (tr & te) or (va & te):
        raise RuntimeError("Speaker leakage detected across splits!")
