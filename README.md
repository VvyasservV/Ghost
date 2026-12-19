# Ghost

Copiloto de escritorio para reuniones, presentaciones y tareas técnicas. Primera plataforma: Fedora + Hyprland (ASUS Zenbook 14).

**En desarrollo.** El núcleo de Rust observa las capturas, evalúa la evidencia y controla la visibilidad. El panel usa [Qt Quick y QML](ui/qt/README.md) según [D9](docs/adr/0007-interfaz-qt.md). Quickshell queda como alternativa de transición.

## Abrir el panel

Desde la raíz del proyecto, ejecuta `./ghost` en tu sesión de Hyprland. El primer arranque compila en modo de desarrollo y mantiene el núcleo en primer plano. Necesita Rust, Cargo con las dependencias disponibles en caché, el entorno Qt indicado arriba, hyprctl y pw-dump. Si ya está en marcha con la interfaz conectada, el comando pide mostrarla.

- **Detalles** muestra la aplicación cuando está identificada, el tipo de captura, el efecto previsto, el parche y el autoocultado.
- **Ocultar** retira el panel local. Para recuperarlo ejecuta `./ghost` en otra terminal desde esta carpeta, o `ghostctl alternar` desde un atajo de Hyprland.
- **Reactivar** aparece cuando el núcleo permite volver a activar el autoocultado.

La visibilidad local y la exclusión en la transmisión son independientes. El lanzador no cambia la configuración de Hyprland. El panel es una ventana flotante de clase `ghost-ui` y necesita una regla propia (flotante, fijada, sin foco inicial y `no_screen_share`), configurada por separado; ver la nota del [ADR-0007](docs/adr/0007-interfaz-qt.md). Un parche activo no garantiza que el receptor deje de ver el panel.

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
