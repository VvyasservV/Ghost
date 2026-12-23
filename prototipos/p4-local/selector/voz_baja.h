#pragma once
#include <cmath>
#include <vector>
#include <whisper.h>

// Probar solo en la puerta de voz. Whisper recibe el PCM original.
static int rescatar_voz(whisper_vad_context *vad, whisper_vad_params opt,
                        const std::vector<float> &audio) {
  float pico = 0;
  for (float x : audio)
    pico = std::fmax(pico, std::fabs(x));
  if (pico < 0.002f || pico >= 0.10f)
    return 0;
  auto copia = audio;
  for (float &x : copia)
    x *= 4.f;
  copia.resize(copia.size() + 3200, 0.f);
  auto seg = whisper_vad_segments_from_samples(vad, opt, copia.data(), copia.size());
  if (!seg)
    return -1;
  int n = whisper_vad_segments_n_segments(seg);
  whisper_vad_free_segments(seg);
  return n;
}
