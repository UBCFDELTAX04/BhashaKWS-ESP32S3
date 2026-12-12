import io
import json
import pathlib
import re
import unicodedata

import av
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import soundfile as sf

import os

MODEL_DIR = pathlib.Path(__file__).resolve().parents[2]
DATA_DIR = pathlib.Path(os.environ.get("BHASHAKWS_DATA_DIR", str(MODEL_DIR / "dataset")))
CONFIG_PATH = MODEL_DIR / "configs" / "s6_hindi_extraction.json"
SPK_SPLIT_CSV = MODEL_DIR / "manifests" / "hindi_speaker_split.csv"
BG_DIR = DATA_DIR / "raw" / "speech_commands_v0.02" / "_background_noise_"
OUT_CLIPS = DATA_DIR / "clips" / "aux_s8"
OUT_MANIFEST = MODEL_DIR / "manifests" / "s8_aux_clips.csv"

SEED = 59185
SR = 16000
WIN = 16000
FORBIDDEN = {"बंद", "बन्द", "नहीं", "नही", "शुरू"}


def tokenize_devanagari(text: str) -> list[str]:
    nfc = unicodedata.normalize("NFC", str(text))
    return [t for t in re.split(r"[\s।,.?!;:\"'()\[\]-]+", nfc) if t]


def decode_pyav_pcm16(raw_bytes: bytes) -> np.ndarray:
    with av.open(io.BytesIO(raw_bytes)) as container:
        stream = container.streams.audio[0]
        resampler = av.AudioResampler(format="s16", layout="mono", rate=SR)
        chunks = []
        for frame in container.decode(stream):
            for res in resampler.resample(frame):
                chunks.append(res.to_ndarray())
        for res in resampler.resample(None):
            chunks.append(res.to_ndarray())
    return np.concatenate(chunks, axis=1).reshape(-1)


def main():
    rng = np.random.default_rng(SEED)
    (OUT_CLIPS / "_silence_").mkdir(parents=True, exist_ok=True)
    (OUT_CLIPS / "_unknown_").mkdir(parents=True, exist_ok=True)

    rows = []

    # 1. _silence_ from Speech Commands _background_noise_ (file-disjoint across splits)
    bg_files = sorted(p for p in BG_DIR.glob("*.wav"))
    assert len(bg_files) == 6, f"Expected 6 bg noise files, found {len(bg_files)}"
    # 4 train, 1 val, 1 test
    bg_assign = {
        bg_files[0].name: ("train", 90),
        bg_files[1].name: ("train", 90),
        bg_files[2].name: ("train", 90),
        bg_files[3].name: ("train", 90),
        bg_files[4].name: ("val", 70),
        bg_files[5].name: ("test", 70),
    }
    for bf in bg_files:
        split, n_clips = bg_assign[bf.name]
        data, sr = sf.read(str(bf), dtype="int16")
        assert sr == SR and data.ndim == 1 and len(data) >= WIN
        max_start = len(data) - WIN
        starts = rng.integers(0, max_start + 1, size=n_clips)
        for j, st in enumerate(starts):
            seg = data[st : st + WIN]
            # Scale down to realistic low/moderate background or silence level
            scale = float(rng.uniform(0.0, 0.25))
            clip = np.clip(np.round(seg.astype(np.float32) * scale), -32768, 32767).astype(np.int16)
            cid = f"{split}_sil_{bf.stem}_{j:03d}"
            out_p = OUT_CLIPS / "_silence_" / f"{cid}.wav"
            sf.write(str(out_p), clip, SR, subtype="PCM_16")
            rows.append({
                "clip_id": cid, "clip_path": str(out_p), "label": "_silence_",
                "assigned_split": split, "speaker_id": -1, "source": bf.name,
            })

    # Add pure digital/near-zero silence clips per split (40 train, 10 val, 10 test)
    for split, n_zero in (("train", 40), ("val", 10), ("test", 10)):
        for j in range(n_zero):
            amp = int(rng.integers(0, 4))
            clip = rng.integers(-amp, amp + 1, size=WIN, dtype=np.int16) if amp > 0 else np.zeros(WIN, dtype=np.int16)
            cid = f"{split}_sil_zero_{j:03d}"
            out_p = OUT_CLIPS / "_silence_" / f"{cid}.wav"
            sf.write(str(out_p), clip, SR, subtype="PCM_16")
            rows.append({
                "clip_id": cid, "clip_path": str(out_p), "label": "_silence_",
                "assigned_split": split, "speaker_id": -2, "source": "digital_silence",
            })

    # 2. Hindi _unknown_ from non-target Kathbath sentences (speaker-disjoint)
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    raw_dir = pathlib.Path(cfg["paths"]["raw_kathbath_dir"])
    spk_df = pd.read_csv(SPK_SPLIT_CSV)
    spk_to_split = dict(zip(spk_df["speaker_id"].astype(int), spk_df["assigned_split"]))

    quotas = {"train": 1000, "val": 150, "test": 200}
    got = {"train": 0, "val": 0, "test": 0}

    shard_paths = sorted((raw_dir / "hindi").glob("*.parquet"))
    rng.shuffle(shard_paths)

    for sp in shard_paths:
        if all(got[k] >= quotas[k] for k in quotas):
            break
        tbl = pq.read_table(sp, columns=["fname", "text", "speaker_id", "duration", "audio_filepath"])
        df = tbl.to_pandas()
        # Deterministic shuffle per shard
        perm = rng.permutation(len(df))
        for idx in perm:
            if all(got[k] >= quotas[k] for k in quotas):
                break
            r = df.iloc[idx]
            spk = int(r["speaker_id"])
            split = spk_to_split.get(spk)
            if split is None or got[split] >= quotas[split]:
                continue
            if float(r["duration"]) < 1.5:
                continue
            toks = set(tokenize_devanagari(r["text"]))
            if toks & FORBIDDEN:
                continue
            af = r["audio_filepath"]
            raw_bytes = af.get("bytes") if isinstance(af, dict) else None
            if not raw_bytes:
                continue
            try:
                pcm = decode_pyav_pcm16(raw_bytes)
            except Exception:
                continue
            if len(pcm) < WIN:
                continue
            # Take a centered 1.0s speech window and verify non-silent
            mid = len(pcm) // 2
            st = max(0, mid - WIN // 2)
            clip = pcm[st : st + WIN]
            rms = float(np.sqrt(np.mean((clip.astype(np.float32) / 32768.0) ** 2)))
            if rms < 0.01:
                continue
            cid = f"{split}_unk_{spk}_{pathlib.Path(str(r['fname'])).stem}"
            out_p = OUT_CLIPS / "_unknown_" / f"{cid}.wav"
            sf.write(str(out_p), clip, SR, subtype="PCM_16")
            rows.append({
                "clip_id": cid, "clip_path": str(out_p), "label": "_unknown_",
                "assigned_split": split, "speaker_id": spk, "source": str(r["fname"]),
            })
            got[split] += 1

    out_df = pd.DataFrame(rows)
    out_df.to_csv(OUT_MANIFEST, index=False, encoding="utf-8-sig")
    print("S8 auxiliary clips created:")
    print(pd.crosstab(out_df["label"], out_df["assigned_split"]))


if __name__ == "__main__":
    main()
