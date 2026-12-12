# Remaining Issues & Decisions Required

1. **Project License Selection (`LICENSE`):** Unresolved placeholder notice. Before any public release, choose a license and evaluate the impact of `MahmoudAshraf/mms-300m-1130-forced-aligner` (**CC BY-NC 4.0**, non-commercial) used during S6 Hindi word boundary extraction.
2. **Author Metadata (`CITATION.cff`):** Contains placeholder `"Project Author (TODO: replace with full name/ORCID before public release)"` and private-repo note. Replace before public release.
3. **Optional `sounddevice` Dependency in `MODEL/src/evaluation/`:** Host-only live microphone evaluation scripts (`live_keyword_test.py`, `random_10_keyword_test.py`, `repeated_60_keyword_test.py`) import `sounddevice`, which is not listed in `MODEL/requirements.txt` (not needed for training, export, or ESP32-S3 deployment).
4. **Live Hindi Recognition Domain Shift (`S12-PERIPHERAL-06A`):** On-device Hindi keywords (`बंद`, `नहीं`, `शुरू`) scored `0/15` on the unmodified raw PCM path due to close-mic DC drift and domain shift. Documented in `docs/research_limitations.md`.
5. **Physical Hardware Validation (NOT VERIFIED in this pass):** Clean compilation succeeded, but physical ESP32-S3 flashing, live speech testing, and the pending **3× USB cold power-cycle standalone test** (without Serial Monitor) still require hardware execution.
6. **Git Commit / Remote Setup:** Git is initialized locally on `main` with no staged files, commits, remotes, or pushes. Review files and explicitly approve the initial commit before pushing to your **private** GitHub repository.
