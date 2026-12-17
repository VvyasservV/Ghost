# Ghost

Copiloto de escritorio para reuniones, presentaciones y tareas técnicas. Primera plataforma: Fedora + Hyprland (ASUS Zenbook 14).

**Estado: fase de pruebas y arquitectura.** Ghost todavía no tiene implementación. La arquitectura v0.2 no está aprobada.

## Organización

| Carpeta | Contenido |
| --- | --- |
| `docs/GHOST_CONTEXT.md` | Contexto completo: instrucciones, especificación v4.0 y arquitectura v0.1 |
| `docs/adr/` | Registros de decisiones (ADR), con su estado: propuesta, aceptada o rechazada |
| `docs/pruebas/` | Protocolo y resultados de cada prueba (P0a, P1, P2…) |
| `docs/proveedores/` | Comparación Gemini/OpenAI e interfaz de proveedores |
| `prototipos/` | Prototipos aislados y desechables. No son código de Ghost |
| `evidencia/` | Registros de texto de las pruebas. Las grabaciones y capturas de pantalla se guardan en `evidencia/local/`, que no se versiona |

## Reglas de trabajo

- Una afirmación solo cuenta como **probada** si hay una prueba ejecutada en el equipo con evidencia en `evidencia/`.
- Niveles de evidencia: **[Ejecutado]**, **[Código]** (leído en el código fuente), **[Doc]** (documentación oficial), **[Hipótesis]**.
- Ningún cambio en la configuración del sistema sin autorización específica.
