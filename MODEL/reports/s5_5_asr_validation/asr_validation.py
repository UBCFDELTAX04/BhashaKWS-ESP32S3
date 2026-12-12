import csv
import pathlib
import re
import time
import unicodedata

import numpy as np
import pandas as pd
import soundfile as sf
import torch
from transformers import WhisperForConditionalGeneration, WhisperProcessor

MODEL_DIR = pathlib.Path(__file__).resolve().parents[2]
S52_CSV = MODEL_DIR / "reports" / "s5_2_pilot" / "alignment_results.csv"
S53_CSV = MODEL_DIR / "reports" / "s5_3_pilot" / "alignment_results.csv"
OUT_DIR = MODEL_DIR / "reports" / "s5_5_asr_validation"

MODEL_ID = "openai/whisper-small"
EXPECTED_SR = 16000
EXPECTED_SAMPLES = 16000

VARIANT_MAP = {
    "नही": "नहीं",
    "बन्द": "बंद",
}


def normalize_devanagari(text: str) -> str:
    nfc = unicodedata.normalize("NFC", str(text)).strip()
    # Remove punctuation while keeping Devanagari characters, spaces, and alphanumeric tokens
    cleaned = re.sub(r"[।,.?!;:\"'()\[\]\-–—…]+", " ", nfc)
    tokens = []
    for tok in cleaned.split():
        tokens.append(VARIANT_MAP.get(tok, tok))
    return " ".join(tokens)


def classify_prediction(expected_kw: str, norm_pred: str) -> str:
    if not norm_pred:
        return "UNCERTAIN"
    norm_exp = normalize_devanagari(expected_kw)
    if norm_pred == norm_exp:
        return "EXACT_MATCH"
    pred_tokens = norm_pred.split()
    if norm_exp in pred_tokens or norm_exp in norm_pred:
        return "CONTAINS_EXPECTED_KEYWORD"
    return "MISMATCH"


