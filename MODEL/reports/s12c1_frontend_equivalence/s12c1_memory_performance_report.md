# S12C.1 — Memory & Performance Report (ESP32-S3 COM8)

## Observed Firmware Logs
- `Model AllocateTensors: kTfLiteOk | arena_used=72092 / 131072 bytes`
- `FrontendPopulateState: OK | sizeof(FrontendState)=136`
- `Internal heap before FE: 205532 B | after FE: 193860 B | FE alloc delta: 11672 B`
- `Internal heap after FE free: 205532 B`
- **Frontend processing time (6 × 1.0 s windows):** min `25.25 ms`, max `28.15 ms`, mean `27.17 ms`
- **Model arena status (`Chirale_TensorFlowLite 2.0.0`):** `72,092 / 131,072` bytes (`70.40 KB`) allocated cleanly alongside the frontend (`0` disturbance; tighter than the `123,404 B` seen under `Adafruit TensorFlow Lite 1.2.5` in S12B).
