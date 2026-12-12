
import json
import pathlib
import numpy as np
import soundfile as sf
import tensorflow as tf

import sys

MODEL_DIR = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MODEL_DIR / "src" / "preprocessing"))
from frontend import compute_microfrontend

ROOT = MODEL_DIR
MODEL_PATH = MODEL_DIR / "models" / "int8" / "s10_bilingual_8class_int8.tflite"
CONFIG_PATH = MODEL_DIR / "configs" / "frontend_and_training.json"

WAV_FILES = [
    ROOT / "mic_silence.wav",
    ROOT / "mic_normal_speech.wav",
    ROOT / "mic_loud_speech.wav",
]

WINDOW_SIZE = 16000


def main():
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    labels = config["labels_8class"]
    fe_cfg = config["microfrontend"]

    interpreter = tf.lite.Interpreter(model_path=str(MODEL_PATH))
    interpreter.allocate_tensors()

    input_detail = interpreter.get_input_details()[0]
    output_detail = interpreter.get_output_details()[0]

    input_scale, input_zp = input_detail["quantization"]
    output_scale, output_zp = output_detail["quantization"]

    print("\n========== MODEL METADATA ==========")
    print("Input:", input_detail["shape"], input_detail["dtype"])
    print("Input quantisation:", input_scale, input_zp)
    print("Output:", output_detail["shape"], output_detail["dtype"])
    print("Output quantisation:", output_scale, output_zp)
    print("Labels:", labels)

    if len(labels) != output_detail["shape"][-1]:
        raise ValueError("Label count does not match model output size")

    if input_detail["dtype"] != np.int8:
        raise TypeError("Expected INT8 model input")

    for wav_path in WAV_FILES:
        print(f"\n\n========== {wav_path.name} ==========")

        if not wav_path.exists():
            print("ERROR: File not found")
            continue

        pcm, sr = sf.read(str(wav_path), dtype="int16")

        if sr != 16000 or pcm.ndim != 1:
            print(f"ERROR: Expected mono 16kHz PCM16; got sr={sr}, shape={pcm.shape}")
            continue

        if len(pcm) < WINDOW_SIZE:
            print("ERROR: Recording is shorter than one second")
            continue

        num_windows = len(pcm) // WINDOW_SIZE
        print("Sample rate:", sr)
        print("Recording duration:", len(pcm) / sr, "seconds")
        print("Complete one-second windows:", num_windows)
        print("Trailing samples excluded:", len(pcm) % WINDOW_SIZE)

        for window_idx in range(num_windows):
            start = window_idx * WINDOW_SIZE
            segment = pcm[start:start + WINDOW_SIZE]

            segment_float = segment.astype(np.float64)
            rms = float(np.sqrt(np.mean(segment_float ** 2)))
            peak = int(np.max(np.abs(segment.astype(np.int32))))
            mean = float(np.mean(segment_float))

            print(f"\n--- Window {window_idx} ({window_idx}-{window_idx + 1}s) ---")
            print("RMS:", round(rms, 3))
            print("Peak:", peak)
            print("Mean:", round(mean, 3))

            features = compute_microfrontend(segment, fe_cfg)

            if features.shape != (49, 40):
                raise ValueError(f"Unexpected feature shape: {features.shape}")

            print("Feature mean/std:",
                  round(float(features.mean()), 5),
                  round(float(features.std()), 5))

            x = features.reshape(1, 49, 40, 1).astype(np.float32)

            x_q = np.clip(
                np.round(x / input_scale) + input_zp,
                -128,
                127
            ).astype(np.int8)

            lower_code_percentage = 100.0 * np.mean(x_q == -128)
            upper_code_percentage = 100.0 * np.mean(x_q == 127)

            print("INT8 minimum code (-128):",
             round(float(lower_code_percentage), 4), "%")
            print("INT8 maximum code (+127):",
            round(float(upper_code_percentage), 4), "%")

            print("Feature values above INT8 representable maximum:",
                int(np.sum(x > ((127 - input_zp) * input_scale))))
            print("Feature maximum:", float(x.max()))

            interpreter.set_tensor(input_detail["index"], x_q)
            interpreter.invoke()

            output_q = interpreter.get_tensor(output_detail["index"])[0]
            scores = (
                output_q.astype(np.float32) - output_zp
            ) * output_scale

            predicted_idx = int(np.argmax(scores))

            print("Class scores:")
            for i, label in enumerate(labels):
                print(
                    f"  {label:12s}: "
                    f"{float(scores[i]):.6f} "
                    f"(INT8={int(output_q[i])})"
                )

            print("PREDICTION:", labels[predicted_idx])
            print("CONFIDENCE:", round(float(scores[predicted_idx]), 6))
            print("Output score sum:", round(float(scores.sum()), 6))

    print("\n========== BASELINE TEST COMPLETE ==========")


if __name__ == "__main__":
    main()
