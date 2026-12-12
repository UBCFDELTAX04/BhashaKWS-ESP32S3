# S7 — Class-Balancing Strategy Comparison (Hindi Train Split)

Current Hindi training counts: **बंद: 317**, **नहीं: 5,309**, **शुरू: 823** (max imbalance `16.75 : 1`).

| Strategy | Mechanism | Pros | Risks / Consequences | Recommendation |
| --- | --- | --- | --- | --- |
| **1. Majority-class cap** | Cap `नहीं` train clips at `1,200–1,500` (speaker-stratified) | Prevents `नहीं` from dominating gradients; faster epochs | Discards ~`3,800` valid `नहीं` training clips (reduces speaker/context variety for `नहीं`) | **Use moderate cap (`1,500` train clips)** in unified 8-class training (matches `PROJECT_BRIEF.md`) |
| **2. Class-weighted loss** | Inverse-frequency weights `w_c = N / (K * n_c)` (or sqrt-smoothed) | Preserves all data without duplication | High weight on `बंद` (`317`) can amplify label/background noise if uncapped | **Combine with moderate cap** (gentle `sqrt` or capped weights) |
| **3. Balanced batch sampling** | Sample equal counts per class per batch | Smooths gradient updates per step | Over-samples `बंद` ~5x vs `1,500`; risk of overfitting `बंद` speakers | **Optional** if combined with strong train-only augmentation |
| **4. Training-only augmentation** | Time shift `±100ms`, noise `5–15 dB`, gain `±6 dB`, SpecAugment | Increases effective acoustic diversity of `बंद` (`317`) without duplicating identical tensors | Must never be applied to `val`/`test` | **Mandatory** for all training epochs |

**Recommended Strategy:** Cap `नहीं` train split at **`1,500`** clips (speaker-stratified, deterministic seed `59185`), keep all `बंद` (`317`) and `शुरू` (`823`), apply **gentle class weights** (`~1.0–2.8`), and apply **training-only augmentation** every epoch.
