import json
import os
import pathlib
import sys
import time

os.environ["TF_CPP_MIN_LOG_LEVEL"] = "2"

import numpy as np
import pandas as pd
import soundfile as sf
import tensorflow as tf
from sklearn.metrics import classification_report, confusion_matrix

MODEL_DIR = pathlib.Path(__file__).resolve().parents[2]
DATA_DIR = pathlib.Path(os.environ.get("BHASHAKWS_DATA_DIR", str(MODEL_DIR / "dataset")))
sys.path.insert(0, str(MODEL_DIR / "src" / "preprocessing"))
from dataset_pipeline import featurize_clip
from frontend import compute_microfrontend

FE_CFG_PATH = MODEL_DIR / "configs" / "frontend_and_training.json"
S9_CFG_PATH = MODEL_DIR / "configs" / "s9_bilingual_config.json"
MANIFEST_CSV = MODEL_DIR / "manifests" / "s9_bilingual_dataset_manifest.csv"
FP32_MODEL_PATH = MODEL_DIR / "models" / "fp32" / "s9_bilingual_8class.keras"
BG_DIR = DATA_DIR / "raw" / "speech_commands_v0.02" / "_background_noise_"

INT8_DIR = MODEL_DIR / "models" / "int8"
REP_DIR = MODEL_DIR / "reports" / "s10_int8_quantisation"
INT8_TFLITE_PATH = INT8_DIR / "s10_bilingual_8class_int8.tflite"

SEED = 59185
REP_PER_CLASS = 100  # 800 total representative samples (train only)


def load_pcm16_pad_trim(path: str | pathlib.Path) -> np.ndarray:
    data, sr = sf.read(str(path), dtype="int16")
    if sr != 16000 or data.ndim != 1:
        raise ValueError(f"Invalid audio {path}: sr={sr}, shape={data.shape}")
    if len(data) == 16000:
        return data
    if len(data) > 16000:
        st = (len(data) - 16000) // 2
        return data[st : st + 16000]
    pad_total = 16000 - len(data)
    left = pad_total // 2
    right = pad_total - left
    return np.pad(data, (left, right), mode="constant", constant_values=0)


