
import os
import csv
import json
import time
import random
import wave
from datetime import datetime
from pathlib import Path
from collections import Counter, defaultdict

import numpy as np
import sounddevice as sd
import tensorflow as tf
from tensorflow.lite.experimental.microfrontend.python.ops import audio_microfrontend_op


# ============================================================
# CONFIGURATION
# ============================================================

MODEL_DIR = Path(__file__).resolve().parents[2]
PROJECT = MODEL_DIR.parent

MODEL_PATH = MODEL_DIR / "models" / "int8" / "s10_bilingual_8class_int8.tflite"

SAMPLE_RATE = 16000
RECORD_SECONDS = 2
WINDOW_SECONDS = 1
WINDOW_HOP_SECONDS = 0.1
MIN_VALID_RMS = 50
RETRIES_PER_TRIAL = 3

OUTPUT_DIR = PROJECT / "live_tests" / (
    "repeated_60_trial_" + datetime.now().strftime("%Y%m%d_%H%M%S")
)

RECORDINGS_DIR = OUTPUT_DIR / "recordings"

LABELS = [
    "_silence_",
    "_unknown_",
    "stop",
    "no",
    "go",
    "बंद",
    "नहीं",
    "शुरू",
]

TARGETS = [
    ("English", "stop"),
    ("English", "no"),
    ("English", "go"),
    ("Hindi", "बंद"),
    ("Hindi", "नहीं"),
    ("Hindi", "शुरू"),
]


# ============================================================
# AUDIO AND FILE UTILITIES
# ============================================================

def save_wav(path, audio):
    audio = np.asarray(audio, dtype=np.int16)

    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(audio.tobytes())


def record_audio():
    print("\nRecording for 2 seconds... Speak the keyword once.")

    recording = sd.rec(
        int(RECORD_SECONDS * SAMPLE_RATE),
        samplerate=SAMPLE_RATE,
        channels=1,
        dtype="int16",
    )

    sd.wait()
    return recording.flatten()


def select_best_window(audio):
    window_size = SAMPLE_RATE * WINDOW_SECONDS
    hop_size = int(SAMPLE_RATE * WINDOW_HOP_SECONDS)

    best_rms = -1
    best_start = 0
    best_window = None

    for start in range(0, len(audio) - window_size + 1, hop_size):
        window = audio[start:start + window_size]

        rms = float(np.sqrt(np.mean(window.astype(np.float64) ** 2)))

        if rms > best_rms:
            best_rms = rms
            best_start = start
            best_window = window.copy()

    return best_window, best_start, best_rms


# ============================================================
# EXACT S7 MICROFRONTEND
# ============================================================

def extract_features(audio):
    audio = np.asarray(audio, dtype=np.int16)

    if len(audio) != SAMPLE_RATE:
        raise ValueError(
            f"Expected 16000 samples, received {len(audio)}"
        )

    features = audio_microfrontend_op.audio_microfrontend(
        audio,
        sample_rate=16000,
        window_size=30,
        window_step=20,
        num_channels=40,
        upper_band_limit=7500.0,
        lower_band_limit=125.0,
        smoothing_bits=10,
        even_smoothing=0.025,
        odd_smoothing=0.06,
        min_signal_remaining=0.05,
        enable_pcan=True,
        pcan_strength=0.95,
        pcan_offset=80.0,
        gain_bits=21,
        enable_log=True,
        scale_shift=6,
        left_context=0,
        right_context=0,
        frame_stride=1,
        zero_padding=False,
        out_scale=1,
    )

    features = np.asarray(features, dtype=np.float32)
    features = features * 0.0390625

    features = np.squeeze(features)

    if features.shape != (49, 40):
        raise ValueError(
            f"Unexpected frontend shape: {features.shape}"
        )

    return features


# ============================================================
# LOAD INT8 MODEL
# ============================================================

