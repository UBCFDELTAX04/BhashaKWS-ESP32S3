
import csv
import json
import random
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import sounddevice as sd
import soundfile as sf
import tensorflow as tf

import sys

MODEL_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MODEL_DIR / "src" / "preprocessing"))
from frontend import compute_microfrontend


# ============================================================
# CONFIGURATION
# ============================================================

ROOT = MODEL_DIR.parent

MODEL_PATH = MODEL_DIR / "models" / "int8" / "s10_bilingual_8class_int8.tflite"
CONFIG_PATH = MODEL_DIR / "configs" / "frontend_and_training.json"

SAMPLE_RATE = 16000
SAMPLES = 16000
RECORD_SECONDS = 1
PREPARE_SECONDS = 3

ENGLISH = ["stop", "no", "go"]
HINDI = ["बंद", "नहीं", "शुरू"]

# Four additional randomly selected keywords
EXTRA_TRIALS = 4

# Each execution creates a separate results folder
RUN_ID = datetime.now().strftime("%Y%m%d_%H%M%S")
OUTPUT_DIR = ROOT / "live_tests" / f"random_test_{RUN_ID}"
AUDIO_DIR = OUTPUT_DIR / "recordings"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
AUDIO_DIR.mkdir(parents=True, exist_ok=True)

CSV_PATH = OUTPUT_DIR / "results.csv"


# ============================================================
# LOAD CONFIGURATION AND MODEL
# ============================================================

config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))

labels = config["labels_8class"]
fe_cfg = config["microfrontend"]

interpreter = tf.lite.Interpreter(model_path=str(MODEL_PATH))
interpreter.allocate_tensors()

inp = interpreter.get_input_details()[0]
out = interpreter.get_output_details()[0]

input_scale, input_zp = inp["quantization"]
output_scale, output_zp = out["quantization"]

if inp["dtype"] != np.int8:
    raise TypeError("Expected INT8 model input")

if inp["shape"].tolist() != [1, 49, 40, 1]:
    raise ValueError(f"Unexpected model input shape: {inp['shape']}")

if out["shape"].tolist() != [1, 8]:
    raise ValueError(f"Unexpected model output shape: {out['shape']}")


# ============================================================
# GENERATE RANDOMISED 10-TRIAL TEST
# ============================================================

mandatory = ENGLISH + HINDI
extra = [random.choice(ENGLISH + HINDI) for _ in range(EXTRA_TRIALS)]

test_sequence = mandatory + extra
random.shuffle(test_sequence)

# Verify test composition
assert len(test_sequence) == 10
assert all(word in test_sequence for word in ENGLISH)
assert all(word in test_sequence for word in HINDI)


# ============================================================
# RESULTS STORAGE
# ============================================================

results = []

with open(CSV_PATH, "w", newline="", encoding="utf-8-sig") as f:
    writer = csv.writer(f)
    writer.writerow([
        "trial",
        "language",
        "target",
        "prediction",
        "correct",
        "confidence",
        "target_score",
        "rms",
        "peak",
        "feature_mean",
        "feature_std",
        "audio_file"
    ])


# ============================================================
# DISPLAY TEST INFORMATION
# ============================================================

print("\n" + "=" * 55)
print("       RANDOMISED BILINGUAL KEYWORD TEST")
print("=" * 55)

print("Model:", MODEL_PATH.name)
print("Frontend: Exact S7 MicroFrontend")
print("Trials:", len(test_sequence))
print("Recording:", RECORD_SECONDS, "second per keyword")
print("Preparation time:", PREPARE_SECONDS, "seconds")

print("\nEnglish keywords:", ", ".join(ENGLISH))
print("Hindi keywords:", ", ".join(HINDI))

print("\nA random sequence of 10 targets has been generated.")
print("All six keywords are guaranteed to appear.")
print("\nIMPORTANT:")
print("- Speak only the displayed keyword.")
print("- Use normal speaking volume.")
print("- Maintain approximately 30 cm microphone distance.")
print("- Do not speak before SPEAK NOW appears.")
print("- Do not say the word more than once per recording.")

input("\nPress ENTER to start the 10-trial test...")


# ============================================================
# RUN TEST
# ============================================================

