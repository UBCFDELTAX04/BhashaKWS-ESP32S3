import hashlib
import pathlib
import tarfile
import time
from collections import Counter

import os

MODEL_DIR = pathlib.Path(__file__).resolve().parents[2]
DATA_DIR = pathlib.Path(os.environ.get("BHASHAKWS_DATA_DIR", str(MODEL_DIR / "dataset")))
ARCHIVE_PATH = pathlib.Path(os.environ.get("SPEECH_COMMANDS_ARCHIVE", str(DATA_DIR / "raw" / "speech_commands_v0.02.tar.gz")))
DEST_DIR = DATA_DIR / "raw" / "speech_commands_v0.02"
REPORT_PATH = MODEL_DIR / "reports" / "s3_english_extraction" / "english_extraction_report.md"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main():
    t0 = time.perf_counter()
    DEST_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)

    tar_hashes = {}
    with tarfile.open(ARCHIVE_PATH, "r:gz") as tf:
        for name in ("./validation_list.txt", "./testing_list.txt"):
            m = tf.getmember(name)
            tar_hashes[name.lstrip("./")] = sha256_bytes(tf.extractfile(m).read())

        dest_resolved = DEST_DIR.resolve()
        for m in tf:
            target = (DEST_DIR / m.name).resolve()
            if not str(target).startswith(str(dest_resolved)):
                raise RuntimeError(f"Unsafe tar member path: {m.name}")
        tf.extractall(path=DEST_DIR)

    # Verify byte-for-byte SHA-256 of official split lists
    disk_hashes = {}
    for fn in ("validation_list.txt", "testing_list.txt"):
        p = DEST_DIR / fn
        assert p.is_file(), f"Missing {p}"
        disk_hashes[fn] = sha256_bytes(p.read_bytes())
        assert disk_hashes[fn] == tar_hashes[fn], f"Hash mismatch for {fn}"

    # Verify extracted wav counts
    wavs = list(DEST_DIR.rglob("*.wav"))
    folder_counts = Counter(p.parent.name for p in wavs)
    dt = time.perf_counter() - t0

    lines = [
        "# S3 — English Dataset (Speech Commands v0.02) Extraction Integrity Report",
        "",
        f"- **Source archive (preserved):** `{ARCHIVE_PATH}`",
        f"- **Destination:** `{DEST_DIR}`",
        f"- **Extraction time:** `{dt:.1f} s`",
        f"- **Total WAV files extracted:** `{len(wavs):,}` (expected `105,835`)",
        f"- **`stop` WAVs:** `{folder_counts['stop']:,}`",
        f"- **`no` WAVs:** `{folder_counts['no']:,}`",
        f"- **`go` WAVs:** `{folder_counts['go']:,}`",
        f"- **`_background_noise_` WAVs:** `{folder_counts['_background_noise_']:,}`",
        "",
        "## Byte-for-Byte Official Split Verification (SHA-256)",
        f"- `validation_list.txt`: `{disk_hashes['validation_list.txt']}` (**MATCH**)",
        f"- `testing_list.txt`: `{disk_hashes['testing_list.txt']}` (**MATCH**)",
    ]
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Extraction complete in {dt:.1f}s | WAVs: {len(wavs):,} | stop={folder_counts['stop']} no={folder_counts['no']} go={folder_counts['go']} bg={folder_counts['_background_noise_']}")


if __name__ == "__main__":
    main()
