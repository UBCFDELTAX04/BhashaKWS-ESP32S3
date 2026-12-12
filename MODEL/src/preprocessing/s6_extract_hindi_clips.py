import csv
import io
import json
import math
import pathlib
import re
import time
import unicodedata

import av
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import soundfile as sf
import torch
from ctc_forced_aligner import (
    generate_emissions,
    get_alignments,
    get_spans,
    load_alignment_model,
    postprocess_results,
    preprocess_text,
)

MODEL_DIR = pathlib.Path(__file__).resolve().parents[2]
CONFIG_PATH = MODEL_DIR / "configs" / "s6_hindi_extraction.json"


def tokenize_devanagari(text: str) -> list[str]:
    nfc = unicodedata.normalize("NFC", str(text))
    return [t for t in re.split(r"[\s।,.?!;:\"'()\[\]-]+", nfc) if t]


def sniff_container(raw_bytes: bytes) -> str:
    if raw_bytes.startswith(b"fLaC"):
        return "flac_magic"
    if len(raw_bytes) >= 8 and raw_bytes[4:8] == b"ftyp":
        return "mp4_m4a_magic"
    if raw_bytes.startswith(b"RIFF"):
        return "wav_magic"
    return f"other_{raw_bytes[:4].hex()}"


def decode_pyav(raw_bytes: bytes, target_sr: int) -> dict:
    with av.open(io.BytesIO(raw_bytes)) as container:
        if not container.streams.audio:
            raise ValueError("No audio stream in container")
        stream = container.streams.audio[0]
        orig_sr = int(stream.rate)
        orig_ch = int(stream.channels)
        orig_codec = str(stream.codec_context.name)
        container_fmt = str(container.format.name)
        resampler = av.AudioResampler(format="s16", layout="mono", rate=target_sr)
        chunks = []
        for frame in container.decode(stream):
            for res in resampler.resample(frame):
                chunks.append(res.to_ndarray())
        for res in resampler.resample(None):
            chunks.append(res.to_ndarray())

    if not chunks:
        raise ValueError("Decoded 0 audio frames")
    pcm_i16 = np.concatenate(chunks, axis=1).reshape(-1)
    if pcm_i16.dtype != np.int16 or pcm_i16.size == 0:
        raise ValueError(f"Invalid PCM16 array: dtype={pcm_i16.dtype}, size={pcm_i16.size}")
    w_f32 = pcm_i16.astype(np.float32) / 32768.0
    if not np.isfinite(w_f32).all():
        raise ValueError("Non-finite samples (NaN/Inf) after decode")

    return {
        "container_fmt": container_fmt,
        "orig_codec": orig_codec,
        "orig_sr": orig_sr,
        "orig_ch": orig_ch,
        "pcm_i16": pcm_i16,
        "w_f32": w_f32,
        "num_samples": int(w_f32.shape[0]),
    }


