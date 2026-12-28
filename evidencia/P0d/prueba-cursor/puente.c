// Baja las versiones de protocolo que pide Hyprland a las que ofrece weston sin pantalla.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdarg.h>
#include <stdint.h>
#include <string.h>
struct wl_proxy; struct wl_interface { const char *name; };
extern const char *wl_proxy_get_class(struct wl_proxy *);
typedef struct wl_proxy *(*F)(struct wl_proxy *, uint32_t, const struct wl_interface *, uint32_t, uint32_t, ...);
struct wl_proxy *wl_proxy_marshal_flags(struct wl_proxy *p, uint32_t op, const struct wl_interface *i, uint32_t v, uint32_t f, ...) {
  static F real; if (!real) real = (F)dlsym(RTLD_NEXT, "wl_proxy_marshal_flags");
  static const struct { const char *n; uint32_t m; } t[] = {{"wl_compositor",5},{"xdg_wm_base",5},{"wl_seat",7},{"zwp_linux_dmabuf_v1",4},{"wl_shm",1}};
  uint32_t m = v; if (op == 0 && i) for (int k = 0; k < 5; k++) if (!strcmp(i->name, t[k].n) && v > t[k].m) m = t[k].m;
  if (m != v && !strcmp(wl_proxy_get_class(p), "wl_registry")) {
    va_list a; va_start(a, f); uint32_t nombre = va_arg(a, uint32_t); va_end(a);
    return real(p, op, i, m, f, nombre, i->name, m, NULL);
  }
  __builtin_return(__builtin_apply((void (*)())real, __builtin_apply_args(), 256));
}
