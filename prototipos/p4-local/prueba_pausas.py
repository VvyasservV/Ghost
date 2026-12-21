"""Regresiones sin audio, GPU ni dispositivos."""
from vivo import Turnos, Idiomas, solo_relleno

for frase in ("Mmm...", "¡Ehh!", "Ahh", "mmm, ehh, ahh", "Um...", "hmmm"):
    assert solo_relleno(frase)
for frase in ("sí", "no", "yes", "ahora", "mmm, es Python", "ehh, no", "Mmm 10"):
    assert not solo_relleno(frase)
i = Idiomas()
assert i.aceptar("micro", 1, "es", True, "Hola, ¿cómo estás?")
assert i.pista("micro", 2) == b"s" and i.pista("sistema", 2) == b"-"
assert not i.aceptar("micro", 3, "en", True, "mmm ehh ahh")
assert i.aceptar("micro", 4, "en", False, "I think so")
assert i.pista("micro", 4) == b"s"
assert i.aceptar("micro", 5, "en", True, "How are you?")
assert i.pista("micro", 6) == b"e" and i.pista("micro", 14) == b"-"
for voz, espera in [(10, 46), (50, 40)]:
    t = Turnos()
    for p in [1]*voz + [0]*(espera-1) + [1]*voz:
        assert t.agregar(b"a",p) is None
    for _ in range((46 if voz*2 < 40 else 40)-1):
        assert t.agregar(b"b",0) is None
    assert t.agregar(b"b",0).count(b"a") == voz*2+espera-1
t = Turnos()
for _ in range(334):
    assert t.agregar(b"a", 1) is None
for _ in range(9):
    assert t.agregar(b"b", 0) is None
assert len(t.agregar(b"b", 0)) == 344
assert all(t.agregar(b"a", 1) is None for _ in range(374))
assert len(t.agregar(b"a", 1)) == 375
print("Pausas, muletillas e idiomas OK")
