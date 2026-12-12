#ifndef S12_CONFIRMATION_AUDIO_H
#define S12_CONFIRMATION_AUDIO_H

#include <stdint.h>
#include <stddef.h>

// Set to 1 once the 6 prerecorded 16 kHz mono PCM16 confirmation samples
// (stop, no, go, band, nahi, shuru) are provided and embedded here.
#define ENABLE_SPOKEN_CONFIRMATION 0

struct ConfirmationClip {
  const int16_t* samples;
  size_t num_samples;
};

// Class indices 2..7 map to stop, no, go, बंद, नहीं, शुरू
inline ConfirmationClip getConfirmationClip(int class_idx) {
  (void)class_idx;
  return {nullptr, 0};
}

#endif
