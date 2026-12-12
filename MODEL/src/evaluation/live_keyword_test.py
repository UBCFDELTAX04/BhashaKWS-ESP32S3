
import csv
import json
import pathlib
import time

import numpy as np
import sounddevice as sd
import tensorflow as tf

import sys

MODEL_DIR = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MODEL_DIR / "src" / "preprocessing"))
from frontend import compute_microfrontend

ROOT = MODEL_DIR
MODEL_PATH = MODEL_DIR / "models" / "int8" / "s10_bilingual_8class_int8.tflite"
CONFIG_PATH = MODEL_DIR / "configs" / "frontend_and_training.json"
RESULTS_PATH = MODEL_DIR / "reports" / "live_keyword_test_results.csv"

SAMPLE_RATE = 16000
DURATION = 1.0
SAMPLES = 16000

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

print("\n========== LIVE BILINGUAL KEYWORD TEST ==========")
print("Model:", MODEL_PATH.name)
print("Microphone sample rate:", SAMPLE_RATE)
print("Recording duration:", DURATION, "second")
print("Labels:", ", ".join(labels))
print("\nSpeak ONE keyword per attempt.")
print("Keep approximately 30 cm distance.")
print("Speak after the recording starts.")
print("No amplification or audio normalisation is applied.")

print("\nAvailable target keywords:")
print("English: stop | no | go")
print("Hindi:   बंद | नहीं | शुरू")
print("Type q to finish.\n")

if not RESULTS_PATH.exists():
    with open(RESULTS_PATH, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow([
            "attempt", "target", "prediction", "correct",
            "confidence", "rms", "peak"
        ])

attempt = 0

while True:
    target = input("\nKeyword you are about to speak: ").strip()

    if target.lower() == "q":
        break

    if target not in labels[2:]:
        print("Invalid target. Enter one of the six keywords exactly.")
        continue

    input("\nPress ENTER, then wait for RECORDING NOW...")

    print("Get ready...")
    time.sleep(1)

    print("RECORDING NOW — SPEAK!")
    try:
        audio = sd.rec(
            SAMPLES,
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="int16"
        )
        sd.wait()
    except Exception as e:
        print("Microphone recording failed:", e)
        print("Check microphone device and 16 kHz support.")
        continue

    pcm = audio[:, 0].copy()

    if len(pcm) != SAMPLES:
        print("Invalid recording length.")
        continue

    rms = float(np.sqrt(np.mean(pcm.astype(np.float64) ** 2)))
    peak = int(np.max(np.abs(pcm.astype(np.int32))))

    features = compute_microfrontend(pcm, fe_cfg)
    x = features.reshape(1, 49, 40, 1).astype(np.float32)

    x_q = np.clip(
        np.round(x / input_scale) + input_zp,
        -128,
        127
    ).astype(np.int8)

    interpreter.set_tensor(inp["index"], x_q)
    interpreter.invoke()

    output_q = interpreter.get_tensor(out["index"])[0]
    scores = (output_q.astype(np.float32) - output_zp) * output_scale

    predicted_idx = int(np.argmax(scores))
    prediction = labels[predicted_idx]
    confidence = float(scores[predicted_idx])
    correct = prediction == target

    attempt += 1

    print("\n========== RESULT ==========")
    print("Attempt:", attempt)
    print("You intended:", target)
    print("MODEL PREDICTION:", prediction)
    print("CONFIDENCE:", f"{confidence:.4f}")
    print("RMS:", round(rms, 2))
    print("Peak:", peak)
    print("\nAll class scores:")

    for i in np.argsort(scores)[::-1]:
        print(f"{labels[i]:12s}: {scores[i]:.4f}")

    print("\nRESULT:", "CORRECT" if correct else "INCORRECT")

    with open(RESULTS_PATH, "a", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow([
            attempt, target, prediction, correct,
            confidence, rms, peak
        ])

print("\n========== TEST FINISHED ==========")
print("Attempts:", attempt)
print("Results saved to:", RESULTS_PATH)