def load_model():
    if not MODEL_PATH.exists():
        raise FileNotFoundError(MODEL_PATH)

    interpreter = tf.lite.Interpreter(
        model_path=str(MODEL_PATH)
    )

    interpreter.allocate_tensors()

    input_details = interpreter.get_input_details()[0]
    output_details = interpreter.get_output_details()[0]

    print("\nModel loaded:")
    print("Input shape:", input_details["shape"])
    print("Input dtype:", input_details["dtype"])
    print("Input quantisation:", input_details["quantization"])
    print("Output shape:", output_details["shape"])
    print("Output quantisation:", output_details["quantization"])

    if tuple(input_details["shape"]) != (1, 49, 40, 1):
        raise ValueError("Unexpected model input shape.")

    if input_details["dtype"] != np.int8:
        raise ValueError("Expected an INT8 model input.")

    return interpreter, input_details, output_details


def run_inference(audio, interpreter, input_details, output_details):
    features = extract_features(audio)

    scale, zero_point = input_details["quantization"]

    if scale == 0:
        raise ValueError("Invalid input quantisation scale.")

    quantised = np.round(features / scale + zero_point)
    quantised = np.clip(quantised, -128, 127).astype(np.int8)

    model_input = quantised.reshape(1, 49, 40, 1)

    interpreter.set_tensor(input_details["index"], model_input)
    interpreter.invoke()

    output = interpreter.get_tensor(output_details["index"])[0]

    output_scale, output_zero_point = output_details["quantization"]

    scores = (
        output.astype(np.float32) - output_zero_point
    ) * output_scale

    predicted_index = int(np.argmax(scores))

    return (
        LABELS[predicted_index],
        float(scores[predicted_index]),
        float(scores[0:8][LABELS.index(TARGET_CURRENT)]),
        features,
    )


# ============================================================
# TRIAL ORDER
# ============================================================


def create_trial_order():
    trials = []

    for language, keyword in TARGETS:
        trials.extend([(language, keyword)] * 10)

    random.shuffle(trials)

    # Verify exactly 10 trials per keyword.
    counts = Counter(keyword for _, keyword in trials)

    for _, keyword in TARGETS:
        assert counts[keyword] == 10, (
            f"Incorrect trial count for {keyword}"
        )

    return trials


# ============================================================
# REPORT GENERATION
# ============================================================

