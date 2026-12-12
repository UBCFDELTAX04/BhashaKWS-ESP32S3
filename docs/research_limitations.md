# Research Limitations & Open Issues

1. **Live Hindi Recognition Domain Shift (`S12-PERIPHERAL-06A`):**
   - Although offline held-out Hindi accuracy is `0.9288` (`n = 1,559`), live INMP441 close-mic testing reported `0/15` on Hindi target keywords (`बंद`, `नहीं`, `शुरू`) on the unmodified raw PCM path. Contributing factors documented in `MODEL/reports/s12_peripheral_06a_investigation/s12_peripheral_06a_investigation_report.md` include close-mic DC drift and acoustic/microphone domain shift between Kathbath sentence recordings and live INMP441 capture.
2. **False Activations on `_unknown_` Speech:**
   - Offline `_unknown_` false activation rate is `27.80%` (`139 / 500` clips). Confidence thresholding (`0.65`) and `1.5 s` lockout help suppress spurious triggers, but continuous open-vocabulary speech remains challenging.
3. **Class Imbalance for `बंद`:**
   - Test support for `बंद` is small (`n = 84`) relative to `नहीं` (`n = 1,282`), reflecting fewer occurrences in Kathbath Hindi.
4. **Pending Physical Verification:**
   - Per `ESP32S3_FIRMWARE/testing/standalone_repair_report.md`, the 3× USB cold power-cycle standalone test (no Serial Monitor attached) is marked pending physical user confirmation.
   - No physical hardware flashing or live speech test was executed during repository preparation (source inspection and byte/hash checks only).
5. **Forced Aligner License:**
   - `MahmoudAshraf/mms-300m-1130-forced-aligner` used during S6 Hindi word boundary extraction is **CC BY-NC 4.0** (non-commercial). Review legal implications prior to any commercial use.
6. **Hardcoded Paths in Archived Training Scripts:**
   - `MODEL/src/` scripts retain original `D:\ESP_MODEL_TRAIN\...` path constants. Users reproducing training must update those constants for their local environment.
