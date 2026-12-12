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
from sklearn.model_selection import StratifiedShuffleSplit

MODEL_DIR = pathlib.Path(__file__).resolve().parents[2]
DATA_DIR = pathlib.Path(os.environ.get("BHASHAKWS_DATA_DIR", str(MODEL_DIR / "dataset")))
sys.path.insert(0, str(MODEL_DIR / "src" / "preprocessing"))
from dataset_pipeline import check_split_disjoint, featurize_clip
from frontend import compute_microfrontend

FE_CFG_PATH = MODEL_DIR / "configs" / "frontend_and_training.json"
S9_CFG_PATH = MODEL_DIR / "configs" / "s9_bilingual_config.json"

HI_CSV = MODEL_DIR / "manifests" / "hindi_accepted_clips.csv"
AUX_CSV = MODEL_DIR / "manifests" / "s8_aux_clips.csv"
SC_DIR = DATA_DIR / "raw" / "speech_commands_v0.02"
BG_DIR = SC_DIR / "_background_noise_"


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


def cap_speaker_stratified(df: pd.DataFrame, target_n: int, seed: int) -> pd.DataFrame:
    if len(df) <= target_n:
        return df.copy()
    vc = df["speaker_id"].value_counts()
    strat_col = df["speaker_id"].astype(str).where(df["speaker_id"].map(vc) >= 2, "__RARE__")
    sss = StratifiedShuffleSplit(n_splits=1, train_size=target_n, random_state=seed)
    idx, _ = next(sss.split(df, strat_col))
    return df.iloc[idx].copy()


def build_english_rows(seed: int, caps: dict) -> pd.DataFrame:
    val_set = set((SC_DIR / "validation_list.txt").read_text(encoding="utf-8").splitlines())
    test_set = set((SC_DIR / "testing_list.txt").read_text(encoding="utf-8").splitlines())
    rng = np.random.default_rng(seed)

    target_en = {"stop", "no", "go"}
    rows_target = []
    unk_buckets = {"train": [], "val": [], "test": []}

    for folder in sorted(SC_DIR.iterdir()):
        if not folder.is_dir() or folder.name == "_background_noise_":
            continue
        wname = folder.name
        for wav in sorted(folder.glob("*.wav")):
            rel = f"{wname}/{wav.name}"
            sp = "val" if rel in val_set else ("test" if rel in test_set else "train")
            spk_hash = wav.name.split("_nohash_")[0]
            if wname in target_en:
                rows_target.append({
                    "clip_id": f"en_{sp}_{wname}_{wav.stem}",
                    "clip_path": str(wav),
                    "label": wname,
                    "source_lang": "en",
                    "assigned_split": sp,
                    "speaker_id": f"en_{spk_hash}",
                })
            else:
                unk_buckets[sp].append((str(wav), wname, spk_hash, wav.stem))

    df_t = pd.DataFrame(rows_target)
    # Verify English speaker-hash disjointness
    for sp1, sp2 in (("train", "val"), ("train", "test"), ("val", "test")):
        s1 = set(df_t.loc[df_t["assigned_split"] == sp1, "speaker_id"])
        s2 = set(df_t.loc[df_t["assigned_split"] == sp2, "speaker_id"])
        assert len(s1 & s2) == 0, f"English speaker leakage {sp1} vs {sp2}: {len(s1 & s2)}"

    # Cap English targets in train only (val & test preserved untouched)
    kept = [df_t[df_t["assigned_split"] != "train"]]
    for wname in sorted(target_en):
        sub = df_t[(df_t["assigned_split"] == "train") & (df_t["label"] == wname)]
        kept.append(cap_speaker_stratified(sub, int(caps[wname]), seed))
    df_t_final = pd.concat(kept, ignore_index=True)

    # Sample English non-target _unknown_ strictly excluding stop, no, go
    unk_rows = []
    for sp, quota in (("train", int(caps["en_unknown"])), ("val", 250), ("test", 300)):
        pool = unk_buckets[sp]
        idx = rng.choice(len(pool), size=quota, replace=False)
        for j, i in enumerate(idx):
            p, wname, spk_hash, stem = pool[i]
            unk_rows.append({
                "clip_id": f"en_{sp}_unk_{wname}_{j:04d}",
                "clip_path": p,
                "label": "_unknown_",
                "source_lang": "en",
                "assigned_split": sp,
                "speaker_id": f"en_{spk_hash}",
            })
    return pd.concat([df_t_final, pd.DataFrame(unk_rows)], ignore_index=True)


