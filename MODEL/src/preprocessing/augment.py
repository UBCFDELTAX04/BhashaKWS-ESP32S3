import numpy as np


def time_shift_pcm16(
    pcm: np.ndarray,
    max_shift_ms: float = 100.0,
    sr: int = 16000,
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    """Shift 1D PCM16 waveform deterministically up to +-max_shift_ms with zero-padding."""
    rng = rng or np.random.default_rng()
    max_samples = int(round(max_shift_ms * sr / 1000.0))
    shift = int(rng.integers(-max_samples, max_samples + 1))
    if shift == 0:
        return pcm.copy()
    out = np.zeros_like(pcm)
    if shift > 0:
        out[shift:] = pcm[:-shift]
    else:
        out[:shift] = pcm[-shift:]
    return out


def mix_background_noise_pcm16(
    pcm: np.ndarray,
    noise_pcm: np.ndarray,
    snr_db: float,
) -> np.ndarray:
    """Mix a 1D PCM16 noise segment into pcm at the target SNR (dB)."""
    if noise_pcm.shape[0] != pcm.shape[0]:
        raise ValueError("Noise segment length must match pcm length")
    sig_f = pcm.astype(np.float32)
    noi_f = noise_pcm.astype(np.float32)
    sig_rms = float(np.sqrt(np.mean(sig_f ** 2)))
    noi_rms = float(np.sqrt(np.mean(noi_f ** 2)))
    if noi_rms < 1e-8 or sig_rms < 1e-8:
        return pcm.copy()
    target_noi_rms = sig_rms / (10.0 ** (snr_db / 20.0))
    scaled_noi = noi_f * (target_noi_rms / noi_rms)
    mixed = np.clip(np.round(sig_f + scaled_noi), -32768, 32767).astype(np.int16)
    return mixed


def apply_gain_jitter_pcm16(
    pcm: np.ndarray,
    min_db: float = -6.0,
    max_db: float = 6.0,
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    """Apply random gain jitter in [min_db, max_db] to PCM16 waveform."""
    rng = rng or np.random.default_rng()
    gain_db = float(rng.uniform(min_db, max_db))
    gain = 10.0 ** (gain_db / 20.0)
    scaled = np.clip(np.round(pcm.astype(np.float32) * gain), -32768, 32767).astype(np.int16)
    return scaled


def spec_augment(
    features: np.ndarray,
    freq_mask_max: int = 6,
    num_freq_masks: int = 1,
    time_mask_max: int = 8,
    num_time_masks: int = 1,
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    """Apply SpecAugment-style frequency and time masking to (T, F) features."""
    rng = rng or np.random.default_rng()
    out = features.copy()
    t_len, f_len = out.shape
    fill_val = float(out.mean())

    for _ in range(num_freq_masks):
        w = int(rng.integers(0, freq_mask_max + 1))
        if w > 0 and w < f_len:
            f0 = int(rng.integers(0, f_len - w + 1))
            out[:, f0 : f0 + w] = fill_val

    for _ in range(num_time_masks):
        w = int(rng.integers(0, time_mask_max + 1))
        if w > 0 and w < t_len:
            t0 = int(rng.integers(0, t_len - w + 1))
            out[t0 : t0 + w, :] = fill_val

    return out
