# S7 — Boundary Padding Investigation

- **Left-padded clips (`left_pad_samples > 0`):** 7 (0.08%)
  - Pad range (ms): 20.0 ms – 220.0 ms (median 110.0 ms)
  - By keyword: {'नहीं': 6, 'शुरू': 1}
- **Right-padded clips (`right_pad_samples > 0`):** 656 (7.48%)
  - Pad range (ms): 0.1 ms – 415.3 ms (median 110.1 ms)
  - Real audio remaining in 1.0 s window (min / median): 584.7 ms / 889.9 ms
  - By keyword: {'नहीं': 608, 'शुरू': 32, 'बंद': 16}

## Interpretation
- Sentence-final Hindi words (especially `नहीं` before `है`, or `बंद`/`शुरू` at sentence end) sit near the end of Kathbath utterances, so deterministic right zero-padding (`<= 480 ms`, median `~150–250 ms`) fills trailing silence without ever truncating the target word.