def load_accepted_inventory() -> pd.DataFrame:
    df52 = pd.read_csv(S52_CSV)
    df52["pilot_source"] = "S5.2"
    df53 = pd.read_csv(S53_CSV)
    df53["pilot_source"] = "S5.3"
    cols = [
        "pilot_source", "fname", "speaker_id", "gender", "target_word",
        "word_dur_s", "align_score", "span_rms", "status", "clip_wav"
    ]
    comb = pd.concat([df52[cols], df53[cols]], ignore_index=True)
    acc = comb[comb["status"] == "ACCEPTED"].reset_index(drop=True)
    return acc


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    acc = load_accepted_inventory()
    assert len(acc) == 64, f"Expected 64 accepted clips, found {len(acc)}"

    assert torch.cuda.is_available(), "CUDA required"
    device = "cuda"
    dtype = torch.float16
    torch.cuda.set_device(0)
    torch.zeros(1, device=device)
    torch.cuda.reset_peak_memory_stats(0)

    t_load0 = time.perf_counter()
    processor = WhisperProcessor.from_pretrained(MODEL_ID)
    model = WhisperForConditionalGeneration.from_pretrained(MODEL_ID, dtype=dtype).to(device).eval()
    t_load = time.perf_counter() - t_load0

    import transformers
    env_info = [
        f"model_id: {MODEL_ID}",
        f"language: hi (explicitly configured, task=transcribe)",
        f"torch: {torch.__version__}",
        f"transformers: {transformers.__version__}",
        f"cuda_device: {torch.cuda.get_device_name(0)}",
        f"model_dtype: {next(model.parameters()).dtype}",
        f"model_load_time_s: {t_load:.3f}",
        f"accepted_clips_count: {len(acc)}",
    ]

    pred_rows = []
    meta_rows = []
    t_infer0 = time.perf_counter()

    for idx, row in acc.iterrows():
        clip_path = str(row["clip_wav"])
        expected_kw = str(row["target_word"])
        pred_text = ""
        norm_pred = ""
        status = "ASR_ERROR"
        conf_val = ""
        err_msg = ""

        try:
            audio, sr = sf.read(clip_path, dtype="float32")
            assert sr == EXPECTED_SR, f"Expected {EXPECTED_SR} Hz, got {sr}"
            assert audio.ndim == 1, f"Expected mono 1D, got shape {audio.shape}"
            assert audio.shape[0] == EXPECTED_SAMPLES, f"Expected {EXPECTED_SAMPLES} samples, got {audio.shape[0]}"

            inputs = processor(audio, sampling_rate=EXPECTED_SR, return_tensors="pt")
            input_features = inputs.input_features.to(device=device, dtype=dtype)

            with torch.inference_mode():
                gen_out = model.generate(
                    input_features,
                    language="hi",
                    task="transcribe",
                    return_dict_in_generate=True,
                    output_scores=True,
                )

            pred_text = processor.batch_decode(gen_out.sequences, skip_special_tokens=True)[0].strip()
            norm_pred = normalize_devanagari(pred_text)
            status = classify_prediction(expected_kw, norm_pred)

            # Compute genuine mean token probability from transition scores if available
            try:
                t_scores = model.compute_transition_scores(
                    gen_out.sequences, gen_out.scores, normalize_logits=True
                )
                valid_scores = t_scores[0][torch.isfinite(t_scores[0])]
                if valid_scores.numel() > 0:
                    mean_prob = float(torch.exp(valid_scores.mean()).item())
                    conf_val = f"{mean_prob:.4f}"
            except Exception:
                conf_val = ""

        except Exception as e:
            status = "ASR_ERROR"
            err_msg = f"{type(e).__name__}: {e}"

        pred_rows.append({
            "clip_path": clip_path,
            "expected_keyword": expected_kw,
            "predicted_transcription": pred_text,
            "normalized_prediction": norm_pred,
            "validation_status": status,
            "confidence_if_available": conf_val,
            "error_message": err_msg,
        })
        meta_rows.append({
            "clip_path": clip_path,
            "expected_keyword": expected_kw,
            "validation_status": status,
            "word_dur_s": row["word_dur_s"],
            "align_score": row["align_score"],
            "span_rms": row["span_rms"],
            "gender": row["gender"],
            "pilot_source": row["pilot_source"],
            "confidence": float(conf_val) if conf_val else np.nan,
        })

    torch.cuda.synchronize()
    t_infer = time.perf_counter() - t_infer0
    peak_vram_mb = torch.cuda.max_memory_allocated(0) / (1024 ** 2)
    env_info.append(f"total_inference_time_s: {t_infer:.3f}")
    env_info.append(f"peak_vram_allocated_mb: {peak_vram_mb:.2f}")

    (OUT_DIR / "model_and_environment_info.txt").write_text("\n".join(env_info) + "\n", encoding="utf-8")

    with open(OUT_DIR / "asr_predictions.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=[
            "clip_path", "expected_keyword", "predicted_transcription",
            "normalized_prediction", "validation_status",
            "confidence_if_available", "error_message"
        ])
        w.writeheader()
        w.writerows(pred_rows)

    mdf = pd.DataFrame(meta_rows)
    print("=== OVERALL STATUS COUNTS ===")
    print(mdf["validation_status"].value_counts().to_dict())
    print("\n=== PER KEYWORD STATUS COUNTS ===")
    print(pd.crosstab(mdf["expected_keyword"], mdf["validation_status"]))

    print("\n=== CORRELATION DIAGNOSTICS (MATCH vs MISMATCH/UNCERTAIN) ===")
    mdf["is_match"] = mdf["validation_status"].isin(["EXACT_MATCH", "CONTAINS_EXPECTED_KEYWORD"])
    for col in ["word_dur_s", "align_score", "span_rms"]:
        grp = mdf.groupby("is_match")[col].agg(["count", "mean", "median", "min", "max"])
        print(f"\n-- {col} --")
        print(grp)


if __name__ == "__main__":
    main()
