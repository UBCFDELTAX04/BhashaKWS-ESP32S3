# S5.4 — Human Acoustic Validation Instructions

## Purpose
Manually listen to **18** one-second (`16 kHz`, mono PCM16) keyword clips selected from the S5.2 and S5.3 pilot outputs (`6` `नहीं`, `6` `शुरू`, `6` `बंद`; mixed male/female speakers, including lowest-score and shortest/longest-duration edge cases) to verify forced-alignment boundary quality before authorising full Hindi extraction (S6).

## Files in This Folder
- `listening_audit.csv` — Audit sheet to fill in while listening (18 rows, `AUD_01` to `AUD_18`).
- `selected_clip_inventory.csv` — Full metadata, selection reason, and acoustic/padding stats for each selected clip.
- `listening_instructions.md` — This guide.

## How to Review Each Clip (`AUD_01` → `AUD_18`)
1. Open `listening_audit.csv` (Excel / LibreOffice / VS Code).
2. Play the `.wav` file at `clip_path` using headphones or clean speakers at normal volume.
3. Fill in the 7 blank human-review columns for that row:

| Column | Allowed Values | What to Check |
| --- | --- | --- |
| `human_review_status` | `PASS` / `FAIL` / `BORDERLINE` | Overall usability of the 1.0 s clip as a training example for `keyword`. |
| `complete_word_audible` | `YES` / `NO` | Is the full target word clearly spoken and audible from start to finish? |
| `overlapping_speech` | `YES` / `NO` | Are two speakers talking at once, or is another target word audible? |
| `unrelated_speech` | `YES` / `NO` | Is surrounding sentence speech (normal context) dominating or confusing? *(Note: light surrounding syllables at clip edges are expected; mark `YES` only if it impairs keyword clarity.)* |
| `clipping_or_truncation` | `YES` / `NO` | Is the target word cut off at the start/end of the 1.0 s window, or digitally clipped? |
| `background_noise_issue` | `YES` / `NO` | Is there severe background noise, music, or distortion? |
| `reviewer_notes` | Free text | Any drift, `uroman` mismatch, mispronunciation, or observations. |

4. Save `listening_audit.csv` and report back when ready to review results and decide on S6.
