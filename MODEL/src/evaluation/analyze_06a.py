import csv
import pathlib
import re
import sys
import wave
import numpy as np
import pandas as pd
import tensorflow as tf

MODEL_DIR = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MODEL_DIR / "src" / "preprocessing"))

from frontend import compute_microfrontend, load_frontend_config

OUT_DIR = MODEL_DIR / "reports" / "s12_peripheral_06a_investigation"
WAV_DIR = OUT_DIR / "s12_peripheral_06a_pcm_captures"
WAV_DIR.mkdir(parents=True, exist_ok=True)
LOG_PATH = OUT_DIR / "s12_peripheral_06a_serial_log.txt"
TFLITE_PATH = MODEL_DIR / "models" / "int8" / "s10_bilingual_8class_int8.tflite"

LABELS = ["_silence_", "_unknown_", "stop", "no", "go", "बंद", "नहीं", "शुरू"]
TAG_TO_EXPECTED = {
    "quiet_room": "_silence_",
    "hello": "_unknown_",
    "stop": "stop",
    "no": "no",
    "go": "go",
    "band": "बंद",
    "nahi": "नहीं",
    "shuru": "शुरू",
}


def save_wav(path: pathlib.Path, pcm: np.ndarray):
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(pcm.astype("<i2").tobytes())


def parse_log(log_path: pathlib.Path):
    lines = log_path.read_text(encoding="utf-8-sig").splitlines()
    samples = []
    cur = None
    mode = None
    for ln in lines:
        s = ln.strip()
        m_start = re.match(r"SAMPLE_START tag=(\S+) rep=(\d+)", s)
        if m_start:
            cur = {"tag": m_start.group(1), "rep": int(m_start.group(2)), "fe_rows": [], "wav_vals": []}
            mode = None
            continue
        if cur is None:
            continue
        if s.startswith("AUDIO_STATS "):
            cur["audio_line"] = s
        elif s.startswith("SCORES "):
            cur["scores_line"] = s
        elif s == "FE_U16_START":
            mode = "FE"
        elif s == "FE_U16_END":
            mode = None
        elif s == "WAV_START":
            mode = "WAV"
        elif s == "WAV_END":
            mode = None
        elif s.startswith("SAMPLE_END "):
            samples.append(cur)
            cur = None
            mode = None
        elif mode == "FE" and s:
            cur["fe_rows"].append([int(x) for x in s.split(",")])
        elif mode == "WAV" and s:
            cur["wav_vals"].extend(int(x) for x in s.split(","))
    return samples


