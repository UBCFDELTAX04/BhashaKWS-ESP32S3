import json
import os
import pathlib
import re
import unicodedata

MODEL_DIR = pathlib.Path(__file__).resolve().parents[2]
DATA_DIR = pathlib.Path(os.environ.get("BHASHAKWS_DATA_DIR", str(MODEL_DIR / "dataset")))

# Force HF hub cache under DATA_DIR/interim before importing huggingface_hub
os.environ.setdefault("HF_HUB_CACHE", str(DATA_DIR / "interim" / "hf_cache"))
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from huggingface_hub import hf_hub_download
from sklearn.model_selection import train_test_split

CONFIG_PATH = MODEL_DIR / "configs" / "s6_hindi_extraction.json"


def tokenize_devanagari(text: str) -> list[str]:
    nfc = unicodedata.normalize("NFC", str(text))
    return [t for t in re.split(r"[\s।,.?!;:\"'()\[\]-]+", nfc) if t]


def main():
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    raw_dir = pathlib.Path(cfg["paths"]["raw_kathbath_dir"])
    interim_dir = pathlib.Path(cfg["paths"]["interim_dir"])
    manifests_dir = pathlib.Path(cfg["paths"]["manifests_dir"])
    reports_dir = pathlib.Path(cfg["paths"]["reports_dir"])

    for d in (raw_dir, interim_dir, manifests_dir, reports_dir):
        d.mkdir(parents=True, exist_ok=True)

    # Build variant -> canonical mapping
    variant_to_canon = {}
    for canon, variants in cfg["canonical_targets"].items():
        for v in variants:
            variant_to_canon[unicodedata.normalize("NFC", v)] = canon

    shard_files = (
        [f"hindi/valid-{i:05d}-of-00002.parquet" for i in range(2)]
        + [f"hindi/train-{i:05d}-of-00032.parquet" for i in range(32)]
    )

    print(f"Downloading/verifying {len(shard_files)} Kathbath Hindi Parquet shards into {raw_dir}...")
    local_shards = []
    for idx, rel_path in enumerate(shard_files):
        target_local = raw_dir / rel_path
        if target_local.is_file() and target_local.stat().st_size > 0:
            local_shards.append((rel_path, target_local))
            continue
        dl_path = hf_hub_download(
            repo_id=cfg["dataset"],
            filename=rel_path,
            repo_type="dataset",
            local_dir=str(raw_dir),
        )
        local_shards.append((rel_path, pathlib.Path(dl_path)))
        if (idx + 1) % 4 == 0 or (idx + 1) == len(shard_files):
            print(f"  Progress: {idx + 1}/{len(shard_files)} shards ready")

    print("Reading metadata columns across all 34 shards...")
    meta_frames = []
    for rel_path, shard_path in local_shards:
        source_split = "valid" if "/valid-" in rel_path else "train"
        tbl = pq.read_table(
            shard_path,
            columns=["fname", "text", "lang", "duration", "gender", "speaker_id"],
        )
        df = tbl.to_pandas()
        df["source_split"] = source_split
        df["shard_file"] = rel_path
        df["row_in_shard"] = np.arange(len(df), dtype=np.int32)
        meta_frames.append(df)

    all_df = pd.concat(meta_frames, ignore_index=True)
    all_df["text_nfc"] = all_df["text"].astype(str).map(lambda x: unicodedata.normalize("NFC", x))
    all_df["speaker_id"] = all_df["speaker_id"].astype(int)
    all_df["gender"] = all_df["gender"].astype(str)

    # Check speaker overlap in original Kathbath splits
    orig_train_spks = set(all_df.loc[all_df["source_split"] == "train", "speaker_id"])
    orig_valid_spks = set(all_df.loc[all_df["source_split"] == "valid", "speaker_id"])
    orig_overlap = orig_train_spks & orig_valid_spks

    # Build speaker-disjoint 70/15/15 split stratified by gender
    spk_df = (
        all_df.groupby("speaker_id")
        .agg(
            gender=("gender", lambda s: s.mode().iloc[0]),
            total_sentences=("fname", "count"),
            in_orig_train=("source_split", lambda s: int((s == "train").sum())),
            in_orig_valid=("source_split", lambda s: int((s == "valid").sum())),
        )
        .reset_index()
        .sort_values("speaker_id")
        .reset_index(drop=True)
    )

    seed = int(cfg["split_seed"])
    tr_spk, tmp_spk = train_test_split(
        spk_df,
        test_size=0.30,
        random_state=seed,
        stratify=spk_df["gender"],
    )
    va_spk, te_spk = train_test_split(
        tmp_spk,
        test_size=0.50,
        random_state=seed,
        stratify=tmp_spk["gender"],
    )

    spk_to_split = {}
    for s in tr_spk["speaker_id"]:
        spk_to_split[int(s)] = "train"
    for s in va_spk["speaker_id"]:
        spk_to_split[int(s)] = "val"
    for s in te_spk["speaker_id"]:
        spk_to_split[int(s)] = "test"

    spk_df["assigned_split"] = spk_df["speaker_id"].map(spk_to_split)
    spk_df.to_csv(manifests_dir / "hindi_speaker_split.csv", index=False, encoding="utf-8-sig")

    # Hard leakage audit
    s_tr = set(spk_df.loc[spk_df["assigned_split"] == "train", "speaker_id"])
    s_va = set(spk_df.loc[spk_df["assigned_split"] == "val", "speaker_id"])
    s_te = set(spk_df.loc[spk_df["assigned_split"] == "test", "speaker_id"])
    assert len(s_tr & s_va) == 0 and len(s_tr & s_te) == 0 and len(s_va & s_te) == 0, "Speaker leakage detected!"
    assert len(s_tr | s_va | s_te) == len(spk_df), "Missing speakers!"

    # Match target keywords at whole-token NFC level
    def find_targets(text_nfc: str) -> str:
        toks = tokenize_devanagari(text_nfc)
        hits = []
        for t in toks:
            if t in variant_to_canon:
                hits.append(variant_to_canon[t])
        return "|".join(hits)

    all_df["matched_targets"] = all_df["text_nfc"].map(find_targets)
    cand_df = all_df[all_df["matched_targets"] != ""].copy()
    cand_df["assigned_split"] = cand_df["speaker_id"].map(spk_to_split)
    cand_df.to_parquet(interim_dir / "hindi_target_candidates.parquet", index=False)

    # Write speaker leakage audit report
    audit_lines = [
        "# S6 Speaker-Disjoint Split & Leakage Audit",
        "",
        f"- **Total source recordings (train + valid):** {len(all_df):,}",
        f"- **Original Kathbath train speakers:** {len(orig_train_spks)}",
        f"- **Original Kathbath valid speakers:** {len(orig_valid_spks)}",
        f"- **Original Kathbath train ∩ valid speaker overlap:** {len(orig_overlap)} (confirmed non-disjoint, pooled before re-splitting)",
        f"- **Total unique speakers pooled:** {len(spk_df)}",
        f"- **Split seed:** `{seed}` (gender-stratified 70/15/15)",
        "",
        "## Partition Speaker Counts",
        "",
        "| Partition | Speakers | Male | Female | Candidate Target Sentences |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for part in ("train", "val", "test"):
        sub_s = spk_df[spk_df["assigned_split"] == part]
        m_cnt = int((sub_s["gender"] == "Male").sum())
        f_cnt = int((sub_s["gender"] == "Female").sum())
        c_cnt = int((cand_df["assigned_split"] == part).sum())
        audit_lines.append(f"| `{part}` | {len(sub_s)} | {m_cnt} | {f_cnt} | {c_cnt:,} |")

    audit_lines.extend([
        "",
        "## Leakage Verification",
        "",
        f"- `train ∩ val`: **{len(s_tr & s_va)}**",
        f"- `train ∩ test`: **{len(s_tr & s_te)}**",
        f"- `val ∩ test`: **{len(s_va & s_te)}**",
        "- **Result:** **PASS (0 speaker leakage)**",
    ])
    (reports_dir / "speaker_leakage_audit.md").write_text("\n".join(audit_lines) + "\n", encoding="utf-8")

    print(f"Total source recordings: {len(all_df):,} | Candidate target sentences: {len(cand_df):,}")
    print("Speaker leakage audit: PASS (0 overlap)")


if __name__ == "__main__":
    main()
