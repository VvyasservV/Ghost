// Un WAV recortado o turnos PCM enmarcados. El controlador vigila la privacidad.
#include <cmath>
#include <csignal>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <memory>
#include <string>
#include <sys/prctl.h>
#include <unistd.h>
#include <vector>
#include <whisper.h>
#ifdef GHOST_PARES_WHISPER
#include "selector/hipotesis.h"
#include "selector/voz_baja.h"
#endif

// Adaptador provisional para whisper.cpp c331e9c. Si cambia el mensaje,
// el modo automático repite con contexto completo.
static thread_local double confianza = -1;
static void registro(ggml_log_level, const char *linea, void *) {
  auto p = strstr(linea, "auto-detected language:");
  auto q = p ? strstr(p, "(p = ") : nullptr;
  if (q)
    sscanf(q, "(p = %lf", &confianza);
}

int main(int argc, char **argv) {
  const auto padre = getppid();
  if (prctl(PR_SET_PDEATHSIG, SIGKILL) || padre == 1 || getppid() != padre)
    return 2;
  const bool bilingue = argc == 5 && std::string(argv[4]) == "--bilingue";
  const char *opcion = std::getenv("GHOST_REINTENTO_BILINGUE");
  const bool reintentoBilingue = bilingue && opcion && std::strcmp(opcion, "1") == 0;
  const bool vivo = bilingue || (argc == 5 && std::string(argv[4]) == "--flujo");
  if (!vivo && argc != 4)
    return 2;
  const std::string modo(argv[1]);
  if (modo != "rapido" && modo != "preciso" && modo != "auto")
    return 2;
  whisper_log_set(registro, nullptr);
  auto vp = whisper_vad_default_context_params();
  vp.use_gpu = false;
  vp.n_threads = 2;
  std::unique_ptr<whisper_vad_context, decltype(&whisper_vad_free)> vad(
      whisper_vad_init_from_file_with_params(argv[3], vp), whisper_vad_free);
  if (!vad)
    return 4;
  auto opt = whisper_vad_default_params();
  opt.threshold = .5;
  opt.min_speech_duration_ms = 250;
  opt.min_silence_duration_ms = 500;
  auto cp = whisper_context_default_params();
  cp.flash_attn = true;
  std::unique_ptr<whisper_context, decltype(&whisper_free)> ctx(
      whisper_init_from_file_with_params(argv[2], cp), whisper_free);
  if (!ctx)
    return 5;
  if (vivo)
    std::cout << "listo" << std::endl;
  do {
    std::vector<int16_t> pcm(16000 * 15 + 1);
    int bytes;
    char pista = '-';
    if (bilingue && !std::cin.get(pista))
      return std::cin.eof() ? 0 : 3;
    if (pista != '-' && pista != 's' && pista != 'e')
      return 3;
    if (vivo) {
      if (!std::cin.read(reinterpret_cast<char *>(&bytes), 4))
        return std::cin.eof() ? 0 : 3;
      if (bytes < 8000 || bytes > 480000 || bytes % 2 ||
          !std::cin.read(reinterpret_cast<char *>(pcm.data()), bytes))
        return 3;
    } else {
      std::cin.read(reinterpret_cast<char *>(pcm.data()), pcm.size() * 2);
      bytes = std::cin.gcount();
      if (!std::cin.eof() || bytes % 2 || bytes < 8000 || bytes > 480000)
        return 3;
    }
    std::vector<float> audio;
    audio.reserve(bytes / 2);
    for (int i = 0; i < bytes / 2; i++)
      audio.push_back(pcm[i] / 32768.f);
    auto seg = whisper_vad_segments_from_samples(vad.get(), opt, audio.data(),
                                                 audio.size());
    if (!seg)
      return 4;
    int n = whisper_vad_segments_n_segments(seg);
    whisper_vad_free_segments(seg);
#ifdef GHOST_PARES_WHISPER
    const char *rescate = std::getenv("GHOST_RESCATE_VOZ_BAJA");
    if (!n && rescate && std::strcmp(rescate, "1") == 0) {
      n = rescatar_voz(vad.get(), opt, audio);
      if (n < 0)
        return 4;
    }
#endif
    if (!n) {
      std::cout << "sin_voz" << std::endl;
      if (vivo)
        continue;
      return 0;
    }
    auto ejecutar = [&](int contexto, const char *lengua = "auto",
                        bool apoyo = false) {
      auto p = whisper_full_default_params(WHISPER_SAMPLING_GREEDY);
      p.audio_ctx = contexto;
      p.language = lengua;
      // Sólo en la segunda pasada que ya exige el detector. La pista es
      // fija y no incorpora texto de otras voces, sesiones o documentos.
      if (apoyo) {
        p.no_timestamps = true;
        p.temperature_inc = 0.0f;
        p.suppress_nst = true;
        p.initial_prompt = "Sí, okay. I mean, ¿cómo ves?";
      }
      p.no_context = true;
      p.n_threads = 8;
      p.greedy.best_of = 2;
      p.print_progress = p.print_timestamps = p.print_realtime =
          p.print_special = false;
      confianza = -1;
      return whisper_full(ctx.get(), p, audio.data(), audio.size()) == 0;
    };
    auto idioma = [&]() {
      return std::string(whisper_lang_str(whisper_full_lang_id(ctx.get())));
    };
    // El modo en vivo prioriza fidelidad. Mantener el contexto de los ensayos antiguos.
    const int reducido = bilingue ? 1024 : 768;
    if (!ejecutar(modo == "preciso" ? 0 : reducido))
      return 6;
    const auto inicial = idioma();
    bool repetir = modo == "auto" && (!(confianza >= .80 && confianza <= 1) ||
                                      (inicial != "es" && inicial != "en"));
    if (repetir && !ejecutar(0, "auto", reintentoBilingue))
      return 6;
    // Solo corregir dudas breves tras la segunda detección. Un cambio
    // claro de idioma siempre gana frente a la pista del turno anterior.
    const bool fiable = confianza >= .80 && confianza <= 1 &&
                        (idioma() == "es" || idioma() == "en");
    if (bilingue && pista != '-' && bytes <= 32000 * 3 && confianza >= 0 &&
        confianza < .55) {
      const char *previo = pista == 's' ? "es" : "en";
      if (idioma() != previo && !ejecutar(0, previo))
        return 6;
    }
    std::string texto;
    for (int i = 0; i < whisper_full_n_segments(ctx.get()); i++)
      texto += whisper_full_get_segment_text(ctx.get(), i);
#ifdef GHOST_PARES_WHISPER
    // Binario experimental sin red. El ejecutable normal conserva su protocolo.
    if (bilingue) {
      const auto lengua = idioma();
      std::cout << lengua << "\t" << confianza << "\t";
      imprimir_hipotesis(ctx.get(), texto);
      if (!ejecutar(reducido, lengua == "en" ? "en" : "es", true))
        return 6;
      texto.clear();
      for (int i = 0; i < whisper_full_n_segments(ctx.get()); i++)
        texto += whisper_full_get_segment_text(ctx.get(), i);
      std::cout << "\t";
      imprimir_hipotesis(ctx.get(), texto);
      std::cout << std::endl;
      continue;
    }
#endif
    if (vivo) {
      for (auto &c : texto)
        if (c == '\r' || c == '\n' || c == '\t')
          c = ' ';
      if (bilingue) std::cout << int(fiable) << "\t";
      std::cout << idioma() << "\t" << int(repetir) << "\t" << texto
                << std::endl;
    } else
      std::cout << idioma() << "\n" << int(repetir) << "\n" << texto;
  } while (vivo);
}