class BalancedBilingualSequence(tf.keras.utils.Sequence):
    def __init__(self, pcms, labels, num_classes, aug_cfg, fe_cfg, noise_pool, batch_size, steps, seed):
        super().__init__()
        self.pcms = pcms
        self.labels = labels
        self.num_classes = num_classes
        self.aug_cfg = aug_cfg
        self.fe_cfg = fe_cfg
        self.noise_pool = noise_pool
        self.batch_size = batch_size
        self.steps = steps
        self.rng = np.random.default_rng(seed)
        self.class_indices = [np.where(labels == c)[0] for c in range(num_classes)]
        self.per_class = batch_size // num_classes  # 64 // 8 = 8 per class

    def __len__(self):
        return self.steps

    def __getitem__(self, idx):
        chosen = []
        for c in range(self.num_classes):
            pool = self.class_indices[c]
            picks = self.rng.choice(pool, size=self.per_class, replace=(len(pool) < self.per_class))
            chosen.extend(picks.tolist())
        self.rng.shuffle(chosen)

        x = np.empty((len(chosen), 49, 40, 1), dtype=np.float32)
        y = np.empty((len(chosen),), dtype=np.int32)
        for j, i in enumerate(chosen):
            x[j, :, :, 0] = featurize_clip(
                self.pcms[i], True, self.aug_cfg, self.fe_cfg, self.rng, self.noise_pool
            )
            y[j] = self.labels[i]
        return x, y


def build_dscnn_s9(num_classes: int = 8) -> tf.keras.Model:
    """Compact INT8-compatible DS-CNN (~37.6k params) adopted from S8.1 Exp 4."""
    inputs = tf.keras.Input(shape=(49, 40, 1), name="microfrontend")
    x = tf.keras.layers.Conv2D(64, (3, 3), strides=(2, 2), padding="same", use_bias=False)(inputs)
    x = tf.keras.layers.BatchNormalization()(x)
    x = tf.keras.layers.ReLU()(x)

    for filters, stride in ((64, 1), (96, 2), (96, 1), (112, 1)):
        x = tf.keras.layers.DepthwiseConv2D((3, 3), strides=(stride, stride), padding="same", use_bias=False)(x)
        x = tf.keras.layers.BatchNormalization()(x)
        x = tf.keras.layers.ReLU()(x)
        x = tf.keras.layers.Conv2D(filters, (1, 1), padding="same", use_bias=False)(x)
        x = tf.keras.layers.BatchNormalization()(x)
        x = tf.keras.layers.ReLU()(x)

    x = tf.keras.layers.GlobalAveragePooling2D()(x)
    x = tf.keras.layers.Dropout(0.30)(x)
    outputs = tf.keras.layers.Dense(num_classes, activation="softmax", name="probs")(x)
    return tf.keras.Model(inputs, outputs, name="s9_dscnn_bilingual_8class")