for trial, target in enumerate(test_sequence, start=1):

    language = "English" if target in ENGLISH else "Hindi"

    print("\n" + "=" * 55)
    print(f"                 TRIAL {trial}/10")
    print("=" * 55)

    print("\nYOUR KEYWORD IS:")
    print(f"\n             >>>  {target}  <<<")
    print("\nLanguage:", language)

    print(f"\nPrepare to speak in {PREPARE_SECONDS} seconds.")

    for count in range(PREPARE_SECONDS, 0, -1):
        print(f"  {count}...")
        time.sleep(1)

    print("\n>>> SPEAK NOW! <<<")

    try:
        audio = sd.rec(
            SAMPLES,
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="int16"
        )
        sd.wait()

    except Exception as e:
        print("MICROPHONE ERROR:", e)
        print("Test stopped. Check microphone connection.")
        break

    pcm = audio[:, 0].copy()

    if len(pcm) != SAMPLES:
        print("Invalid recording length. Trial skipped.")
        continue

    # Preserve the original recording
    audio_path = AUDIO_DIR / f"trial_{trial:02d}_{target}.wav"
    sf.write(str(audio_path), pcm, SAMPLE_RATE, subtype="PCM_16")

    # Audio measurements
    pcm_float = pcm.astype(np.float64)

    rms = float(np.sqrt(np.mean(pcm_float ** 2)))
    peak = int(np.max(np.abs(pcm.astype(np.int32))))

    # Exact S7 MicroFrontend
    features = compute_microfrontend(pcm, fe_cfg)

    if features.shape != (49, 40):
        raise ValueError(f"Unexpected frontend output: {features.shape}")

    x = features.reshape(1, 49, 40, 1).astype(np.float32)

    # S10 INT8 input quantisation
    x_q = np.clip(
        np.round(x / input_scale) + input_zp,
        -128,
        127
    ).astype(np.int8)

    # INT8 inference
    interpreter.set_tensor(inp["index"], x_q)
    interpreter.invoke()

    output_q = interpreter.get_tensor(out["index"])[0]

    scores = (
        output_q.astype(np.float32) - output_zp
    ) * output_scale

    predicted_idx = int(np.argmax(scores))
    prediction = labels[predicted_idx]

    confidence = float(scores[predicted_idx])
    target_idx = labels.index(target)
    target_score = float(scores[target_idx])

    correct = prediction == target

    # Store results
    result = {
        "trial": trial,
        "language": language,
        "target": target,
        "prediction": prediction,
        "correct": correct,
        "confidence": confidence,
        "target_score": target_score,
        "rms": rms,
        "peak": peak,
        "feature_mean": float(features.mean()),
        "feature_std": float(features.std()),
        "audio_file": str(audio_path.relative_to(OUTPUT_DIR))
    }

    results.append(result)

    with open(CSV_PATH, "a", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow([
            trial,
            language,
            target,
            prediction,
            correct,
            confidence,
            target_score,
            rms,
            peak,
            features.mean(),
            features.std(),
            result["audio_file"]
        ])

    # Immediate feedback
    print("\n---------- INFERENCE RESULT ----------")
    print("Expected keyword :", target)
    print("Model prediction :", prediction)
    print("Confidence       :", f"{confidence * 100:.2f}%")
    print("Target score     :", f"{target_score * 100:.2f}%")
    print("Audio RMS        :", round(rms, 2))
    print("Audio peak       :", peak)

    if correct:
        print("\nRESULT: CORRECT")
    else:
        print("\nRESULT: INCORRECT")

    print("\nTop predictions:")
    for idx in np.argsort(scores)[::-1][:3]:
        print(f"  {labels[idx]:12s}: {scores[idx] * 100:.2f}%")

    print("--------------------------------------")

    if trial < len(test_sequence):
        input("\nPress ENTER for the next keyword...")


# ============================================================
# FINAL ANALYSIS
# ============================================================

print("\n\n" + "=" * 55)
print("             FINAL TEST REPORT")
print("=" * 55)

if not results:
    print("No successful trials were recorded.")

else:
    total = len(results)
    correct_count = sum(r["correct"] for r in results)
    accuracy = correct_count / total * 100

    print(f"\nCompleted trials: {total}/10")
    print(f"Correct: {correct_count}")
    print(f"Incorrect: {total - correct_count}")
    print(f"Overall accuracy: {accuracy:.2f}%")

    print("\nLANGUAGE-WISE PERFORMANCE")

    for language in ["English", "Hindi"]:
        subset = [r for r in results if r["language"] == language]

        if subset:
            hits = sum(r["correct"] for r in subset)
            print(
                f"{language}: {hits}/{len(subset)} "
                f"({hits / len(subset) * 100:.2f}%)"
            )

    print("\nKEYWORD-WISE PERFORMANCE")

    for word in ENGLISH + HINDI:
        subset = [r for r in results if r["target"] == word]

        if subset:
            hits = sum(r["correct"] for r in subset)
            print(
                f"{word:12s}: {hits}/{len(subset)} "
                f"({hits / len(subset) * 100:.2f}%)"
            )

    print("\nDETAILED TRIAL SUMMARY")

    for r in results:
        status = "PASS" if r["correct"] else "FAIL"
        print(
            f"Trial {r['trial']:02d}: "
            f"{r['target']:12s} -> "
            f"{r['prediction']:12s} "
            f"{status} "
            f"({r['confidence'] * 100:.1f}%)"
        )

print("\nResults CSV:", CSV_PATH)
print("Original recordings:", AUDIO_DIR)
print("\n========== TEST COMPLETE ==========")