def write_reports(results, completed):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Detailed results
    if results:
        with open(
            OUTPUT_DIR / "results.csv",
            "w",
            newline="",
            encoding="utf-8-sig",
        ) as file:
            writer = csv.DictWriter(
                file,
                fieldnames=list(results[0].keys()),
            )
            writer.writeheader()
            writer.writerows(results)

    # Per-keyword summary
    keyword_rows = []

    for language, keyword in TARGETS:
        rows = [r for r in results if r["target"] == keyword]
        correct = sum(r["correct"] for r in rows)
        total = len(rows)

        keyword_rows.append({
            "language": language,
            "keyword": keyword,
            "correct": correct,
            "incorrect": total - correct,
            "valid_trials": total,
            "accuracy_percent": round(
                100 * correct / total, 2
            ) if total else 0,
            "mean_target_score": round(
                float(np.mean([r["target_score"] for r in rows])), 4
            ) if rows else 0,
            "mean_correct_confidence": round(
                float(np.mean([
                    r["confidence"] for r in rows if r["correct"]
                ])), 4
            ) if any(r["correct"] for r in rows) else 0,
            "mean_incorrect_confidence": round(
                float(np.mean([
                    r["confidence"] for r in rows if not r["correct"]
                ])), 4
            ) if any(not r["correct"] for r in rows) else 0,
        })

    with open(
        OUTPUT_DIR / "per_keyword_summary.csv",
        "w",
        newline="",
        encoding="utf-8-sig",
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=list(keyword_rows[0].keys()),
        )
        writer.writeheader()
        writer.writerows(keyword_rows)

    # Language summary
    language_rows = []

    for language in ["English", "Hindi"]:
        rows = [r for r in results if r["language"] == language]
        correct = sum(r["correct"] for r in rows)

        language_rows.append({
            "language": language,
            "correct": correct,
            "incorrect": len(rows) - correct,
            "valid_trials": len(rows),
            "accuracy_percent": round(
                100 * correct / len(rows), 2
            ) if rows else 0,
        })

    with open(
        OUTPUT_DIR / "per_language_summary.csv",
        "w",
        newline="",
        encoding="utf-8-sig",
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=list(language_rows[0].keys()),
        )
        writer.writeheader()
        writer.writerows(language_rows)

    # Confusion matrix
    matrix = defaultdict(Counter)

    for row in results:
        matrix[row["target"]][row["prediction"]] += 1

    with open(
        OUTPUT_DIR / "confusion_matrix.csv",
        "w",
        newline="",
        encoding="utf-8-sig",
    ) as file:
        writer = csv.writer(file)
        writer.writerow(["Target"] + LABELS)

        for target in LABELS:
            writer.writerow(
                [target] + [
                    matrix[target][prediction]
                    for prediction in LABELS
                ]
            )

    # Text report
    correct_total = sum(r["correct"] for r in results)
    total = len(results)

    with open(
        OUTPUT_DIR / "summary.txt",
        "w",
        encoding="utf-8",
    ) as file:
        file.write("REPEATED 60-TRIAL KEYWORD TEST\n")
        file.write("=" * 40 + "\n\n")

        file.write(f"Completed: {completed}/60\n")
        file.write(f"Valid trials: {total}/60\n")
        file.write(f"Correct: {correct_total}\n")
        file.write(f"Incorrect: {total - correct_total}\n")

        file.write(
            f"Overall accuracy: "
            f"{100 * correct_total / total:.2f}%\n\n"
            if total else "Overall accuracy: N/A\n\n"
        )

        file.write("PER-KEYWORD RESULTS\n")
        file.write("-" * 40 + "\n")

        for row in keyword_rows:
            file.write(
                f"{row['keyword']}: "
                f"{row['correct']}/{row['valid_trials']} "
                f"({row['accuracy_percent']}%)\n"
            )

        file.write("\nLANGUAGE RESULTS\n")
        file.write("-" * 40 + "\n")

        for row in language_rows:
            file.write(
                f"{row['language']}: "
                f"{row['correct']}/{row['valid_trials']} "
                f"({row['accuracy_percent']}%)\n"
            )


# ============================================================
# MAIN TEST
# ============================================================

