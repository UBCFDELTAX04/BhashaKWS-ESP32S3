# S12-PERIPHERAL-04 — Three-Button Standalone Diagnostic Report

**Date:** 2026-12-06 | **Board:** ESP32-S3-WROOM-1U N8R8 (`COM8`) | **Arduino Core:** `esp32:esp32 3.3.12`  
**Scope:** Standalone diagnostic of three physical push buttons (`GPIO10`, `GPIO11`, `GPIO12`). No OLED, microphone, amplifier, or ML model integrated.

---

## 1. GPIO & Electrical Configuration

| Button | GPIO | Pin Mode | Idle Logic Level | Pressed Logic Level | Debounce Interval |
| --- | --- | --- | --- | --- | --- |
| Button 1 | `GPIO10` | `INPUT_PULLUP` | `HIGH` (`1`, `IDLE`) | `LOW` (`0`, `PRESSED` to GND) | `40 ms` |
| Button 2 | `GPIO11` | `INPUT_PULLUP` | `HIGH` (`1`, `IDLE`) | `LOW` (`0`, `PRESSED` to GND) | `40 ms` |
| Button 3 | `GPIO12` | `INPUT_PULLUP` | `HIGH` (`1`, `IDLE`) | `LOW` (`0`, `PRESSED` to GND) | `40 ms` |

- **Idle Electrical Stability:** All three GPIOs booted cleanly in `INIT_STATE | GPIO10=IDLE(1) GPIO11=IDLE(1) GPIO12=IDLE(1)` and remained stably `HIGH` across idle heartbeats (`t=13170 ms` through `t=28170 ms`) with `0` transitions and `0` glitches.

---

## 2. Individual-Button Test Results

| Button | Presses Observed | Releases Observed | Hold Duration Range | Raw Glitches (`g`) | False / Cross Triggers |
| --- | ---: | ---: | --- | ---: | ---: |
| `BTN1_GPIO10` | 19 | 18 | `80–190 ms` | 0 | 0 |
| `BTN2_GPIO11` | 16 | 15* | `86–194 ms` | 0 | 0 |
| `BTN3_GPIO12` | 9 | 9 | `94–160 ms` | 0 | 0 |

*\*`BTN2_GPIO11` press #16 occurred at `t=274094 ms` right at the end of the 25-second capture window before its release was logged.*

- Slow, quick, and repeated presses were detected cleanly on each GPIO independently.
- Pressing any single button left the other two GPIOs at `0` (`IDLE`) in every `mask=[G10:.. G11:.. G12:..]` snapshot.

---

## 3. Simultaneous-Press Results

- **Two-button simultaneous press (`GPIO10 + GPIO11`):**
  - `t=266452 ms`: `BTN1_GPIO10 PRESS` -> `mask=[G10:1 G11:0 G12:0] sim=1`
  - `t=266456 ms`: `BTN2_GPIO11 PRESS` -> `mask=[G10:1 G11:1 G12:0] sim=2`
  - Independent releases logged cleanly (`sim=1` then `sim=0`).
- **Three-button simultaneous press (`GPIO10 + GPIO11 + GPIO12`):**
  - `t=267538 ms`: `BTN1_GPIO10` & `BTN2_GPIO11` -> `sim=2`
  - `t=267544 ms`: `BTN3_GPIO12 PRESS` -> `mask=[G10:1 G11:1 G12:1] sim=3`
  - Independent releases logged cleanly in reverse order (`sim=2` -> `sim=1` -> `sim=0`).

---

## 4. Issues & Stability Summary

- **False-trigger count:** `0`
- **Floating inputs / unstable readings:** `None` (`g=0` across all 9 `STATUS` heartbeats)
- **Cross-talk between GPIOs:** `None`
- **Conclusion:** All three buttons (`GPIO10`, `GPIO11`, `GPIO12`) operate reliably in active-low `INPUT_PULLUP` configuration with `40 ms` software debouncing.

---

## 5. Deliverables
- Sketch: `D:\ESP_MODEL_TRAIN\firmware\button_diagnostic\button_diagnostic.ino`
- Serial log: `D:\ESP_MODEL_TRAIN\reports\s12_peripheral_04_buttons\button_serial_log.txt`
- Report: `D:\ESP_MODEL_TRAIN\reports\s12_peripheral_04_buttons\button_test_report.md`