def main():
    cfg = load_frontend_config()
    interp = tf.lite.Interpreter(model_path=str(TFLITE_PATH))
    interp.allocate_tensors()
    in_det = interp.get_input_details()[0]
    out_det = interp.get_output_details()[0]
    in_scale, in_zp = float(in_det["quantization"][0]), int(in_det["quantization"][1])
    out_scale, out_zp = float(out_det["quantization"][0]), int(out_det["quantization"][1])

    parsed = parse_log(LOG_PATH)
    print(f"Parsed {len(parsed)} captures from {LOG_PATH.name}")

    audio_rows = []
    score_rows = []
    feat_rows = []

    for item in parsed:
        tag = item["tag"]
        rep = item["rep"]
        expected = TAG_TO_EXPECTED[tag]
        pcm = np.array(item["wav_vals"], dtype=np.int16)
        assert len(pcm) == 16000, f"{tag} rep {rep}: len={len(pcm)}"
        wav_name = f"{tag}_rep{rep}.wav"
        save_wav(WAV_DIR / wav_name, pcm)

        # Audio metrics + speech envelope timing (20 ms blocks)
        x = pcm.astype(np.float64)
        mean_dc = float(np.mean(x))
        x_ac = x - mean_dc
        rms = float(np.sqrt(np.mean(x ** 2)))
        ac_rms = float(np.sqrt(np.mean(x_ac ** 2)))
        peak = int(np.max(np.abs(x)))
        clip_pct = float(100.0 * np.mean((pcm == 32767) | (pcm == -32768)))
        zero_pct = float(100.0 * np.mean(pcm == 0))

        # Locate active speech span using 20ms block AC RMS (> max(250, 0.25*max_block_rms))
        blocks = x_ac.reshape(50, 320)
        b_rms = np.sqrt(np.mean(blocks ** 2, axis=1))
        thr = max(250.0, 0.25 * float(np.max(b_rms)))
        active = np.where(b_rms >= thr)[0]
        start_ms = int(active[0] * 20) if len(active) else -1
        end_ms = int((active[-1] + 1) * 20) if len(active) else -1
        edge_clipped = bool(len(active) and (active[0] == 0 or active[-1] == 49))

        audio_rows.append({
            "wav_file": wav_name,
            "tag": tag,
            "expected": expected,
            "rep": rep,
            "n_samples": len(pcm),
            "min": int(np.min(pcm)),
            "max": int(np.max(pcm)),
            "mean_dc": round(mean_dc, 4),
            "rms": round(rms, 4),
            "ac_rms": round(ac_rms, 4),
            "peak_abs": peak,
            "zero_pct": round(zero_pct, 4),
            "clip_pct": round(clip_pct, 4),
            "active_start_ms": start_ms,
            "active_end_ms": end_ms,
            "edge_touch": edge_clipped,
        })

        # Parse ESP32 scores
        m_sc = re.search(
            r"q=\[([-\d,]+)\] p=\[([\d.,]+)\] top1=(\d+)\(([^)]+)\) top2=(\d+)\(([^)]+)\) margin=([\d.]+) fe_ms=([\d.]+) inf_ms=([\d.]+)",
            item["scores_line"],
        )
        esp_q = [int(v) for v in m_sc.group(1).split(",")]
        esp_p = [float(v) for v in m_sc.group(2).split(",")]
        esp_top1 = int(m_sc.group(3))
        esp_top2 = int(m_sc.group(5))
        esp_margin = float(m_sc.group(7))
        fe_ms = float(m_sc.group(8))
        inf_ms = float(m_sc.group(9))

        # Python S7 MicroFrontend + TFLite INT8
        esp_u16 = np.array(item["fe_rows"], dtype=np.uint16)
        esp_f32 = esp_u16.astype(np.float32) * float(cfg["output_scale_factor"])
        py_f32 = compute_microfrontend(pcm, cfg)

        diff = np.abs(esp_f32 - py_f32)
        max_fe_diff = float(np.max(diff))
        mean_fe_diff = float(np.mean(diff))

        py_qin = np.clip(np.rint(py_f32 / in_scale) + in_zp, -128, 127).astype(np.int8)
        interp.set_tensor(in_det["index"], py_qin[None, :, :, None])
        interp.invoke()
        py_qout = interp.get_tensor(out_det["index"])[0].astype(int).tolist()
        py_p = [round((q - out_zp) * out_scale, 4) for q in py_qout]
        py_top1 = int(np.argmax(py_qout))

        feat_rows.append({
            "wav_file": wav_name,
            "tag": tag,
            "rep": rep,
            "esp_fe_mean": round(float(np.mean(esp_f32)), 4),
            "py_fe_mean": round(float(np.mean(py_f32)), 4),
            "esp_fe_std": round(float(np.std(esp_f32)), 4),
            "py_fe_std": round(float(np.std(py_f32)), 4),
            "max_abs_fe_diff": round(max_fe_diff, 6),
            "mean_abs_fe_diff": round(mean_fe_diff, 6),
            "esp_top1": LABELS[esp_top1],
            "py_top1": LABELS[py_top1],
            "pred_match": (esp_top1 == py_top1),
            "max_abs_qout_diff": int(np.max(np.abs(np.array(esp_q) - np.array(py_qout)))),
        })

        srow = {
            "wav_file": wav_name,
            "tag": tag,
            "expected": expected,
            "rep": rep,
            "esp_top1": LABELS[esp_top1],
            "esp_top1_prob": esp_p[esp_top1],
            "esp_top2": LABELS[esp_top2],
            "esp_top2_prob": esp_p[esp_top2],
            "margin": esp_margin,
            "expected_class_prob": esp_p[LABELS.index(expected)],
            "py_top1": LABELS[py_top1],
            "py_top1_prob": py_p[py_top1],
            "esp_correct_top1": (LABELS[esp_top1] == expected),
            "esp_accepted_065": (LABELS[esp_top1] == expected and esp_p[esp_top1] >= 0.65),
            "fe_ms": fe_ms,
            "inf_ms": inf_ms,
        }
        for c, lbl in enumerate(LABELS):
            srow[f"q_{c}"] = esp_q[c]
            srow[f"p_{c}"] = esp_p[c]
        score_rows.append(srow)

    df_audio = pd.DataFrame(audio_rows)
    df_score = pd.DataFrame(score_rows)
    df_feat = pd.DataFrame(feat_rows)

    df_audio.to_csv(OUT_DIR / "s12_peripheral_06a_audio_metrics.csv", index=False)
    df_score.to_csv(OUT_DIR / "s12_peripheral_06a_prediction_scores.csv", index=False)
    df_feat.to_csv(OUT_DIR / "s12_peripheral_06a_feature_comparison.csv", index=False)

    print("\n=== PYTHON VS ESP32 FRONTEND & PREDICTION COMPARISON ===")
    print("Global max_abs_fe_diff:", df_feat["max_abs_fe_diff"].max())
    print("Global mean_abs_fe_diff:", df_feat["mean_abs_fe_diff"].mean())
    print("ESP32 vs Python pred_match:", f"{df_feat['pred_match'].sum()}/{len(df_feat)}")
    print("Max |q_out_esp - q_out_py|:", df_feat["max_abs_qout_diff"].max())

    print("\n=== PER-CLASS SUMMARY ===")
    summary = df_score.groupby(["tag", "expected"], sort=False).agg(
        trials=("rep", "count"),
        correct_top1=("esp_correct_top1", "sum"),
        accepted_065=("esp_accepted_065", "sum"),
        mean_exp_prob=("expected_class_prob", "mean"),
        mean_top1_prob=("esp_top1_prob", "mean"),
    )
    print(summary.to_string())

    print("\n=== EDGE TOUCH / CLIPPING SUMMARY ===")
    print(df_audio.groupby("tag", sort=False)[["rms", "ac_rms", "peak_abs", "edge_touch"]].agg({"rms": "mean", "ac_rms": "mean", "peak_abs": "max", "edge_touch": "sum"}).to_string())


if __name__ == "__main__":
    main()
