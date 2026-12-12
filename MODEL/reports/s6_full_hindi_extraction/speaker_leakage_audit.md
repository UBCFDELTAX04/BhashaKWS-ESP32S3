# S6 Speaker-Disjoint Split & Leakage Audit

- **Total source recordings (train + valid):** 94,903
- **Original Kathbath train speakers:** 101
- **Original Kathbath valid speakers:** 20
- **Original Kathbath train ∩ valid speaker overlap:** 20 (confirmed non-disjoint, pooled before re-splitting)
- **Total unique speakers pooled:** 101
- **Split seed:** `59185` (gender-stratified 70/15/15)

## Partition Speaker Counts

| Partition | Speakers | Male | Female | Candidate Target Sentences |
| --- | ---: | ---: | ---: | ---: |
| `train` | 70 | 33 | 37 | 6,367 |
| `val` | 15 | 7 | 8 | 756 |
| `test` | 16 | 8 | 8 | 1,532 |

## Leakage Verification

- `train ∩ val`: **0**
- `train ∩ test`: **0**
- `val ∩ test`: **0**
- **Result:** **PASS (0 speaker leakage)**
