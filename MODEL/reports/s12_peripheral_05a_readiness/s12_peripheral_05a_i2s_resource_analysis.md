# S12-PERIPHERAL-05A — I2S Resource & Driver Analysis

**Project:** ESP_32s3_TINY_MLFM  
**Target:** ESP32-S3-WROOM-1U N8R8 | **Arduino Core:** `esp32:esp32 3.3.12`  
**Status:** Read-Only Engineering Review (No firmware flashed or modified)

---

## 1. Confirmed Facts & Source Evidence

1. **Two Independent I2S Controllers (`SOC_I2S_NUM = 2`):**
   - **Source:** `esp32s3-libs/3.3.12/include/soc/esp32s3/include/soc/soc_caps.h`:
     - `#define SOC_I2S_NUM (2U)`
     - `#define SOC_I2S_HW_VERSION_2 (1)`
     - `#define SOC_GDMA_PAIRS_PER_GROUP 5`
   - ESP32-S3 provides two completely independent I2S hardware peripherals (`I2S_NUM_0` and `I2S_NUM_1`) and 5 AHB GDMA channel pairs. Each simplex I2S channel consumes 1 GDMA channel (2 of 5 total for RX + TX).

2. **Verified Pin Assignments (Zero GPIO Overlap):**
   - **INMP441 Microphone (RX):** `BCLK = GPIO 4`, `WS = GPIO 5`, `DIN = GPIO 6`, `L/R = GND` (Left slot).
   - **MAX98357A Amplifier (TX):** `BCLK = GPIO 15`, `LRC = GPIO 16`, `DIN = GPIO 17`, `SD = 3.3 V`, `GAIN = GND`.
   - **SSD1306 OLED (I2C):** `SDA = GPIO 8`, `SCL = GPIO 9`, `0x3C`.
   - **Buttons (GPIO):** `GPIO 10`, `GPIO 11`, `GPIO 12` (`INPUT_PULLUP`, active-low).
   - **Conflict Check:** All 11 GPIOs (`4, 5, 6, 8, 9, 10, 11, 12, 15, 16, 17`) are distinct and avoid ESP32-S3 USB-JTAG (`19, 20`) and OPI PSRAM / SPI Flash pins (`26–37`).

3. **Driver API Compatibility (`driver/i2s_std.h` & `driver/i2s_common.h`):**
   - Both `inmp441_diagnostic.ino` / `inmp441_controlled_test.ino` and `max98357a_diagnostic.ino` use the ESP-IDF 5.x `driver/i2s_std.h` API:
     - **INMP441 (`I2S_NUM_0`, RX):** `I2S_ROLE_MASTER`, `I2S_STD_CLK_DEFAULT_CONFIG(16000)`, `I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO)` with `slot_mask = I2S_STD_SLOT_LEFT`, `dma_desc_num = 8`, `dma_frame_num = 512`. Extraction `(int16_t)(dma_buf[i] >> 16)` verified in S12-PERIPHERAL-02/02B.
     - **MAX98357A (`I2S_NUM_1`, TX):** `I2S_ROLE_MASTER`, `I2S_STD_CLK_DEFAULT_CONFIG(16000)`, `I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_STEREO)` (`slot_mask = I2S_STD_SLOT_BOTH`), `dma_desc_num = 8`, `dma_frame_num = 256`, `auto_clear = true`. Verified in S12-PERIPHERAL-03 with `0` DMA errors.

---

## 2. Evaluation of Critical I2S Questions

| Question | Finding |
| --- | --- |
| **1. Can I2S0 and I2S1 independently support RX and TX?** | **Yes.** `SOC_I2S_NUM = 2` gives independent peripheral registers, clock dividers, and GDMA channels for `I2S_NUM_0` (RX) and `I2S_NUM_1` (TX). |
| **2. Can separate I2S controllers operate with the assigned GPIOs?** | **Yes.** ESP32-S3 routes I2S0 and I2S1 signals independently through the GPIO Matrix (`GPIO 4,5,6` vs `GPIO 15,16,17`). |
| **3. Are the existing `driver/i2s_std.h` configs compatible?** | **Yes.** `inmp441_controlled_test.ino` (`I2S_NUM_0` RX) and `max98357a_diagnostic.ino` (`I2S_NUM_1` TX) already target distinct ports and share `driver/i2s_std.h`. |
| **4. Can mic capture and speaker playback run concurrently?** | **Electrically/driver-wise: Yes. Acoustically: Not recommended without gating.** Simultaneous playback feeds speaker output into the INMP441, causing acoustic self-triggering/echo. |
| **5. Full-duplex vs independent/sequential?** | **Do NOT use single-port full-duplex.** `i2s_common.h` notes full-duplex shares one I2S port/clock. INMP441 uses `32-bit` mono RX slots while MAX98357A uses `16-bit` stereo TX slots on different pins. Use **two independent simplex channels (`I2S_NUM_0` RX + `I2S_NUM_1` TX)** with software capture-gating during speaker playback. |
| **6. Can DMA buffers, rates, slot widths, and formats coexist?** | **Yes.** `I2S_NUM_0` (`32-bit` mono, `8×512×4 = 16,384 B` DMA) and `I2S_NUM_1` (`16-bit` stereo, `8×256×4 = 8,192 B` DMA) both fit in internal DMA-capable DRAM (`24,576 B` total DMA). |
| **7. Does this affect the validated `16 kHz`, `32-bit` mic acquisition?** | **No.** `I2S_NUM_0` retains the exact clock, slot, and `raw32 >> 16` extraction validated in S12-PERIPHERAL-02/02A/02B. |

---

## 3. Recommended I2S Controller Allocation

- **`I2S_NUM_0` (Simplex RX Master):** Dedicated exclusively to **INMP441** (`GPIO 4/5/6`, `16 kHz`, `32-bit` Philips mono Left).
- **`I2S_NUM_1` (Simplex TX Master):** Dedicated exclusively to **MAX98357A** (`GPIO 15/16/17`, `16 kHz`, `16-bit` Philips stereo L+R, `auto_clear = true`).