def main():
    global TARGET_CURRENT

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)

    print("=" * 55)
    print("BILINGUAL KEYWORD TEST - 60 VALID TRIALS")
    print("=" * 55)

    print("\nTargets:")
    for language, keyword in TARGETS:
        print(f"{language}: {keyword} (10 trials)")

    print("\nMicrophone devices:")
    print(sd.query_devices())

    input("\nPress ENTER when ready to begin...")

    interpreter, input_details, output_details = load_model()

    trial_order = create_trial_order()
    results = []
    keyword_counts = Counter()

    completed = 0
    stop_test = False

    for scheduled_number, (language, keyword) in enumerate(
        trial_order, start=1
    ):
        TARGET_CURRENT = keyword
        valid = False

        for attempt in range(1, RETRIES_PER_TRIAL + 1):
            print("\n" + "=" * 55)
            print(f"Scheduled trial: {scheduled_number}/60")
            print(f"Language: {language}")
            print(f"TARGET: {keyword}")
            print(
                f"Valid attempts for this keyword: "
                f"{keyword_counts[keyword]}/10"
            )

            print(f"\nGet ready. Recording begins in 3...")
            time.sleep(1)
            print("2...")
            time.sleep(1)
            print("1...")
            time.sleep(1)

            audio = record_audio()

            original_rms = float(
                np.sqrt(np.mean(audio.astype(np.float64) ** 2))
            )

            window, start_sample, window_rms = select_best_window(audio)

            if window is None or window_rms < MIN_VALID_RMS:
                print(
                    f"INVALID CAPTURE: selected RMS = "
                    f"{window_rms:.2f}"
                )
                print(f"Retry {attempt}/{RETRIES_PER_TRIAL}")
                continue

            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

            stem = (
                f"{completed + 1:02d}_{keyword}_{timestamp}"
                .replace(" ", "_")
            )

            original_path = RECORDINGS_DIR / f"{stem}_original.wav"
            selected_path = RECORDINGS_DIR / f"{stem}_selected.wav"

            save_wav(original_path, audio)
            save_wav(selected_path, window)

            features = extract_features(window)

            scale, zero_point = input_details["quantization"]
            q = np.round(features / scale + zero_point)
            q = np.clip(q, -128, 127).astype(np.int8)

            interpreter.set_tensor(
                input_details["index"],
                q.reshape(1, 49, 40, 1),
            )
            interpreter.invoke()

            output = interpreter.get_tensor(
                output_details["index"]
            )[0]

            output_scale, output_zero_point = (
                output_details["quantization"]
            )

            scores = (
                output.astype(np.float32) - output_zero_point
            ) * output_scale

            predicted_index = int(np.argmax(scores))
            prediction = LABELS[predicted_index]

            target_index = LABELS.index(keyword)
            target_score = float(scores[target_index])
            confidence = float(scores[predicted_index])

            correct = prediction == keyword

            peak = int(np.max(np.abs(window.astype(np.int32))))
            mean = float(np.mean(window.astype(np.float64)))

            completed += 1
            keyword_counts[keyword] += 1

            row = {
                "trial": completed,
                "timestamp": timestamp,
                "language": language,
                "target": keyword,
                "prediction": prediction,
                "correct": int(correct),
                "confidence": round(confidence, 6),
                "target_score": round(target_score, 6),
                "original_rms": round(original_rms, 3),
                "selected_rms": round(window_rms, 3),
                "peak": peak,
                "mean": round(mean, 3),
                "feature_mean": round(float(np.mean(features)), 6),
                "feature_std": round(float(np.std(features)), 6),
                "window_start_seconds": round(
                    start_sample / SAMPLE_RATE, 3
                ),
                "original_audio": str(original_path),
                "selected_audio": str(selected_path),
            }

            results.append(row)
            valid = True

            print("\nRESULT")
            print("Target:", keyword)
            print("Prediction:", prediction)
            print("Confidence:", f"{confidence:.4f}")
            print("Target score:", f"{target_score:.4f}")
            print("Selected RMS:", f"{window_rms:.2f}")
            print("Outcome:", "CORRECT" if correct else "INCORRECT")
            print(
                f"Progress: {keyword_counts[keyword]}/10 "
                f"for {keyword}"
            )

            break

        if not valid:
            print(
                "\nSTOPPING: three capture attempts failed "
                "for this scheduled trial."
            )
            stop_test = True
            break

    write_reports(results, completed)

    correct_total = sum(r["correct"] for r in results)

    print("\n" + "=" * 55)
    print("TEST FINISHED")
    print("=" * 55)

    print(f"Valid trials: {completed}/60")
    print(f"Correct: {correct_total}")
    print(f"Incorrect: {completed - correct_total}")

    if completed:
        print(
            f"Overall accuracy: "
            f"{100 * correct_total / completed:.2f}%"
        )

    print("\nPER-KEYWORD ACCURACY")

    for language, keyword in TARGETS:
        rows = [r for r in results if r["target"] == keyword]
        correct = sum(r["correct"] for r in rows)

        print(
            f"{keyword}: {correct}/{len(rows)} "
            f"({100 * correct / len(rows):.1f}%)"
            if rows else f"{keyword}: 0/0 (not tested)"
        )

    if stop_test:
        print("\nWARNING: Test incomplete. Do not treat as a 60-trial result.")

    print("\nResults saved to:")
    print(OUTPUT_DIR)


if __name__ == "__main__":
    main()
