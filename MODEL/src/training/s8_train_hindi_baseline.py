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
from dataset_pipeline import check_split_disjoint, featurize_clip, load_pcm16_wav
from frontend import compute_microfrontend

CFG_PATH = MODEL_DIR / "configs" / "frontend_and_training.json"
HI_CSV = MODEL_DIR / "manifests" / "hindi_accepted_clips.csv"
AUX_CSV = MODEL_DIR / "manifests" / "s8_aux_clips.csv"
BG_DIR = DATA_DIR / "raw" / "speech_commands_v0.02" / "_background_noise_"

MODEL_OUT = MODEL_DIR / "models" / "fp32" / "s8_hindi_baseline.keras"
REP_DIR = MODEL_DIR / "reports" / "s8_hindi_baseline"

SEED = 59185
NAHI_TRAIN_CAP = 1500
BATCH_SIZE = 64
EPOCHS = 25


def cap_speaker_stratified(df: pd.DataFrame, target_n: int, seed: int) -> pd.DataFrame:
    if len(df) <= target_n:
        return df.copy()
    # Group rare single-sample speakers into -999 so StratifiedShuffleSplit never fails
    vc = df["speaker_id"].value_counts()
    strat_col = df["speaker_id"].where(df["speaker_id"].map(vc) >= 2, -999)
    sss = StratifiedShuffleSplit(n_splits=1, train_size=target_n, random_state=seed)
    idx, _ = next(sss.split(df, strat_col))
    return df.iloc[idx].copy()


class TrainAugSequence(tf.keras.utils.Sequence):
    def __init__(self, pcms, labels, aug_cfg, fe_cfg, noise_pool, batch_size, seed):
        super().__init__()
        self.pcms = pcms
        self.labels = labels
        self.aug_cfg = aug_cfg
        self.fe_cfg = fe_cfg
        self.noise_pool = noise_pool
        self.batch_size = batch_size
        self.rng = np.random.default_rng(seed)
        self.indices = np.arange(len(pcms))
        self.on_epoch_end()

    def __len__(self):
        return int(np.ceil(len(self.pcms) / self.batch_size))

    def on_epoch_end(self):
        self.rng.shuffle(self.indices)

    def __getitem__(self, idx):
        b_idx = self.indices[idx * self.batch_size : (idx + 1) * self.batch_size]
        x_batch = np.empty((len(b_idx), 49, 40, 1), dtype=np.float32)
        y_batch = np.empty((len(b_idx),), dtype=np.int32)
        for j, i in enumerate(b_idx):
            feats = featurize_clip(
                self.pcms[i],
                is_training=True,
                aug_cfg=self.aug_cfg,
                fe_cfg=self.fe_cfg,
                rng=self.rng,
                noise_pool=self.noise_pool,
            )
            x_batch[j, :, :, 0] = feats
            y_batch[j] = self.labels[i]
        return x_batch, y_batch


def build_dscnn(num_classes: int = 5) -> tf.keras.Model:
    inputs = tf.keras.Input(shape=(49, 40, 1), name="microfrontend")
    x = tf.keras.layers.Conv2D(32, (3, 3), strides=(2, 2), padding="same", use_bias=False)(inputs)
    x = tf.keras.layers.BatchNormalization()(x)
    x = tf.keras.layers.ReLU()(x)

    for filters, stride in ((32, 1), (48, 2), (48, 1)):
        x = tf.keras.layers.DepthwiseConv2D((3, 3), strides=(stride, stride), padding="same", use_bias=False)(x)
        x = tf.keras.layers.BatchNormalization()(x)
        x = tf.keras.layers.ReLU()(x)
        x = tf.keras.layers.Conv2D(filters, (1, 1), padding="same", use_bias=False)(x)
        x = tf.keras.layers.BatchNormalization()(x)
        x = tf.keras.layers.ReLU()(x)

    x = tf.keras.layers.GlobalAveragePooling2D()(x)
    x = tf.keras.layers.Dropout(0.25)(x)
    outputs = tf.keras.layers.Dense(num_classes, activation="softmax", name="probs")(x)
    return tf.keras.Model(inputs, outputs, name="s8_dscnn_hindi_5class")