def main():
    t0 = time.perf_counter()
    INT8_DIR.mkdir(parents=True, exist_ok=True)
    REP_DIR.mkdir(parents=True, exist_ok=True)

    fe_full = json.loads(FE_CFG_PATH.read_text(encoding="utf-8"))
    s9_cfg = json.loads(S9_CFG_PATH.read_text(encoding="utf-8"))
    labels = s9_cfg["labels"]
    label_to_idx = {l: i for i, l in enumerate(labels)}
    fe_cfg = fe_full["microfrontend"]
    aug_cfg = fe_full["augmentation_train_only"]

    df = pd.read_csv(MANIFEST_CSV)
    tr_df = df[df["assigned_split"] == "train"].copy()
    te_df = df[df["assigned_split"] == "test"].sort_values("clip_id").reset_index(drop=True)

    # 1. Build deterministic, train-only, all-8-class representative dataset (800 samples: 400 clean + 400 augmented)
    rng = np.random.default_rng(SEED)
    bg_files = sorted(BG_DIR.glob("*.wav"))[:4]
    noise_pool = [sf.read(str(p), dtype="int16")[0] for p in bg_files]

    rep_samples = []
    rep_meta = []
    for cls in labels:
        sub = tr_df[tr_df["label"] == cls].sort_values("clip_id")
        picks = rng.choice(len(sub), size=REP_PER_CLASS, replace=False)
        for k, idx in enumerate(picks):
            r = sub.iloc[idx]
            pcm = load_pcm16_pad_trim(r["clip_path"])
            use_aug = (k >= REP_PER_CLASS // 2)
            feats = featurize_clip(pcm, use_aug, aug_cfg, fe_cfg, rng, noise_pool)
            rep_samples.append(feats.reshape(1, 49, 40, 1).astype(np.float32))
            rep_meta.append({"label": cls, "clip_id": r["clip_id"], "augmented": use_aug})

    rep_cfg_info = {
        "seed": SEED,
        "source_split": "train_only",
        "samples_per_class": REP_PER_CLASS,
        "total_samples": len(rep_samples),
        "clean_half": len(rep_samples) // 2,
        "augmented_half": len(rep_samples) // 2,
    }
    (REP_DIR / "representative_dataset_config.json").write_text(json.dumps(rep_cfg_info, indent=2), encoding="utf-8")

    def representative_dataset_gen():
        for s in rep_samples:
            yield [s]

    # 2. Load FP32 model (read-only) and convert to full-integer INT8
    fp32_model = tf.keras.models.load_model(str(FP32_MODEL_PATH))
    converter = tf.lite.TFLiteConverter.from_keras_model(fp32_model)
    converter.optimizations = [tf.lite.Optimize.DEFAULT]
    converter.representative_dataset = representative_dataset_gen
    converter.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS_INT8]
    converter.inference_input_type = tf.int8
    converter.inference_output_type = tf.int8

    tflite_bytes = converter.convert()
    INT8_TFLITE_PATH.write_bytes(tflite_bytes)
    print(f"Converted INT8 model saved: {INT8_TFLITE_PATH} ({len(tflite_bytes)/1024:.2f} KB)")

    # 3. Inspect TFLite interpreter tensors & ops
    interp = tf.lite.Interpreter(model_path=str(INT8_TFLITE_PATH))
    interp.allocate_tensors()
    in_det = interp.get_input_details()[0]
    out_det = interp.get_output_details()[0]
    tensor_details = interp.get_tensor_details()
    ops_details = interp._get_ops_details()

    in_scale, in_zp = in_det["quantization"]
    out_scale, out_zp = out_det["quantization"]

    op_names = sorted(set(op["op_name"] for op in ops_details))
    tensor_dtypes = pd.Series([str(np.dtype(t["dtype"])) for t in tensor_details]).value_counts().to_dict()

    # TFLite Micro compatibility mapping
    tflm_supported = {
        "CONV_2D", "DEPTHWISE_CONV_2D", "FULLY_CONNECTED", "MEAN",
        "SOFTMAX", "RESHAPE", "QUANTIZE", "DEQUANTIZE", "PAD"
    }
    unsupported_ops = [op for op in op_names if op not in tflm_supported]

    meta_lines = [
        "# S10 — INT8 Quantisation Metadata & Operator Compatibility Report",
        "",
        f"- **FP32 model size:** `{FP32_MODEL_PATH.stat().st_size / 1024:.2f} KB`",
        f"- **INT8 `.tflite` size:** **`{len(tflite_bytes) / 1024:.2f} KB`**",
        f"- **Input tensor:** `shape={tuple(in_det['shape'])}`, `dtype={np.dtype(in_det['dtype'])}`, `scale={in_scale:.8f}`, `zero_point={in_zp}`",
        f"- **Output tensor:** `shape={tuple(out_det['shape'])}`, `dtype={np.dtype(out_det['dtype'])}`, `scale={out_scale:.8f}`, `zero_point={out_zp}`",
        f"- **All tensor dtypes:** `{tensor_dtypes}`",
        f"- **Total operator nodes:** `{len(ops_details)}`",
        f"- **Unique operators (`MicroMutableOpResolver` list):** `{op_names}`",
        f"- **Unsupported / Flex / Float-fallback ops:** `{unsupported_ops}`",
        "",
        "## MicroFrontend -> INT8 Model Interface",
        f"1. Compute S7 MicroFrontend (`49 x 40` `uint16` * `0.0390625` -> `float32`).",
        f"2. Quantise to INT8 input: `q = round(x_float / {in_scale:.8f}) + ({in_zp})`, clamped to `[-128, 127]` (`int8`).",
        f"3. Dequantise INT8 output: `p = (q_out - ({out_zp})) * {out_scale:.8f}`.",
    ]
    (REP_DIR / "quantisation_and_operator_report.md").write_text("\n".join(meta_lines) + "\n", encoding="utf-8")

    # 4. Host-side verification on identical held-out test set (3,357 clips)
    x_test = np.empty((len(te_df), 49, 40, 1), dtype=np.float32)
    for i, p in enumerate(te_df["clip_path"]):
        x_test[i, :, :, 0] = compute_microfrontend(load_pcm16_pad_trim(p), fe_cfg)
    y_test = np.array([label_to_idx[l] for l in te_df["label"]], dtype=np.int32)

    fp32_probs = fp32_model.predict(x_test, batch_size=128, verbose=0)
    fp32_pred = np.argmax(fp32_probs, axis=1)

    int8_probs = np.empty_like(fp32_probs, dtype=np.float32)
    x_test_q = np.clip(np.round(x_test / in_scale) + in_zp, -128, 127).astype(np.int8)

    in_idx = in_det["index"]
    out_idx = out_det["index"]
    for i in range(len(te_df)):
        interp.set_tensor(in_idx, x_test_q[i : i + 1])
        interp.invoke()
        q_out = interp.get_tensor(out_idx)[0]
        int8_probs[i] = (q_out.astype(np.float32) - out_zp) * out_scale

    int8_pred = np.argmax(int8_probs, axis=1)

    prob_diff = np.abs(fp32_probs - int8_probs)
    mean_prob_diff = float(np.mean(prob_diff))
    max_prob_diff = float(np.max(prob_diff))
    pred_agreement = float(np.mean(fp32_pred == int8_pred))

    fp32_rep = classification_report(y_test, fp32_pred, target_names=labels, output_dict=True, zero_division=0)
    int8_rep = classification_report(y_test, int8_pred, target_names=labels, output_dict=True, zero_division=0)

    cm_int8 = confusion_matrix(y_test, int8_pred, labels=list(range(len(labels))))
    pd.DataFrame(cm_int8, index=labels, columns=labels).to_csv(REP_DIR / "int8_test_confusion_matrix.csv", encoding="utf-8-sig")

    comp_rows = []
    for k in labels + ["macro avg", "weighted avg"]:
        f_d, i_d = fp32_rep[k], int8_rep[k]
        comp_rows.append({
            "class": k,
            "fp32_prec": round(f_d["precision"], 4),
            "int8_prec": round(i_d["precision"], 4),
            "fp32_recall": round(f_d["recall"], 4),
            "int8_recall": round(i_d["recall"], 4),
            "recall_delta": round(i_d["recall"] - f_d["recall"], 4),
            "fp32_f1": round(f_d["f1-score"], 4),
            "int8_f1": round(i_d["f1-score"], 4),
            "f1_delta": round(i_d["f1-score"] - f_d["f1-score"], 4),
            "support": int(f_d["support"]),
        })
    pd.DataFrame(comp_rows).to_csv(REP_DIR / "fp32_vs_int8_metrics.csv", index=False, encoding="utf-8-sig")

    fp32_acc = float(np.mean(fp32_pred == y_test))
    int8_acc = float(np.mean(int8_pred == y_test))

    summary_lines = [
        "# S10 — INT8 Quantisation & Host Verification Report",
        "",
        f"- **FP32 Accuracy / Macro F1:** `{fp32_acc:.4f}` / `{fp32_rep['macro avg']['f1-score']:.4f}`",
        f"- **INT8 Accuracy / Macro F1:** **`{int8_acc:.4f}`** / **`{int8_rep['macro avg']['f1-score']:.4f}`**",
        f"- **Accuracy Delta (INT8 - FP32):** `{int8_acc - fp32_acc:+.4f}`",
        f"- **Macro F1 Delta (INT8 - FP32):** `{int8_rep['macro avg']['f1-score'] - fp32_rep['macro avg']['f1-score']:+.4f}`",
        f"- **Argmax Prediction Agreement (FP32 vs INT8):** `{pred_agreement:.4f}`",
        f"- **Mean / Max Probability Diff (`|p_fp32 - p_int8|`):** `{mean_prob_diff:.5f}` / `{max_prob_diff:.5f}`",
        f"- **INT8 Model Size:** `{len(tflite_bytes)/1024:.2f} KB` (vs FP32 `.keras` `{FP32_MODEL_PATH.stat().st_size/1024:.2f} KB`)",
        f"- **Required TFLM Ops:** `{op_names}` (Unsupported: `{unsupported_ops}`)",
        "",
        "## Per-Class Recall & F1 Comparison",
        "",
        "| Class | FP32 Recall | INT8 Recall | Recall Δ | FP32 F1 | INT8 F1 | F1 Δ |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in comp_rows:
        summary_lines.append(
            f"| `{r['class']}` | {r['fp32_recall']:.4f} | {r['int8_recall']:.4f} | {r['recall_delta']:+.4f} | {r['fp32_f1']:.4f} | {r['int8_f1']:.4f} | {r['f1_delta']:+.4f} |"
        )
    (REP_DIR / "s10_final_report.md").write_text("\n".join(summary_lines) + "\n", encoding="utf-8")

    print(f"=== S10 COMPLETE in {time.perf_counter() - t0:.1f}s ===")
    print(f"FP32 acc: {fp32_acc:.4f} | INT8 acc: {int8_acc:.4f} | Macro F1: {fp32_rep['macro avg']['f1-score']:.4f} -> {int8_rep['macro avg']['f1-score']:.4f}")
    print(f"Ops: {op_names} | Unsupported: {unsupported_ops}")


if __name__ == "__main__":
    main()