def main():
    t0 = time.perf_counter()
    fe_full = json.loads(FE_CFG_PATH.read_text(encoding="utf-8"))
    s9_cfg = json.loads(S9_CFG_PATH.read_text(encoding="utf-8"))
    seed = int(s9_cfg["seed"])
    np.random.seed(seed)
    tf.keras.utils.set_random_seed(seed)

    labels = s9_cfg["labels"]
    label_to_idx = {l: i for i, l in enumerate(labels)}
    fe_cfg = fe_full["microfrontend"]
    aug_cfg = fe_full["augmentation_train_only"]

    model_out = pathlib.Path(s9_cfg["paths"]["model_out"])
    rep_dir = pathlib.Path(s9_cfg["paths"]["reports_dir"])
    manifest_out = pathlib.Path(s9_cfg["paths"]["manifest_out"])
    model_out.parent.mkdir(parents=True, exist_ok=True)
    rep_dir.mkdir(parents=True, exist_ok=True)

    # 1. Hindi targets (speaker-disjoint from S6)
    hi_df = pd.read_csv(HI_CSV)[["clip_id", "clip_path", "canonical_keyword", "assigned_split", "speaker_id"]].rename(
        columns={"canonical_keyword": "label"}
    )
    hi_df["source_lang"] = "hi"
    check_split_disjoint(hi_df)

    # Cap Hindi नहीं in train only
    hi_kept = [hi_df[hi_df["assigned_split"] != "train"]]
    hi_tr = hi_df[hi_df["assigned_split"] == "train"]
    hi_kept.append(hi_tr[hi_tr["label"] != "नहीं"])
    hi_kept.append(cap_speaker_stratified(hi_tr[hi_tr["label"] == "नहीं"], int(s9_cfg["train_caps"]["नहीं"]), seed))
    hi_final = pd.concat(hi_kept, ignore_index=True)

    # 2. Auxiliary _silence_ + Hindi _unknown_ from S8
    aux_df = pd.read_csv(AUX_CSV)[["clip_id", "clip_path", "label", "assigned_split", "speaker_id"]]
    aux_df["source_lang"] = aux_df["label"].map(lambda l: "bg" if l == "_silence_" else "hi")

    # 3. English targets + non-target _unknown_
    en_df = build_english_rows(seed, s9_cfg["train_caps"])

    full_df = pd.concat([hi_final, aux_df, en_df], ignore_index=True)
    # Verify no duplicate clip_paths
    assert full_df["clip_path"].nunique() == len(full_df), "Duplicate clip_path detected!"
    full_df.to_csv(manifest_out, index=False, encoding="utf-8-sig")

    # Save dataset accounting
    acct = pd.crosstab(full_df["label"], full_df["assigned_split"])
    acct.to_csv(rep_dir / "dataset_accounting.csv", encoding="utf-8-sig")
    print("=== S9 DATASET ACCOUNTING ===")
    print(acct)

    tr_df = full_df[full_df["assigned_split"] == "train"].sort_values("clip_id").reset_index(drop=True)
    va_df = full_df[full_df["assigned_split"] == "val"].sort_values("clip_id").reset_index(drop=True)
    te_df = full_df[full_df["assigned_split"] == "test"].sort_values("clip_id").reset_index(drop=True)

    bg_files = sorted(BG_DIR.glob("*.wav"))[:4]
    noise_pool = [sf.read(str(p), dtype="int16")[0] for p in bg_files]

    print("Loading train PCM16 waveforms and precomputing clean val/test MicroFrontend features...")
    tr_pcms = [load_pcm16_pad_trim(p) for p in tr_df["clip_path"]]
    tr_y = np.array([label_to_idx[l] for l in tr_df["label"]], dtype=np.int32)

    def precompute_clean(df_part):
        x = np.empty((len(df_part), 49, 40, 1), dtype=np.float32)
        for i, p in enumerate(df_part["clip_path"]):
            x[i, :, :, 0] = compute_microfrontend(load_pcm16_pad_trim(p), fe_cfg)
        y = np.array([label_to_idx[l] for l in df_part["label"]], dtype=np.int32)
        return x, y

    x_val, y_val = precompute_clean(va_df)
    x_test, y_test = precompute_clean(te_df)

    tr_cfg = s9_cfg["training"]
    cw = {label_to_idx[k]: float(v) for k, v in tr_cfg["moderate_class_weights"].items()}

    model = build_dscnn_s9(len(labels))
    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=float(tr_cfg["learning_rate"])),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )
    param_count = int(model.count_params())

    # Document model architecture
    arch_lines = [
        "# S9 — Model Architecture & TensorFlow Lite Micro Op Profile",
        "",
        f"- **Model name:** `{model.name}`",
        f"- **Total parameters:** `{param_count:,}`",
        "- **Layers:**",
        "",
        "| Layer | Output Shape | Params |",
        "| --- | --- | ---: |",
    ]
    for lyr in model.layers:
        arch_lines.append(f"| `{lyr.name}` ({lyr.__class__.__name__}) | `{lyr.output.shape}` | {lyr.count_params():,} |")
    arch_lines.extend([
        "",
        "- **Expected TFLite Micro Ops (`MicroMutableOpResolver`):** `CONV_2D`, `DEPTHWISE_CONV_2D`, `MEAN` (GlobalAveragePooling2D), `FULLY_CONNECTED`, `SOFTMAX`, `RESHAPE` (fused BatchNorm + ReLU).",
    ])
    (rep_dir / "model_architecture_report.md").write_text("\n".join(arch_lines) + "\n", encoding="utf-8")

    train_seq = BalancedBilingualSequence(
        tr_pcms, tr_y, len(labels), aug_cfg, fe_cfg, noise_pool,
        int(tr_cfg["batch_size"]), int(tr_cfg["steps_per_epoch"]), seed
    )
    cbs = [
        tf.keras.callbacks.ModelCheckpoint(str(model_out), monitor="val_loss", save_best_only=True, verbose=0),
        tf.keras.callbacks.ReduceLROnPlateau(monitor="val_loss", factor=0.5, patience=5, min_lr=1e-5, verbose=1),
        tf.keras.callbacks.EarlyStopping(monitor="val_loss", patience=12, restore_best_weights=True, verbose=1),
    ]

    hist = model.fit(
        train_seq,
        validation_data=(x_val, y_val),
        epochs=int(tr_cfg["epochs"]),
        class_weight=cw,
        callbacks=cbs,
        verbose=2,
    )
    hist_df = pd.DataFrame(hist.history)
    hist_df.insert(0, "epoch", np.arange(1, len(hist_df) + 1))
    hist_df.to_csv(rep_dir / "training_history.csv", index=False)

    # Final evaluation on validation-selected best checkpoint
    best_model = tf.keras.models.load_model(str(model_out))
    val_loss, val_acc = best_model.evaluate(x_val, y_val, verbose=0)
    test_loss, test_acc = best_model.evaluate(x_test, y_test, verbose=0)
    y_pred = np.argmax(best_model.predict(x_test, verbose=0), axis=1)

    cm = confusion_matrix(y_test, y_pred, labels=list(range(len(labels))))
    pd.DataFrame(cm, index=labels, columns=labels).to_csv(rep_dir / "test_confusion_matrix.csv", encoding="utf-8-sig")

    rep = classification_report(y_test, y_pred, target_names=labels, output_dict=True, zero_division=0)
    rep_rows = []
    for k in labels + ["macro avg", "weighted avg"]:
        d = rep[k]
        rep_rows.append({
            "class": k,
            "precision": round(d["precision"], 4),
            "recall": round(d["recall"], 4),
            "f1": round(d["f1-score"], 4),
            "support": int(d["support"]),
        })
    pd.DataFrame(rep_rows).to_csv(rep_dir / "test_per_class_metrics.csv", index=False, encoding="utf-8-sig")

    # Per-speaker evaluation (Hindi speakers + English speakers)
    te_eval = te_df.copy()
    te_eval["y_true"] = y_test
    te_eval["y_pred"] = y_pred
    te_eval["correct"] = (te_eval["y_true"] == te_eval["y_pred"]).astype(int)

    hi_spk_eval = (
        te_eval[te_eval["source_lang"] == "hi"]
        .groupby("speaker_id")
        .agg(clips=("correct", "count"), accuracy=("correct", "mean"))
        .reset_index()
        .sort_values("accuracy")
    )
    hi_spk_eval["accuracy"] = hi_spk_eval["accuracy"].round(4)
    hi_spk_eval.to_csv(rep_dir / "test_hindi_speaker_accuracy.csv", index=False)

    # English vs Hindi target accuracy
    en_kw = te_eval[te_eval["label"].isin(["stop", "no", "go"])]
    hi_kw = te_eval[te_eval["label"].isin(["बंद", "नहीं", "शुरू"])]
    sil_df = te_eval[te_eval["label"] == "_silence_"]
    unk_df = te_eval[te_eval["label"] == "_unknown_"]
    sil_fa = int((sil_df["y_pred"] >= 2).sum())
    unk_fa = int((unk_df["y_pred"] >= 2).sum())

    model_kb = model_out.stat().st_size / 1024.0
    total_time = time.perf_counter() - t0
    best_row = hist_df.iloc[int(hist_df["val_loss"].idxmin())]

    summary = [
        "# S9 — Unified Bilingual 8-Class Evaluation Report",
        "",
        f"- **Model:** `{model.name}` (`{param_count:,}` params, `{model_kb:.1f} KB` FP32 `.keras`)",
        f"- **Best epoch:** `{int(best_row['epoch'])}` / `{len(hist_df)}` | **Training time:** `{total_time:.1f} s`",
        f"- **Val loss / acc:** `{val_loss:.4f}` / `{val_acc:.4f}`",
        f"- **Test loss / acc (`{len(te_df):,}` clips):** `{test_loss:.4f}` / **`{test_acc:.4f}`**",
        f"- **Test Macro F1:** **`{rep['macro avg']['f1-score']:.4f}`** | **Weighted F1:** `{rep['weighted avg']['f1-score']:.4f}`",
        f"- **English target accuracy (`stop/no/go`, `n={len(en_kw)}`):** `{en_kw['correct'].mean():.4f}`",
        f"- **Hindi target accuracy (`बंद/नहीं/शुरू`, `n={len(hi_kw)}`):** `{hi_kw['correct'].mean():.4f}`",
        f"- **Silence false activations (`n={len(sil_df)}`):** `{sil_fa}` (`{sil_fa/len(sil_df)*100:.2f}%`)",
        f"- **`_unknown_` false activations (`n={len(unk_df)}`):** `{unk_fa}` (`{unk_fa/len(unk_df)*100:.2f}%`)",
        f"- **Hindi test speaker accuracy (`{len(hi_spk_eval)}` speakers):** min `{hi_spk_eval['accuracy'].min():.4f}`, median `{hi_spk_eval['accuracy'].median():.4f}`, max `{hi_spk_eval['accuracy'].max():.4f}`",
    ]
    (rep_dir / "s9_evaluation_report.md").write_text("\n".join(summary) + "\n", encoding="utf-8")

    print(f"\n=== S9 COMPLETE in {total_time:.1f}s ===")
    print(f"Params: {param_count:,} | Size: {model_kb:.1f} KB | Val acc: {val_acc:.4f} | Test acc: {test_acc:.4f} | Macro F1: {rep['macro avg']['f1-score']:.4f}")


if __name__ == "__main__":
    main()
