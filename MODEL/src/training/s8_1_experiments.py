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

MODEL_DIR_ROOT = pathlib.Path(__file__).resolve().parents[2]
DATA_DIR = pathlib.Path(os.environ.get("BHASHAKWS_DATA_DIR", str(MODEL_DIR_ROOT / "dataset")))
sys.path.insert(0, str(MODEL_DIR_ROOT / "src" / "preprocessing"))
from dataset_pipeline import check_split_disjoint, featurize_clip, load_pcm16_wav
from frontend import compute_microfrontend

CFG_PATH = MODEL_DIR_ROOT / "configs" / "frontend_and_training.json"
HI_CSV = MODEL_DIR_ROOT / "manifests" / "hindi_accepted_clips.csv"
AUX_CSV = MODEL_DIR_ROOT / "manifests" / "s8_aux_clips.csv"
SC_DIR = DATA_DIR / "raw" / "speech_commands_v0.02"
BG_DIR = SC_DIR / "_background_noise_"

MODEL_DIR = MODEL_DIR_ROOT / "models" / "fp32" / "s8_1"
REP_DIR = MODEL_DIR_ROOT / "reports" / "s8_1_hindi_experiments"

SEED = 59185
NAHI_TRAIN_CAP = 1500
BATCH_SIZE = 64
EPOCHS = 35
FORBIDDEN_EN = {"stop", "no", "go", "_background_noise_"}


def cap_speaker_stratified(df: pd.DataFrame, target_n: int, seed: int) -> pd.DataFrame:
    if len(df) <= target_n:
        return df.copy()
    vc = df["speaker_id"].value_counts()
    strat_col = df["speaker_id"].where(df["speaker_id"].map(vc) >= 2, -999)
    sss = StratifiedShuffleSplit(n_splits=1, train_size=target_n, random_state=seed)
    idx, _ = next(sss.split(df, strat_col))
    return df.iloc[idx].copy()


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


def sample_en_nontarget_unknown(seed: int, n_tr=1000, n_va=150, n_te=200) -> pd.DataFrame:
    val_set = set((SC_DIR / "validation_list.txt").read_text(encoding="utf-8").splitlines())
    test_set = set((SC_DIR / "testing_list.txt").read_text(encoding="utf-8").splitlines())
    rng = np.random.default_rng(seed)

    buckets = {"train": [], "val": [], "test": []}
    for folder in sorted(SC_DIR.iterdir()):
        if not folder.is_dir() or folder.name in FORBIDDEN_EN:
            continue
        for wav in sorted(folder.glob("*.wav")):
            rel = f"{folder.name}/{wav.name}"
            if rel in val_set:
                sp = "val"
            elif rel in test_set:
                sp = "test"
            else:
                sp = "train"
            buckets[sp].append((str(wav), folder.name))

    rows = []
    for sp, quota in (("train", n_tr), ("val", n_va), ("test", n_te)):
        pool = buckets[sp]
        idx = rng.choice(len(pool), size=quota, replace=False)
        for j, i in enumerate(idx):
            p, word = pool[i]
            rows.append({
                "clip_id": f"{sp}_en_unk_{word}_{j:04d}",
                "clip_path": p,
                "label": "_unknown_",
                "assigned_split": sp,
                "speaker_id": -3,
            })
    return pd.DataFrame(rows)


class StandardAugSequence(tf.keras.utils.Sequence):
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
        x = np.empty((len(b_idx), 49, 40, 1), dtype=np.float32)
        y = np.empty((len(b_idx),), dtype=np.int32)
        for j, i in enumerate(b_idx):
            x[j, :, :, 0] = featurize_clip(
                self.pcms[i], True, self.aug_cfg, self.fe_cfg, self.rng, self.noise_pool
            )
            y[j] = self.labels[i]
        return x, y


