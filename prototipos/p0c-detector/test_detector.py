#!/usr/bin/env python3
"""Pruebas de la máquina de estados de P0c. Uso: python3 -I test_detector.py -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from detector import Detector, repetir, clave_sesion  # noqa: E402

EVIDENCIA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "evidencia")


def estados(cambios):
    return [c.estado for c in cambios]


class Sinteticas(unittest.TestCase):
    def test_grim_es_captura_sin_portal(self):
        d = Detector()
        self.assertEqual(estados(d.evento(0.0, True, "monitor", "eDP-1")), ["pendiente"])
        c = d.evento(0.08, False, "monitor", "eDP-1")
        self.assertEqual(estados(c), ["sin_transmision"])
        self.assertIn("captura sin portal de 80 ms", c[0].detalle)

    def test_evento_sin_nodo_tras_gracia_no_es_transmision(self):
        d = Detector(gracia=2.0)
        d.evento(0.0, True, "monitor", "eDP-1")
        self.assertEqual(d.proxima_revision(), 2.0)
        c = d.tick(2.0)
        self.assertEqual(estados(c), ["captura_sin_portal"])
        self.assertIsNone(c[0].compatibilidad)

    def test_ventana_por_portal_ciclo_completo(self):
        d = Detector()
        d.evento(0.0, True, "window", "Título privado")
        c = d.nodos_portal(0.2, {90}, {90: ["firefox"]})
        self.assertEqual(estados(c), ["transmitiendo"])
        self.assertIn("oculto sin recuadro", c[0].compatibilidad)
        self.assertIn("firefox", c[0].detalle)
        # fin real observado: el nodo se va antes que el evento 0
        self.assertEqual(estados(d.nodos_portal(10.0, set())), ["terminada", "sin_transmision"])
        self.assertEqual(d.evento(10.2, False, "window", "Título privado"), [])

    def test_monitor_lleva_advertencia_separada(self):
        d = Detector()
        d.evento(0.0, True, "monitor", "eDP-1")
        c = d.nodos_portal(0.3, {88})
        self.assertEqual(c[0].estado, "transmitiendo")
        self.assertEqual(c[0].tipo, "monitor")
        self.assertIn("recuadro negro", c[0].compatibilidad)

    def test_parpadeo_corto_no_es_pausa(self):
        d = Detector(histeresis=1.5)
        d.evento(0.0, True, "window", "w")
        d.nodos_portal(0.1, {1})
        self.assertEqual(d.evento(5.0, False, "window", "w"), [])
        self.assertEqual(d.proxima_revision(), 6.5)
        self.assertEqual(d.evento(5.3, True, "window", "w"), [])
        self.assertIsNone(d.proxima_revision())

    def test_pausa_larga(self):
        d = Detector(histeresis=1.5)
        d.evento(0.0, True, "workspace", "3")
        d.nodos_portal(0.1, {1})
        d.evento(5.0, False, "workspace", "3")
        self.assertEqual(estados(d.tick(6.5)), ["pausada"])
        self.assertEqual(estados(d.evento(9.0, True, "workspace", "3")), ["transmitiendo"])

    def test_nodo_sin_evento_no_confirma(self):
        d = Detector()
        self.assertEqual(estados(d.nodos_portal(0.0, {5})), ["portal_sin_actividad"])
        self.assertEqual(estados(d.nodos_portal(1.0, set())), ["sin_transmision"])

    def test_dos_sesiones_y_cambio_de_tipo(self):
        d = Detector()
        d.evento(0.0, True, "window", "a")
        d.nodos_portal(0.1, {1})
        c = d.evento(1.0, True, "monitor", "eDP-1")
        self.assertEqual((c[0].estado, c[0].tipo), ("transmitiendo", "monitor,window"))
        c = d.evento(2.0, False, "window", "a")
        self.assertEqual(c[0].tipo, "monitor")

    def test_titulo_de_ventana_no_se_guarda(self):
        d = Detector()
        c = d.evento(0.0, True, "window", "Banco — saldo 1234")
        self.assertNotIn("Banco", c[0].detalle)
        self.assertTrue(clave_sesion("window", "Banco — saldo 1234").startswith("window:"))

    def test_conjunto_vacio_no_confirma(self):
        d = Detector()
        d.evento(0.0, True, "monitor", "eDP-1")
        self.assertEqual(d.nodos_portal(0.1, set()), [])
        self.assertEqual(d.estado, "pendiente")


class Superpuestas(unittest.TestCase):
    """Capturas puntuales durante una transmisión (falso aviso de 19 ms observado en vivo, P0c)."""

    def _ventana(self):
        d = Detector(gracia=2.0, histeresis=1.5)
        d.evento(0.0, True, "window", "w")
        d.nodos_portal(0.1, {115})
        return d

    def test_grim_durante_ventana_no_cambia_tipo(self):
        d = self._ventana()
        self.assertEqual(d.evento(20.000, True, "monitor", "eDP-1"), [])
        c = d.evento(20.019, False, "monitor", "eDP-1")
        self.assertEqual(len(c), 1)
        self.assertEqual((c[0].estado, c[0].tipo), ("transmitiendo", "window"))
        self.assertIn("captura puntual superpuesta", c[0].detalle)
        self.assertEqual(d.tipo, "window")

    def test_grim_durante_monitor_no_produce_pausa(self):
        d = Detector(histeresis=1.5)
        d.evento(0.0, True, "monitor", "eDP-1")
        d.nodos_portal(0.1, {99})
        self.assertEqual(d.evento(10.0, True, "monitor", "eDP-1"), [])
        self.assertEqual(d.evento(10.2, False, "monitor", "eDP-1"), [])
        self.assertIsNone(d.proxima_revision(), "no debe programarse una pausa")
        self.assertEqual(d.estado, "transmitiendo")

    def test_cambio_de_fuente_con_nodo_nuevo_despues(self):
        d = self._ventana()
        d.evento(30.0, True, "monitor", "eDP-1")          # candidata
        c = d.nodos_portal(30.3, {115, 77})               # aparece el nodo nuevo: se confirma
        self.assertEqual(c[-1].tipo, "monitor,window")
        c = d.evento(30.6, False, "window", "w")
        self.assertEqual(c[-1].tipo, "monitor")

    def test_cambio_de_fuente_con_nodo_nuevo_antes(self):
        d = self._ventana()
        d.nodos_portal(30.0, {115, 77})
        c = d.evento(30.1, True, "monitor", "eDP-1")      # nodo reciente: no es candidata
        self.assertEqual(c[-1].tipo, "monitor,window")

    def test_tipo_nuevo_largo_se_confirma_tras_la_gracia(self):
        d = self._ventana()
        d.evento(40.0, True, "monitor", "eDP-1")
        self.assertEqual(d.proxima_revision(), 42.0)
        c = d.tick(42.0)
        self.assertEqual(c[-1].tipo, "monitor,window")


class Grabadas(unittest.TestCase):
    """Repite los registros reales de P0a (0.56.2) y P0b (0.57.2 anidado)."""

    def _rep(self, sub):
        base = os.path.join(EVIDENCIA, sub)
        return repetir(os.path.join(base, "P0a-parte2-eventos.log"), os.path.join(base, "P0a-parte2-pipewire.log"))

    def test_p0a(self):
        c = self._rep("")
        sin_portal = [x for x in c if "captura sin portal" in x.detalle]
        self.assertEqual(len(sin_portal), 2, "los dos grim y ninguna falsa captura al terminar")
        self.assertEqual(sum(1 for x in c if x.estado == "terminada"), 4)
        self.assertTrue(any(x.tipo == "monitor,window" for x in c), "sesión doble detectada")
        self.assertTrue(all(x.estado != "captura_sin_portal" for x in c))

    def test_p0b(self):
        c = self._rep("P0b")
        self.assertTrue(all(x.tipo in (None, "workspace") for x in c))
        self.assertGreaterEqual(sum(1 for x in c if x.estado == "pausada"), 4)
        self.assertFalse(any("captura sin portal" in x.detalle for x in c))


if __name__ == "__main__":
    unittest.main()
