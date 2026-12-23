#include "voz_baja.h"
#include <cstdint>
#include <iostream>
int main(int argc, char **argv) {
  if (argc != 2)
    return 2;
  auto vp = whisper_vad_default_context_params();
  vp.use_gpu = false;
  vp.n_threads = 2;
  auto *vad = whisper_vad_init_from_file_with_params(argv[1], vp);
  if (!vad)
    return 3;
  auto opt = whisper_vad_default_params();
  opt.threshold = .5;
  opt.min_speech_duration_ms = 250;
  opt.min_silence_duration_ms = 500;
  int32_t n;
  while (std::cin.read(reinterpret_cast<char *>(&n), 4)) {
    if (n <= 0 || n > 240000)
      return 4;
    std::vector<int16_t> pcm(n);
    if (!std::cin.read(reinterpret_cast<char *>(pcm.data()), 2 * n))
      return 5;
    std::vector<float> audio;
    for (auto v : pcm)
      audio.push_back(v / 32768.f);
    auto seg = whisper_vad_segments_from_samples(vad, opt, audio.data(), n);
    if (!seg)
      return 6;
    int original = whisper_vad_segments_n_segments(seg);
    whisper_vad_free_segments(seg);
    int nuevo = original ? original : rescatar_voz(vad, opt, audio);
    if (nuevo < 0)
      return 7;
    std::cout << (original ? 1 : 0) << " " << (nuevo ? 1 : 0) << std::endl;
  }
  whisper_vad_free(vad);
}