def main():
    t0_all = time.perf_counter()
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    raw_dir = pathlib.Path(cfg["paths"]["raw_kathbath_dir"])
    interim_dir = pathlib.Path(cfg["paths"]["interim_dir"])
    clips_dir = pathlib.Path(cfg["paths"]["clips_hi_dir"])
    manifests_dir = pathlib.Path(cfg["paths"]["manifests_dir"])
    reports_dir = pathlib.Path(cfg["paths"]["reports_dir"])
    ckpt_dir = interim_dir / "s6_shards"

    for d in (clips_dir, manifests_dir, reports_dir, ckpt_dir):
        d.mkdir(parents=True, exist_ok=True)
    for canon in cfg["canonical_targets"].keys():
        (clips_dir / canon).mkdir(parents=True, exist_ok=True)

    sr = int(cfg["sample_rate"])
    win_samples = int(cfg["window_samples"])
    min_word_samples = int(cfg["min_word_samples"])

    variant_to_canon = {}
    for canon, variants in cfg["canonical_targets"].items():
        for v in variants:
            variant_to_canon[unicodedata.normalize("NFC", v)] = canon

    cand_df = pd.read_parquet(interim_dir / "hindi_target_candidates.parquet")
    print(f"Loaded {len(cand_df):,} candidate target sentences across {cand_df['shard_file'].nunique()} shards.")

    assert torch.cuda.is_available(), "CUDA required for S6 extraction"
    device = "cuda"
    model_dtype = torch.float16
    torch.cuda.set_device(0)
    torch.zeros(1, device=device)
    torch.cuda.reset_peak_memory_stats(0)

    model, tokenizer = load_alignment_model(device, model_path=cfg["aligner_model"], dtype=model_dtype)

    shards = sorted(cand_df["shard_file"].unique())
    for s_idx, shard_rel in enumerate(shards):
        shard_stem = pathlib.Path(shard_rel).stem
        done_flag = ckpt_dir / f"{shard_stem}.done"
        occ_csv = ckpt_dir / f"{shard_stem}_occ.csv"
        rej_csv = ckpt_dir / f"{shard_stem}_rej.csv"
        dec_csv = ckpt_dir / f"{shard_stem}_dec.csv"

        if done_flag.is_file():
            print(f"[{s_idx + 1}/{len(shards)}] Skipping completed shard {shard_rel}")
            continue

        t_shard0 = time.perf_counter()
        sub_cand = cand_df[cand_df["shard_file"] == shard_rel].copy()
        row_lookup = set(sub_cand["row_in_shard"].astype(int).tolist())
        meta_by_row = sub_cand.set_index("row_in_shard").to_dict(orient="index")

        # Read audio_filepath only for this shard, filtering to candidate row indices
        pf = pq.ParquetFile(raw_dir / shard_rel)
        occ_rows = []
        rej_rows = []
        dec_fail_rows = []

        global_row_idx = 0
        for rg_idx in range(pf.num_row_groups):
            rg_tbl = pf.read_row_group(rg_idx, columns=["audio_filepath"])
            n_rg = rg_tbl.num_rows
            rg_indices = [r for r in range(global_row_idx, global_row_idx + n_rg) if r in row_lookup]
            if rg_indices:
                audio_col = rg_tbl["audio_filepath"].to_pylist()
                for abs_r in rg_indices:
                    local_r = abs_r - global_row_idx
                    m = meta_by_row[abs_r]
                    fname = str(m["fname"])
                    spk_id = int(m["speaker_id"])
                    gender = str(m["gender"])
                    src_split = str(m["source_split"])
                    assigned_split = str(m["assigned_split"])
                    text_nfc = str(m["text_nfc"])

                    af = audio_col[local_r]
                    raw_bytes = af.get("bytes") if isinstance(af, dict) else None
                    audio_path_meta = af.get("path") if isinstance(af, dict) else ""

                    if not raw_bytes:
                        dec_fail_rows.append({
                            "shard_file": shard_rel, "row_in_shard": abs_r, "fname": fname,
                            "speaker_id": spk_id, "assigned_split": assigned_split,
                            "magic": "empty", "error": "Missing audio bytes"
                        })
                        continue

                    magic = sniff_container(raw_bytes)
                    try:
                        dec = decode_pyav(raw_bytes, sr)
                    except Exception as e:
                        dec_fail_rows.append({
                            "shard_file": shard_rel, "row_in_shard": abs_r, "fname": fname,
                            "speaker_id": spk_id, "assigned_split": assigned_split,
                            "magic": magic, "error": f"{type(e).__name__}: {e}"
                        })
                        continue

                    num_samples = dec["num_samples"]
                    w_gpu = torch.from_numpy(dec["w_f32"]).to(device=device, dtype=model_dtype)

                    t_al0 = time.perf_counter()
                    try:
                        tokens_starred, text_starred = preprocess_text(text_nfc, romanize=True, language="hin")
                        emissions, stride = generate_emissions(model, w_gpu)
                        segments, scores, blank_token = get_alignments(emissions, tokens_starred, tokenizer)
                        spans = get_spans(tokens_starred, segments, blank_token)
                        word_ts = postprocess_results(text_starred, spans, stride, scores)
                        dt_align = time.perf_counter() - t_al0
                    except Exception as e:
                        rej_rows.append({
                            "shard_file": shard_rel, "fname": fname, "speaker_id": spk_id,
                            "assigned_split": assigned_split, "canonical_keyword": m["matched_targets"],
                            "raw_token": "", "occ_idx": -1, "stage": "align",
                            "reason": f"{type(e).__name__}: {e}"
                        })
                        continue

                    target_occ = []
                    for w_idx, wt in enumerate(word_ts):
                        clean_tok = "".join(tokenize_devanagari(wt["text"]))
                        if clean_tok in variant_to_canon:
                            target_occ.append((w_idx, clean_tok, variant_to_canon[clean_tok], wt))

                    if not target_occ:
                        rej_rows.append({
                            "shard_file": shard_rel, "fname": fname, "speaker_id": spk_id,
                            "assigned_split": assigned_split, "canonical_keyword": m["matched_targets"],
                            "raw_token": "", "occ_idx": -1, "stage": "target_match",
                            "reason": "No target token matched in aligned word_ts"
                        })
                        continue

                    occ_spans = []
                    for w_idx, raw_tok, canon_kw, wt in target_occ:
                        st = float(wt["start"])
                        en = float(wt["end"])
                        sc = float(wt["score"])
                        s0 = int(math.floor(st * sr))
                        s1 = int(math.ceil(en * sr))
                        occ_spans.append((w_idx, raw_tok, canon_kw, st, en, sc, s0, s1))

                    fname_stem = pathlib.Path(fname).stem
                    for occ_i, (w_idx, raw_tok, canon_kw, st, en, sc, s0, s1) in enumerate(occ_spans):
                        dur_s = en - st
                        dur_samples = s1 - s0
                        reject_reason = None

                        if math.isnan(st) or math.isnan(en) or en <= st:
                            reject_reason = f"Invalid span [{st}, {en}]"
                        elif s0 < 0 or s1 > num_samples:
                            reject_reason = f"Out-of-bounds span [{s0}, {s1}] vs num_samples={num_samples}"
                        elif dur_samples > win_samples:
                            reject_reason = f"Target longer than 1s ({dur_samples} samples) - would truncate"
                        elif dur_samples < min_word_samples:
                            reject_reason = f"Target implausibly short ({dur_samples} samples < {min_word_samples})"

                        center = (s0 + s1) // 2
                        win_start = center - (win_samples // 2)
                        win_end = win_start + win_samples

                        if reject_reason is None and not (win_start <= s0 and s1 <= win_end):
                            reject_reason = "Target span does not fit inside centered window"

                        if reject_reason is None:
                            for other_i, (_, _, other_canon, _, _, _, os0, os1) in enumerate(occ_spans):
                                if other_i != occ_i and max(win_start, os0) < min(win_end, os1):
                                    reject_reason = f"Window [{win_start}, {win_end}] overlaps target '{other_canon}' [{os0}, {os1}]"
                                    break

                        left_pad = max(0, -win_start)
                        right_pad = max(0, win_end - num_samples)

                        if reject_reason is not None:
                            rej_rows.append({
                                "shard_file": shard_rel, "fname": fname, "speaker_id": spk_id,
                                "assigned_split": assigned_split, "canonical_keyword": canon_kw,
                                "raw_token": raw_tok, "occ_idx": occ_i, "stage": "window_validation",
                                "reason": reject_reason
                            })
                            status = "REJECTED"
                            clip_path_str = ""
                            clip_id = ""
                            clip_rms = 0.0
                            clip_peak = 0.0
                            span_rms = 0.0
                        else:
                            seg = dec["pcm_i16"][max(0, win_start):min(num_samples, win_end)]
                            clip = np.pad(seg, (left_pad, right_pad), mode="constant", constant_values=0)
                            assert clip.shape == (win_samples,) and clip.dtype == np.int16
                            clip_id = f"{assigned_split}_{spk_id}_{fname_stem}_occ{occ_i:02d}"
                            clip_file = clips_dir / canon_kw / f"{clip_id}.wav"
                            sf.write(str(clip_file), clip, sr, subtype="PCM_16")
                            clip_path_str = str(clip_file)
                            clip_f32 = clip.astype(np.float32) / 32768.0
                            clip_rms = float(np.sqrt(np.mean(clip_f32 ** 2)))
                            clip_peak = float(np.max(np.abs(clip_f32)))
                            span_f32 = dec["w_f32"][s0:s1]
                            span_rms = float(np.sqrt(np.mean(span_f32 ** 2))) if span_f32.size > 0 else 0.0
                            status = "ACCEPTED"

                        occ_rows.append({
                            "clip_id": clip_id,
                            "clip_path": clip_path_str,
                            "canonical_keyword": canon_kw,
                            "raw_token": raw_tok,
                            "occ_idx": occ_i,
                            "assigned_split": assigned_split,
                            "source_split": src_split,
                            "shard_file": shard_rel,
                            "fname": fname,
                            "audio_path_meta": audio_path_meta,
                            "speaker_id": spk_id,
                            "gender": gender,
                            "magic": magic,
                            "container_fmt": dec["container_fmt"],
                            "orig_codec": dec["orig_codec"],
                            "orig_sr": dec["orig_sr"],
                            "orig_ch": dec["orig_ch"],
                            "decoded_dur_s": round(num_samples / sr, 4),
                            "word_start_s": round(st, 3),
                            "word_end_s": round(en, 3),
                            "word_dur_s": round(dur_s, 3),
                            "align_score": round(sc, 4),
                            "span_rms": round(span_rms, 5),
                            "clip_rms": round(clip_rms, 5),
                            "clip_peak": round(clip_peak, 5),
                            "left_pad_samples": left_pad,
                            "right_pad_samples": right_pad,
                            "align_time_s": round(dt_align, 4),
                            "status": status,
                            "reject_reason": reject_reason or "",
                            "text_nfc": text_nfc,
                        })

            global_row_idx += n_rg

        pd.DataFrame(occ_rows).to_csv(occ_csv, index=False, encoding="utf-8-sig")
        pd.DataFrame(rej_rows).to_csv(rej_csv, index=False, encoding="utf-8-sig")
        pd.DataFrame(dec_fail_rows).to_csv(dec_csv, index=False, encoding="utf-8-sig")
        done_flag.write_text(f"done {len(occ_rows)} occ, {len(rej_rows)} rej, {len(dec_fail_rows)} dec_fail\n", encoding="utf-8")
        dt_shard = time.perf_counter() - t_shard0
        print(f"[{s_idx + 1}/{len(shards)}] {shard_rel}: {len(sub_cand)} sents -> {sum(1 for r in occ_rows if r['status']=='ACCEPTED')} accepted, {len(rej_rows)} rej, {len(dec_fail_rows)} dec_fail ({dt_shard:.1f}s)")

    def read_nonempty_csvs(pattern: str, fallback_cols: list[str]) -> pd.DataFrame:
        frames = []
        for p in sorted(ckpt_dir.glob(pattern)):
            if p.stat().st_size <= 10:
                continue
            try:
                df = pd.read_csv(p)
                if len(df) > 0:
                    frames.append(df)
            except pd.errors.EmptyDataError:
                continue
        return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=fallback_cols)

    # Aggregate all shard outputs into final manifests & reports
    occ_all = read_nonempty_csvs("*_occ.csv", [])
    rej_all = read_nonempty_csvs("*_rej.csv", ["shard_file","fname","speaker_id","assigned_split","canonical_keyword","raw_token","occ_idx","stage","reason"])
    dec_all = read_nonempty_csvs("*_dec.csv", ["shard_file","row_in_shard","fname","speaker_id","assigned_split","magic","error"])

    acc_all = occ_all[occ_all["status"] == "ACCEPTED"].copy()
    occ_all.to_csv(manifests_dir / "hindi_extraction_full.csv", index=False, encoding="utf-8-sig")
    acc_all.to_csv(manifests_dir / "hindi_accepted_clips.csv", index=False, encoding="utf-8-sig")
    rej_all.to_csv(manifests_dir / "hindi_rejected_occurrences.csv", index=False, encoding="utf-8-sig")
    dec_all.to_csv(manifests_dir / "hindi_decode_failures.csv", index=False, encoding="utf-8-sig")

    # Per-keyword stats
    kw_stats = []
    for kw in cfg["canonical_targets"].keys():
        sub_occ = occ_all[occ_all["canonical_keyword"] == kw]
        sub_acc = acc_all[acc_all["canonical_keyword"] == kw]
        kw_stats.append({
            "canonical_keyword": kw,
            "total_occurrences": len(sub_occ),
            "accepted_clips": len(sub_acc),
            "rejected_clips": len(sub_occ) - len(sub_acc),
            "train_clips": int((sub_acc["assigned_split"] == "train").sum()),
            "val_clips": int((sub_acc["assigned_split"] == "val").sum()),
            "test_clips": int((sub_acc["assigned_split"] == "test").sum()),
            "unique_speakers": int(sub_acc["speaker_id"].nunique()),
            "male_clips": int((sub_acc["gender"] == "Male").sum()),
            "female_clips": int((sub_acc["gender"] == "Female").sum()),
            "score_min": round(float(sub_acc["align_score"].min()), 4) if len(sub_acc) else None,
            "score_median": round(float(sub_acc["align_score"].median()), 4) if len(sub_acc) else None,
            "score_max": round(float(sub_acc["align_score"].max()), 4) if len(sub_acc) else None,
            "dur_median_s": round(float(sub_acc["word_dur_s"].median()), 3) if len(sub_acc) else None,
            "rms_median": round(float(sub_acc["clip_rms"].median()), 5) if len(sub_acc) else None,
        })
    pd.DataFrame(kw_stats).to_csv(reports_dir / "per_keyword_stats.csv", index=False, encoding="utf-8-sig")

    peak_alloc_mb = torch.cuda.max_memory_allocated(0) / (1024 ** 2)
    peak_res_mb = torch.cuda.max_memory_reserved(0) / (1024 ** 2)
    total_time_s = time.perf_counter() - t0_all

    # Write alignment quality & extraction summary
    summary_md = [
        "# S6 — Full Kathbath Hindi Extraction Summary",
        "",
        f"- **Candidate target sentences:** {len(cand_df):,}",
        f"- **Decode failures:** {len(dec_all):,}",
        f"- **Total target occurrences:** {len(occ_all):,}",
        f"- **Accepted clips:** {len(acc_all):,}",
        f"- **Rejected occurrences:** {len(rej_all):,}",
        f"- **Codecs observed:** {occ_all['orig_codec'].value_counts().to_dict()}",
        f"- **Peak GPU VRAM (allocated / reserved):** {peak_alloc_mb:.2f} MB / {peak_res_mb:.2f} MB",
        f"- **Total extraction runtime:** {total_time_s:.1f} s",
        "",
        "## Per-Keyword Breakdown",
        "",
        "| Keyword | Accepted | Train | Val | Test | Speakers | Male | Female |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in kw_stats:
        summary_md.append(
            f"| {r['canonical_keyword']} | {r['accepted_clips']:,} | {r['train_clips']:,} | {r['val_clips']:,} | {r['test_clips']:,} | {r['unique_speakers']} | {r['male_clips']:,} | {r['female_clips']:,} |"
        )
    (reports_dir / "s6_extraction_summary.md").write_text("\n".join(summary_md) + "\n", encoding="utf-8")

    qual_md = [
        "# S6 — Alignment Quality Report",
        "",
        f"- **Accepted word duration (min / median / max):** {acc_all['word_dur_s'].min():.3f}s / {acc_all['word_dur_s'].median():.3f}s / {acc_all['word_dur_s'].max():.3f}s",
        f"- **Accepted alignment score (min / median / max):** {acc_all['align_score'].min():.4f} / {acc_all['align_score'].median():.4f} / {acc_all['align_score'].max():.4f}",
        f"- **Clips with left zero-pad > 0:** {int((acc_all['left_pad_samples'] > 0).sum()):,}",
        f"- **Clips with right zero-pad > 0:** {int((acc_all['right_pad_samples'] > 0).sum()):,}",
        f"- **Clip RMS (min / median / max):** {acc_all['clip_rms'].min():.5f} / {acc_all['clip_rms'].median():.5f} / {acc_all['clip_peak'].max():.5f} (peak max)",
        "",
        "## Rejection Breakdown",
        "",
    ]
    if len(rej_all):
        for stage, cnt in rej_all["stage"].value_counts().items():
            qual_md.append(f"- `{stage}`: {cnt:,}")
    else:
        qual_md.append("- None")
    (reports_dir / "alignment_quality_report.md").write_text("\n".join(qual_md) + "\n", encoding="utf-8")

    print("=== S6 EXTRACTION COMPLETE ===")
    print(f"Accepted: {len(acc_all):,} | Rejected: {len(rej_all):,} | Decode failures: {len(dec_all):,}")


if __name__ == "__main__":
    main()