class BalancedBatchSequence(tf.keras.utils.Sequence):
    """Samples equal counts per class per batch (steps = ceil(max_class_n * K / batch_size))."""

    def __init__(self, pcms, labels, num_classes, aug_cfg, fe_cfg, noise_pool, batch_size, seed):
        super().__init__()
        self.pcms = pcms
        self.labels = labels
        self.num_classes = num_classes
        self.aug_cfg = aug_cfg
        self.fe_cfg = fe_cfg
        self.noise_pool = noise_pool
        self.batch_size = batch_size
        self.rng = np.random.default_rng(seed)
        self.class_indices = [np.where(labels == c)[0] for c in range(num_classes)]
        self.per_class_per_batch = max(1, batch_size // num_classes)
        # ~1 epoch = ~64 batches (~4096 samples)
        self.steps = 64

    def __len__(self):
        return self.steps

    def __getitem__(self, idx):
        chosen = []
        for c in range(self.num_classes):
            pool = self.class_indices[c]
            picks = self.rng.choice(pool, size=self.per_class_per_batch, replace=(len(pool) < self.per_class_per_batch))
            chosen.extend(picks.tolist())
        # Fill remainder to batch_size randomly across classes
        rem = self.batch_size - len(chosen)
        if rem > 0:
            for c in self.rng.integers(0, self.num_classes, size=rem):
                pool = self.class_indices[int(c)]
                chosen.append(int(self.rng.choice(pool)))
        self.rng.shuffle(chosen)

        x = np.empty((len(chosen), 49, 40, 1), dtype=np.float32)
        y = np.empty((len(chosen),), dtype=np.int32)
        for j, i in enumerate(chosen):
            x[j, :, :, 0] = featurize_clip(
                self.pcms[i], True, self.aug_cfg, self.fe_cfg, self.rng, self.noise_pool
            )
            y[j] = self.labels[i]
        return x, y


def build_dscnn_45k(num_classes: int = 5) -> tf.keras.Model:
    """Larger DS-CNN (~48k params) targeting 40k-60k parameter budget."""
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
    return tf.keras.Model(inputs, outputs, name="s8_1_dscnn_45k")


def main():
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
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
    base_df = pd.concat([hi_df, aux_df], ignore_index=True)
    check_split_disjoint(base_df[base_df["speaker_id"] >= 0])

    en_unk_df = sample_en_nontarget_unknown(SEED, n_tr=1000, n_va=150, n_te=200)
    enriched_df = pd.concat([base_df, en_unk_df], ignore_index=True)

    bg_files = sorted(BG_DIR.glob("*.wav"))[:4]
    noise_pool = [sf.read(str(p), dtype="int16")[0] for p in bg_files]

    def prepare_splits(df_src):
        tr_raw = df_src[df_src["assigned_split"] == "train"].copy()
        nahi_cap = cap_speaker_stratified(tr_raw[tr_raw["label"] == "नहीं"], NAHI_TRAIN_CAP, SEED)
        tr_df = pd.concat([tr_raw[tr_raw["label"] != "नहीं"], nahi_cap], ignore_index=True).sort_values("clip_id").reset_index(drop=True)
        va_df = df_src[df_src["assigned_split"] == "val"].sort_values("clip_id").reset_index(drop=True)
        te_df = df_src[df_src["assigned_split"] == "test"].sort_values("clip_id").reset_index(drop=True)
        return tr_df, va_df, te_df

    def precompute_clean(df_part):
        x = np.empty((len(df_part), 49, 40, 1), dtype=np.float32)
        for i, p in enumerate(df_part["clip_path"]):
            x[i, :, :, 0] = compute_microfrontend(load_pcm16_pad_trim(p), fe_cfg)
        y = np.array([label_to_idx[l] for l in df_part["label"]], dtype=np.int32)
        return x, y

    # Precompute clean val for both base and enriched
    tr_base, va_base, te_base = prepare_splits(base_df)
    tr_enr, va_enr, te_enr = prepare_splits(enriched_df)

    x_va_base, y_va_base = precompute_clean(va_base)
    x_va_enr, y_va_enr = precompute_clean(va_enr)

    tr_pcms_base = [load_pcm16_pad_trim(p) for p in tr_base["clip_path"]]
    tr_y_base = np.array([label_to_idx[l] for l in tr_base["label"]], dtype=np.int32)
    tr_pcms_enr = [load_pcm16_pad_trim(p) for p in tr_enr["clip_path"]]
    tr_y_enr = np.array([label_to_idx[l] for l in tr_enr["label"]], dtype=np.int32)

    # Existing S8 gentle class weights
    cnts = np.bincount(tr_y_base, minlength=len(labels)).astype(np.float32)
    raw_w = np.sqrt(np.median(cnts) / cnts)
    raw_w = raw_w / raw_w.mean()
    s8_weights = {i: float(round(w, 4)) for i, w in enumerate(raw_w)}

    mod_weights = {0: 1.0, 1: 1.1, 2: 1.35, 3: 1.0, 4: 1.0}  # Moderate boost for बंद (2) & _unknown_ (1)

    experiments = [
        ("exp1_cap48k_s8weights_hiunk", False, s8_weights, False),
        ("exp2_cap48k_balanced_hiunk", True, None, False),
        ("exp3_cap48k_bal_modw_hiunk", True, mod_weights, False),
        ("exp4_cap48k_bal_modw_enhiunk", True, mod_weights, True),
    ]

    val_results = []
    best_exp = None
    best_val_macro_f1 = -1.0

    for exp_name, use_balanced, cw, use_enr in experiments:
        t_exp0 = time.perf_counter()
        np.random.seed(SEED)
        tf.keras.utils.set_random_seed(SEED)

        pcms = tr_pcms_enr if use_enr else tr_pcms_base
        y_tr = tr_y_enr if use_enr else tr_y_base
        x_va = x_va_enr if use_enr else x_va_base
        y_va = y_va_enr if use_enr else y_va_base

        if use_balanced:
            seq = BalancedBatchSequence(pcms, y_tr, len(labels), aug_cfg, fe_cfg, noise_pool, BATCH_SIZE, SEED)
        else:
            seq = StandardAugSequence(pcms, y_tr, aug_cfg, fe_cfg, noise_pool, BATCH_SIZE, SEED)

        model = build_dscnn_45k(len(labels))
        model.compile(
            optimizer=tf.keras.optimizers.Adam(learning_rate=1e-3),
            loss="sparse_categorical_crossentropy",
            metrics=["accuracy"],
        )
        ckpt_path = MODEL_DIR / f"{exp_name}.keras"
        cbs = [
            tf.keras.callbacks.ModelCheckpoint(str(ckpt_path), monitor="val_loss", save_best_only=True, verbose=0),
            tf.keras.callbacks.ReduceLROnPlateau(monitor="val_loss", factor=0.5, patience=4, min_lr=1e-5, verbose=0),
            tf.keras.callbacks.EarlyStopping(monitor="val_loss", patience=9, restore_best_weights=True, verbose=0),
        ]
        hist = model.fit(seq, validation_data=(x_va, y_va), epochs=EPOCHS, class_weight=cw, callbacks=cbs, verbose=0)
        dt_exp = time.perf_counter() - t_exp0

        val_loss, val_acc = model.evaluate(x_va, y_va, verbose=0)
        y_va_pred = np.argmax(model.predict(x_va, verbose=0), axis=1)
        rep = classification_report(y_va, y_va_pred, target_names=labels, output_dict=True, zero_division=0)

        row = {
            "experiment": exp_name,
            "params": int(model.count_params()),
            "epochs_run": len(hist.history["loss"]),
            "train_time_s": round(dt_exp, 1),
            "val_loss": round(float(val_loss), 4),
            "val_acc": round(float(val_acc), 4),
            "val_macro_f1": round(float(rep["macro avg"]["f1-score"]), 4),
            "val_band_recall": round(float(rep["बंद"]["recall"]), 4),
            "val_unk_recall": round(float(rep["_unknown_"]["recall"]), 4),
            "val_nahi_recall": round(float(rep["नहीं"]["recall"]), 4),
            "val_shuru_recall": round(float(rep["शुरू"]["recall"]), 4),
        }
        val_results.append(row)
        print("VAL:", row)

        if row["val_macro_f1"] > best_val_macro_f1:
            best_val_macro_f1 = row["val_macro_f1"]
            best_exp = (exp_name, use_enr, ckpt_path)

    val_df_res = pd.DataFrame(val_results)
    val_df_res.to_csv(REP_DIR / "validation_comparison.csv", index=False)

    # Final TEST evaluation ONLY for the validation-selected best model
    best_name, best_enr, best_ckpt = best_exp
    best_model = tf.keras.models.load_model(str(best_ckpt))
    te_df = te_enr if best_enr else te_base
    x_te, y_te = precompute_clean(te_df)
    te_loss, te_acc = best_model.evaluate(x_te, y_te, verbose=0)
    y_te_pred = np.argmax(best_model.predict(x_te, verbose=0), axis=1)

    cm = confusion_matrix(y_te, y_te_pred, labels=list(range(len(labels))))
    pd.DataFrame(cm, index=labels, columns=labels).to_csv(REP_DIR / "best_test_confusion_matrix.csv", encoding="utf-8-sig")

    te_rep = classification_report(y_te, y_te_pred, target_names=labels, output_dict=True, zero_division=0)
    te_rows = []
    for k in labels + ["macro avg", "weighted avg"]:
        d = te_rep[k]
        te_rows.append({
            "class": k,
            "precision": round(d["precision"], 4),
            "recall": round(d["recall"], 4),
            "f1": round(d["f1-score"], 4),
            "support": int(d["support"]),
        })
    pd.DataFrame(te_rows).to_csv(REP_DIR / "best_test_per_class_metrics.csv", index=False, encoding="utf-8-sig")

    te_eval = te_df.copy()
    te_eval["y_true"] = y_te
    te_eval["y_pred"] = y_te_pred
    te_eval["correct"] = (te_eval["y_true"] == te_eval["y_pred"]).astype(int)
    spk_eval = (
        te_eval[te_eval["speaker_id"] >= 0]
        .groupby("speaker_id")
        .agg(clips=("correct", "count"), accuracy=("correct", "mean"))
        .reset_index()
        .sort_values("accuracy")
    )
    spk_eval["accuracy"] = spk_eval["accuracy"].round(4)
    spk_eval.to_csv(REP_DIR / "best_test_per_speaker_accuracy.csv", index=False)

    print(f"\n=== BEST BY VALIDATION: {best_name} ===")
    print(f"Test acc: {te_acc:.4f} | Test macro F1: {te_rep['macro avg']['f1-score']:.4f}")
    print(f"बंद recall: {te_rep['बंद']['recall']:.4f} | _unknown_ recall: {te_rep['_unknown_']['recall']:.4f}")


if __name__ == "__main__":
    main()
