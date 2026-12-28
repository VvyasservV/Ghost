// Ventana a pantalla completa que cambia el cursor según la zona, y encima una capa «ghost-ui»
// sin región de entrada: lo mismo que Ghost con los clics atravesando.
// Uso: cliente forma       pide las formas del tema (cursor-shape-v1)
//      cliente superficie  dibuja su cursor y repinta siempre la misma superficie
#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
#include <wayland-client.h>
#include "xdg-shell.h"
#include "layer.h"
#include "forma.h"

static struct wl_compositor *comp;
static struct wl_shm *shm;
static struct wl_seat *seat;
static struct xdg_wm_base *wm;
static struct zwlr_layer_shell_v1 *capas;
static struct wp_cursor_shape_manager_v1 *formas;
static struct wp_cursor_shape_device_v1 *forma;
static struct wl_surface *ventana, *capa, *cursor;
static struct wl_buffer *pintura;
static uint32_t *pixeles, serie;
static int dibujado, zona = -1;

static struct wl_buffer *bufer(int w, int h, uint32_t color, uint32_t **datos) {
    int fd = memfd_create("b", 0), n = w * h * 4;
    if (ftruncate(fd, n)) exit(3);
    uint32_t *p = mmap(NULL, n, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    for (int i = 0; i < w * h; i++) p[i] = color;
    struct wl_shm_pool *pool = wl_shm_create_pool(shm, fd, n);
    struct wl_buffer *b = wl_shm_pool_create_buffer(pool, 0, w, h, w * 4, WL_SHM_FORMAT_ARGB8888);
    wl_shm_pool_destroy(pool);
    close(fd);
    if (datos) *datos = p; else munmap(p, n);
    return b;
}

// 0: izquierda; 1: derecha, arriba; 2: derecha, abajo; 3: franja superior, cursor oculto.
static void poner(struct wl_pointer *p, double x, double y, int entra) {
    int z = y < 60 ? 3 : x < 300 ? 0 : y < 500 ? 1 : 2;
    if (z == zona && !entra) return;
    zona = z;
    if (z == 3) { wl_pointer_set_cursor(p, serie, NULL, 0, 0); return; }
    if (!dibujado) {
        static const uint32_t F[] = {WP_CURSOR_SHAPE_DEVICE_V1_SHAPE_DEFAULT, WP_CURSOR_SHAPE_DEVICE_V1_SHAPE_POINTER, WP_CURSOR_SHAPE_DEVICE_V1_SHAPE_TEXT};
        wp_cursor_shape_device_v1_set_shape(forma, serie, F[z]);
        return;
    }
    static const uint32_t C[] = {0xffff0000, 0xff00ff00, 0xffffff00};
    for (int i = 0; i < 24 * 24; i++) pixeles[i] = C[z];
    wl_pointer_set_cursor(p, serie, cursor, 4 * z, 4 * z);
    wl_surface_attach(cursor, pintura, 0, 0);
    wl_surface_damage_buffer(cursor, 0, 0, 24, 24);
    wl_surface_commit(cursor);
}

static void entra(void *d, struct wl_pointer *p, uint32_t s, struct wl_surface *w, wl_fixed_t x, wl_fixed_t y) {
    serie = s;
    poner(p, wl_fixed_to_double(x), wl_fixed_to_double(y), 1);
}
static void sale(void *d, struct wl_pointer *p, uint32_t s, struct wl_surface *w) {}
static void mueve(void *d, struct wl_pointer *p, uint32_t t, wl_fixed_t x, wl_fixed_t y) { poner(p, wl_fixed_to_double(x), wl_fixed_to_double(y), 0); }
static void boton(void *d, struct wl_pointer *p, uint32_t s, uint32_t t, uint32_t b, uint32_t e) {}
static void eje(void *d, struct wl_pointer *p, uint32_t t, uint32_t a, wl_fixed_t v) {}
static const struct wl_pointer_listener PUNTERO = {entra, sale, mueve, boton, eje};

static void capacidades(void *d, struct wl_seat *s, uint32_t c) {
    static struct wl_pointer *p;
    if (!(c & WL_SEAT_CAPABILITY_POINTER) || p) return;
    p = wl_seat_get_pointer(s);
    wl_pointer_add_listener(p, &PUNTERO, NULL);
    forma = wp_cursor_shape_manager_v1_get_pointer(formas, p);
}
static const struct wl_seat_listener ASIENTO = {capacidades, NULL};

static void ping(void *d, struct xdg_wm_base *b, uint32_t s) { xdg_wm_base_pong(b, s); }
static const struct xdg_wm_base_listener WM = {ping};

static int ancho = 1920, alto = 1200;
static void tam(void *d, struct xdg_toplevel *t, int32_t w, int32_t h, struct wl_array *e) { if (w > 0 && h > 0) ancho = w, alto = h; }
static void cierra(void *d, struct xdg_toplevel *t) { exit(0); }
static const struct xdg_toplevel_listener TOP = {tam, cierra};
static void config(void *d, struct xdg_surface *s, uint32_t n) {
    xdg_surface_ack_configure(s, n);
    wl_surface_attach(ventana, bufer(ancho, alto, 0xff808080, NULL), 0, 0);
    wl_surface_damage_buffer(ventana, 0, 0, ancho, alto);
    wl_surface_commit(ventana);
}
static const struct xdg_surface_listener XDG = {config};

static void configCapa(void *d, struct zwlr_layer_surface_v1 *l, uint32_t n, uint32_t w, uint32_t h) {
    zwlr_layer_surface_v1_ack_configure(l, n);
    wl_surface_attach(capa, bufer(400, 400, 0xff0000ff, NULL), 0, 0);
    wl_surface_damage_buffer(capa, 0, 0, 400, 400);
    wl_surface_commit(capa);
}
static void cierraCapa(void *d, struct zwlr_layer_surface_v1 *l) { exit(0); }
static const struct zwlr_layer_surface_v1_listener CAPA = {configCapa, cierraCapa};

static void global(void *d, struct wl_registry *r, uint32_t n, const char *i, uint32_t v) {
    if (!strcmp(i, "wl_compositor")) comp = wl_registry_bind(r, n, &wl_compositor_interface, 4);
    else if (!strcmp(i, "wl_shm")) shm = wl_registry_bind(r, n, &wl_shm_interface, 1);
    else if (!strcmp(i, "wl_seat")) seat = wl_registry_bind(r, n, &wl_seat_interface, 1);
    else if (!strcmp(i, "xdg_wm_base")) wm = wl_registry_bind(r, n, &xdg_wm_base_interface, 1);
    else if (!strcmp(i, "zwlr_layer_shell_v1")) capas = wl_registry_bind(r, n, &zwlr_layer_shell_v1_interface, 1);
    else if (!strcmp(i, "wp_cursor_shape_manager_v1")) formas = wl_registry_bind(r, n, &wp_cursor_shape_manager_v1_interface, 1);
}
static void quita(void *d, struct wl_registry *r, uint32_t n) {}
static const struct wl_registry_listener REG = {global, quita};

int main(int argc, char **argv) {
    dibujado = argc > 1 && !strcmp(argv[1], "superficie");
    struct wl_display *d = wl_display_connect(NULL);
    if (!d) return 1;
    wl_registry_add_listener(wl_display_get_registry(d), &REG, NULL);
    wl_display_roundtrip(d);
    if (!comp || !shm || !seat || !wm || !capas || !formas) { fprintf(stderr, "faltan protocolos\n"); return 2; }
    xdg_wm_base_add_listener(wm, &WM, NULL);
    cursor = wl_compositor_create_surface(comp);
    pintura = bufer(24, 24, 0, &pixeles);
    wl_seat_add_listener(seat, &ASIENTO, NULL);

    ventana = wl_compositor_create_surface(comp);
    struct xdg_surface *xs = xdg_wm_base_get_xdg_surface(wm, ventana);
    xdg_surface_add_listener(xs, &XDG, NULL);
    struct xdg_toplevel *t = xdg_surface_get_toplevel(xs);
    xdg_toplevel_add_listener(t, &TOP, NULL);
    xdg_toplevel_set_app_id(t, "app-prueba");
    xdg_toplevel_set_fullscreen(t, NULL);
    wl_surface_commit(ventana);

    capa = wl_compositor_create_surface(comp);
    struct zwlr_layer_surface_v1 *l = zwlr_layer_shell_v1_get_layer_surface(capas, capa, NULL, ZWLR_LAYER_SHELL_V1_LAYER_OVERLAY, "ghost-ui");
    zwlr_layer_surface_v1_add_listener(l, &CAPA, NULL);
    zwlr_layer_surface_v1_set_size(l, 400, 400);
    zwlr_layer_surface_v1_set_anchor(l, ZWLR_LAYER_SURFACE_V1_ANCHOR_TOP | ZWLR_LAYER_SURFACE_V1_ANCHOR_LEFT);
    zwlr_layer_surface_v1_set_exclusive_zone(l, -1);
    zwlr_layer_surface_v1_set_margin(l, 300, 0, 0, 600);
    struct wl_region *nada = wl_compositor_create_region(comp);
    wl_surface_set_input_region(capa, nada);
    wl_surface_commit(capa);
    while (wl_display_dispatch(d) != -1) {}
    return 0;
}
