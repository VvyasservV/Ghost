#pragma once
#include <algorithm>
#include <cmath>
#include <iostream>
#include <string>
#include <whisper.h>

// Solo para el proceso local de evaluación. El texto pasa por la tubería en RAM.
static void imprimir_hipotesis(whisper_context *ctx, std::string texto) {
  double suma = 0, minimo = 1, dudosos = 0;
  int n = 0;
  for (int i = 0; i < whisper_full_n_segments(ctx); ++i) {
    for (int j = 0; j < whisper_full_n_tokens(ctx, i); ++j) {
      auto t = whisper_full_get_token_data(ctx, i, j);
      if (t.id >= whisper_token_eot(ctx))
        continue;
      suma += std::log(std::max(1e-7f, t.p));
      minimo = std::min(minimo, double(t.p));
      dudosos += t.p < 0.5;
      ++n;
    }
  }
  for (char &c : texto)
    if (c == '\r' || c == '\n' || c == '\t')
      c = ' ';
  std::cout << suma / std::max(n, 1) << "\t" << minimo << "\t"
            << dudosos / std::max(n, 1) << "\t" << n << "\t" << texto;
}
