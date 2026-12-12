# S5.4 Inventory Reconciliation Report

**Date:** 2026-12-06  
**Scope:** Read-only reconciliation across S5.2, S5.3, and S5.4 manifests and alignment outputs. No clips, reports, or audit materials were modified.

---

## 1. Source Recording Counts (`fname` and `audio_path`)

| Source | Rows | Unique `fname` | Unique `audio_path` |
| --- | ---: | ---: | ---: |
| **S5.2 (`sample_manifest.csv`)** | 45 | 45 | 45 |
| **S5.3 (`sample_manifest.csv`)** | 18 | 18 | 18 |
| **Overlap (S5.2 ∩ S5.3)** | — | 0 | 0 |
| **Combined Unique Source Recordings** | **63** | **63** | **63** |

---

## 2. Why S5.4 Reported `61` Unique Recordings

S5.4 inventoried **only `status == "ACCEPTED"` clips** (`64` clips). Out of the `63` unique source recordings:

- **`2` recordings produced `0` accepted clips** (all occurrences rejected during S5.2 window validation):
  1. `844424930946952-736-f.m4a` (`1` occurrence: `नहीं`) — rejected: `Target longer than 1s (20160 samples) - would truncate`.
  2. `844424931062325-736-f.m4a` (`2` occurrences: `बंद`, `नहीं`) — both rejected due to mutual window overlap.

$$\text{Unique recordings with }\ge 1\text{ accepted clip} = 63 - 2 = 61$$

---

## 3. Why Accepted Clips (`64`) Exceeds Unique Accepted Recordings (`61`)

Out of the `61` recordings with accepted clips:
- **`58` recordings** yielded `1` accepted clip each (`58` clips).
- **`3` recordings** each contained **2 non-overlapping target words** that both passed window validation (`6` clips):
  1. `844424930570352-458-f.m4a` → `2` clips (`बंद`, `नहीं`)
  2. `844424930865685-252-f.m4a` → `2` clips (`शुरू`, `नहीं`)
  3. `844424931274315-590-f.m4a` → `2` clips (`नहीं`, `शुरू`)

$$\text{Total accepted clips} = (58 \times 1) + (3 \times 2) = 64$$
$$\text{Total target occurrences} = 64\text{ accepted} + 3\text{ rejected} = 67$$
