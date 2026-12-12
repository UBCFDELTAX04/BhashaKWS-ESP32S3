# System Architecture

BhashaKWS-ESP32S3 runs a fully offline, single-model bilingual keyword spotting pipeline on an ESP32-S3 N8R8.

```mermaid
flowchart LR
    A["INMP441 I2S Mic (16 kHz, I2S_NUM_0)"] --> B["Ring Buffer (24,000 samples / 1.5 s)"]
    B --> C["Sliding Window (1.0 s, 500 ms hop)"]
    C --> D["TFLM MicroFrontend (49x40 uint16, PCAN+Log)"]
    D --> E["INT8 Quantisation (scale 0.10248162, zp -128)"]
    E --> F["DS-CNN INT8 Model (65.48 KB, 8 classes)"]
    F --> G["Threshold (0.65) + 1.5 s Lockout"]
    G --> H["SSD1306 OLED (128x64 I2C 0x3C)"]
    G --> I["MAX98357A Speaker (I2S_NUM_1)"]
    J["Push Buttons (GPIO 10/11/12)"] --> G
```

## Runtime Memory Budget (Verified from `s12_peripheral_06_spk_fix` / `06_e2e` reports)
- **TFLM Tensor Arena:** `72,092 / 131,072 B` used (`128 KB` allocated, 16-byte aligned)
- **PSRAM Snapshot Buffer:** `32,000 B` (`16,000 × int16`)
- **I2S Capture Task:** FreeRTOS task pinned to Core 0 (`4,096 B` stack, priority 3)
- **Ring Buffer:** `24,000 × int16` (`48 KB`)
- **Flash Audio Announcement (`keyword_identified_audio.h`):** `34,128 B` `.rodata` (`17,064` samples @ `16 kHz`)
- **Feedback Self-Trigger Prevention:** Mic ingestion muted during playback + `150 ms` tail, followed by ring buffer reset.