def main():
    t0 = time.perf_counter()
    np.random.seed(SEED)
    tf.keras.utils.set_random_seed(SEED)

    MODEL_OUT.parent.mkdir(parents=True, exist_ok=True)
    REP_DIR.mkdir(parents=True, exist_ok=True)

    cfg = json.loads(CFG_PATH.read_text(encoding="utf-8"))
    labels = cfg["labels_5class_hindi_baseline"]
    label_to_idx = {l: i for i, l in enumerate(labels)}
    fe_cfg = cfg["microfrontend"]
    aug_cfg = cfg["augmentation_train_only"]

    hi_df = pd.read_csv(HI_CSV)[["clip_id", "clip_path", "canonical_keyword", "assigned_split", "speaker_id"]].rename(
        columns={"canonical_keyword": "label"}
    )
    aux_df = pd.read_csv(AUX_CSV)[["clip_id", "clip_path", "label", "assigned_split", "speaker_id"]]
    all_df = pd.concat([hi_df, aux_df], ignore_index=True)

    # Verify zero speaker leakage across all Hindi speech rows (speaker_id >= 0)
    check_split_disjoint(all_df[all_df["speaker_id"] >= 0])

    # Apply train-only balancing: retain बंद (317) & शुरू (823), cap नहीं at 1500
    train_raw = all_df[all_df["assigned_split"] == "train"].copy()
    nahi_tr = train_raw[train_raw["label"] == "नहीं"]
    nahi_capped = cap_speaker_stratified(nahi_tr, NAHI_TRAIN_CAP, SEED)
    train_df = pd.concat(
        [train_raw[train_raw["label"] != "नहीं"], nahi_capped],
        ignore_index=True,
    ).sort_values("clip_id").reset_index(drop=True)

    val_df = all_df[all_df["assigned_split"] == "val"].sort_values("clip_id").reset_index(drop=True)
    test_df = all_df[all_df["assigned_split"] == "test"].sort_values("clip_id").reset_index(drop=True)

    print("Train counts:", train_df["label"].value_counts().to_dict())
    print("Val counts:", val_df["label"].value_counts().to_dict())
    print("Test counts:", test_df["label"].value_counts().to_dict())

    # Load train noise pool (first 4 bg files, matching s8_prepare_aux_clips.py)
    bg_files = sorted(BG_DIR.glob("*.wav"))[:4]
    noise_pool = [sf.read(str(p), dtype="int16")[0] for p in bg_files]

    # Load train PCM16 waveforms
    train_pcms = [load_pcm16_wav(p) for p in train_df["clip_path"]]
    train_y = np.array([label_to_idx[l] for l in train_df["label"]], dtype=np.int32)

    # Precompute clean (unaugmented) features for val and test
    def precompute_clean(df_part):
        x = np.empty((len(df_part), 49, 40, 1), dtype=np.float32)
        for i, p in enumerate(df_part["clip_path"]):
            x[i, :, :, 0] = compute_microfrontend(load_pcm16_wav(p), fe_cfg)
        y = np.array([label_to_idx[l] for l in df_part["label"]], dtype=np.int32)
        return x, y

    x_val, y_val = precompute_clean(val_df)
    x_test, y_test = precompute_clean(test_df)

    # Gentle smoothed class weights: sqrt(median_count / count_c)
    counts = np.bincount(train_y, minlength=len(labels)).astype(np.float32)
    med_c = float(np.median(counts))
    raw_w = np.sqrt(med_c / counts)
    raw_w = raw_w / raw_w.mean()
    class_weights = {i: float(round(w, 4)) for i, w in enumerate(raw_w)}
    print("Gentle class weights:", {labels[i]: w for i, w in class_weights.items()})

    model = build_dscnn(len(labels))
    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=1e-3),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )
    param_count = int(model.count_params())

    train_seq = TrainAugSequence(train_pcms, train_y, aug_cfg, fe_cfg, noise_pool, BATCH_SIZE, SEED)
    callbacks = [
        tf.keras.callbacks.ModelCheckpoint(
            str(MODEL_OUT), monitor="val_loss", save_best_only=True, verbose=0
        ),
        tf.keras.callbacks.ReduceLROnPlateau(
            monitor="val_loss", factor=0.5, patience=4, min_lr=1e-5, verbose=1
        ),
        tf.keras.callbacks.EarlyStopping(
            monitor="val_loss", patience=8, restore_best_weights=True, verbose=1
        ),
    ]

    hist = model.fit(
        train_seq,
        validation_data=(x_val, y_val),
        epochs=EPOCHS,
        class_weight=class_weights,
        callbacks=callbacks,
        verbose=2,
    )

    hist_df = pd.DataFrame(hist.history)
    hist_df.insert(0, "epoch", np.arange(1, len(hist_df) + 1))
    hist_df.to_csv(REP_DIR / "training_history.csv", index=False)

    # Evaluate best restored model on val & test
    val_loss, val_acc = model.evaluate(x_val, y_val, verbose=0)
    test_loss, test_acc = model.evaluate(x_test, y_test, verbose=0)
    y_pred = np.argmax(model.predict(x_test, verbose=0), axis=1)

    cm = confusion_matrix(y_test, y_pred, labels=list(range(len(labels))))
    cm_df = pd.DataFrame(cm, index=labels, columns=labels)
    cm_df.to_csv(REP_DIR / "test_confusion_matrix.csv", encoding="utf-8-sig")

    rep_dict = classification_report(y_test, y_pred, target_names=labels, output_dict=True, zero_division=0)
    rep_rows = []
    for k in labels + ["macro avg", "weighted avg"]:
        d = rep_dict[k]
        rep_rows.append({
            "class": k,
            "precision": round(d["precision"], 4),
            "recall": round(d["recall"], 4),
            "f1": round(d["f1-score"], 4),
            "support": int(d["support"]),
        })
    pd.DataFrame(rep_rows).to_csv(REP_DIR / "test_per_class_metrics.csv", index=False, encoding="utf-8-sig")

    # Per-speaker accuracy on Hindi test speakers (speaker_id >= 0)
    test_eval = test_df.copy()
    test_eval["y_true"] = y_test
    test_eval["y_pred"] = y_pred
    test_eval["correct"] = (test_eval["y_true"] == test_eval["y_pred"]).astype(int)

    spk_eval = (
        test_eval[test_eval["speaker_id"] >= 0]
        .groupby("speaker_id")
        .agg(clips=("correct", "count"), accuracy=("correct", "mean"))
        .reset_index()
        .sort_values("accuracy")
    )
    spk_eval["accuracy"] = spk_eval["accuracy"].round(4)
    spk_eval.to_csv(REP_DIR / "test_per_speaker_accuracy.csv", index=False)

    # False activations: _silence_ or _unknown_ predicted as one of the 3 keywords (idx 2, 3, 4)
    non_kw = test_eval[test_eval["label"].isin(["_silence_", "_unknown_"])]
    false_act = non_kw[non_kw["y_pred"].isin([2, 3, 4])]
    sil_fa = int((test_eval[test_eval["label"] == "_silence_"]["y_pred"].isin([2, 3, 4])).sum())
    unk_fa = int((test_eval[test_eval["label"] == "_unknown_"]["y_pred"].isin([2, 3, 4])).sum())

    model_size_kb = MODEL_OUT.stat().st_size / 1024.0
    total_time = time.perf_counter() - t0

    best_idx = int(hist_df["val_loss"].idxmin())
    best_row = hist_df.iloc[best_idx]

    md = [
        "# S8 — Hindi-Only 5-Class Baseline Report",
        "",
        "## 1. Training Configuration & Model Size",
        f"- **Model:** `s8_dscnn_hindi_5class` (FP32 `.keras`, `{param_count:,}` parameters, `{model_size_kb:.1f} KB` on disk)",
        f"- **Frontend:** Identical TFLite Micro `audio_microfrontend_op` (`49x40`, `float32`)",
        f"- **Seed:** `{SEED}` | **Epochs run:** `{len(hist_df)}` (best epoch `{int(best_row['epoch'])}`)",
        f"- **Total runtime:** `{total_time:.1f} s`",
        f"- **Gentle class weights:** `{ {labels[i]: w for i, w in class_weights.items()} }`",
        "",
        "## 2. Loss & Accuracy Summary",
        f"- **Best epoch train loss / acc:** `{best_row['loss']:.4f}` / `{best_row['accuracy']:.4f}`",
        f"- **Best epoch val loss / acc:** `{val_loss:.4f}` / `{val_acc:.4f}`",
        f"- **Test loss / acc (`{len(test_df):,}` clips):** `{test_loss:.4f}` / **`{test_acc:.4f}`**",
        "",
        "## 3. Test Per-Class Metrics",
        "",
        "| Class | Precision | Recall | F1 | Support |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for r in rep_rows:
        md.append(f"| `{r['class']}` | {r['precision']:.4f} | {r['recall']:.4f} | {r['f1']:.4f} | {r['support']} |")

    md.extend([
        "",
        "## 4. False Activations & Per-Speaker Summary",
        f"- **False activations on `_silence_` (`80` test clips):** `{sil_fa}` (`{sil_fa/80*100:.2f}%`)",
        f"- **False activations on `_unknown_` (`200` test clips):** `{unk_fa}` (`{unk_fa/200*100:.2f}%`)",
        f"- **Total non-target false activations:** `{len(false_act)} / {len(non_kw)}` (`{len(false_act)/len(non_kw)*100:.2f}%`)",
        f"- **Test speaker accuracy (`{len(spk_eval)}` speakers):** min `{spk_eval['accuracy'].min():.4f}`, median `{spk_eval['accuracy'].median():.4f}`, max `{spk_eval['accuracy'].max():.4f}`",
        "",
        "*Note: This is a Hindi-only FP32 pipeline baseline, not deployment-ready (no English classes, no INT8 quantisation, no continuous-stream false-alarms/hr).* ",
    ])
    (REP_DIR / "s8_baseline_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    print(f"=== S8 COMPLETE in {total_time:.1f}s ===")
    print(f"Params: {param_count:,} | Size: {model_size_kb:.1f} KB | Val acc: {val_acc:.4f} | Test acc: {test_acc:.4f}")


if __name__ == "__main__":
    main()
