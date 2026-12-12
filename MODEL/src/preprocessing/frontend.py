import json
import pathlib
import numpy as np
import tensorflow as tf
from tensorflow.lite.experimental.microfrontend.python.ops import audio_microfrontend_op

MODEL_DIR = pathlib.Path(__file__).resolve().parents[2]
DEFAULT_CFG_PATH = MODEL_DIR / "configs" / "frontend_and_training.json"


def load_frontend_config(cfg_path: pathlib.Path = DEFAULT_CFG_PATH) -> dict:
    return json.loads(cfg_path.read_text(encoding="utf-8"))["microfrontend"]


def compute_microfrontend(pcm_int16: np.ndarray, cfg: dict | None = None) -> np.ndarray:
    """Compute ESP32-S3 TFLite Micro-equivalent filterbank features.

    Args:
        pcm_int16: 1D numpy int16 array of length 16000 (1.0s @ 16 kHz).
        cfg: Optional microfrontend config dict.

    Returns:
        2D float32 numpy array of shape (49, 40) scaled by output_scale_factor (1/256 * 10 = 0.0390625).
    """
    if cfg is None:
        cfg = load_frontend_config()

    arr = np.asarray(pcm_int16)
    if arr.ndim != 1 or arr.shape[0] != 16000:
        raise ValueError(f"Expected 1D array of 16000 samples, got {arr.shape}")
    if arr.dtype != np.int16:
        raise TypeError(f"Expected int16 waveform, got {arr.dtype}")

    tensor_i16 = tf.convert_to_tensor(arr, dtype=tf.int16)
    u16_feats = audio_microfrontend_op.audio_microfrontend(
        tensor_i16,
        sample_rate=int(cfg["sample_rate"]),
        window_size=int(cfg["window_size"]),
        window_step=int(cfg["window_step"]),
        num_channels=int(cfg["num_channels"]),
        upper_band_limit=float(cfg["upper_band_limit"]),
        lower_band_limit=float(cfg["lower_band_limit"]),
        smoothing_bits=int(cfg["smoothing_bits"]),
        even_smoothing=float(cfg["even_smoothing"]),
        odd_smoothing=float(cfg["odd_smoothing"]),
        min_signal_remaining=float(cfg["min_signal_remaining"]),
        enable_pcan=bool(cfg["enable_pcan"]),
        pcan_strength=float(cfg["pcan_strength"]),
        pcan_offset=float(cfg["pcan_offset"]),
        gain_bits=int(cfg["gain_bits"]),
        enable_log=bool(cfg["enable_log"]),
        scale_shift=int(cfg["scale_shift"]),
        left_context=int(cfg["left_context"]),
        right_context=int(cfg["right_context"]),
        frame_stride=int(cfg["frame_stride"]),
        zero_padding=bool(cfg["zero_padding"]),
        out_scale=int(cfg["out_scale"]),
        out_type=tf.uint16,
    )
    scale = float(cfg["output_scale_factor"])
    return u16_feats.numpy().astype(np.float32) * scale
