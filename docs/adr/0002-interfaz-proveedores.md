# ADR-0002: interfaz de proveedores de IA

- Estado: **propuesta**
- Fecha: 2026-12-16
- Relacionada: ADR-0001, `docs/proveedores/comparacion.md`

## Contexto

Ghost debe poder usar Gemini u OpenAI, y comparar ambos, sin tocar el núcleo (`ghostd`). Las diferencias reales entre proveedores son de protocolo, no de concepto:

| Diferencia | Gemini | OpenAI |
| --- | --- | --- |
| Frecuencia de audio | 16 kHz | 24 kHz |
| VAD | En el servidor | En el cliente, con `commit` manual |
| Duración de sesión de transcripción | 10 min | ~60 min (por confirmar) |
| Streaming de texto | Interactions API | Responses API (SSE) |

## Decisión propuesta

El núcleo trabaja con tipos neutros y tres puertos (traits). Cada proveedor es un **adaptador** que absorbe sus particularidades. El núcleo nunca ve nombres de modelos, formatos de mensaje ni límites de sesión.

### Puertos

```rust
/// Transcripción en streaming. Una sesión por flujo ("ellos", "yo").
#[async_trait]
pub trait Transcriber: Send + Sync {
    fn capacidades(&self) -> CapacidadesStt;
    async fn abrir(&self, cfg: ConfigStt) -> Result<Box<dyn SesionStt>, ErrorProveedor>;
}

#[async_trait]
pub trait SesionStt: Send {
    /// PCM s16 mono a `capacidades().frecuencia_hz`. El núcleo pide ese formato a PipeWire.
    async fn enviar_audio(&mut self, bloque: BloqueAudio) -> Result<(), ErrorProveedor>;
    /// Fin de turno según el VAD local. Los adaptadores con VAD de servidor pueden ignorarlo.
    async fn fin_de_turno(&mut self) -> Result<(), ErrorProveedor>;
    /// Eventos: parciales, finales, aviso de reconexión, errores.
    fn eventos(&mut self) -> BoxStream<'_, EventoStt>;
    async fn cerrar(self: Box<Self>) -> Result<UsoStt, ErrorProveedor>;
}

/// Generación de texto en streaming (clasificador, respuesta principal, Quick Response).
#[async_trait]
pub trait Generador: Send + Sync {
    fn capacidades(&self) -> CapacidadesGen;
    async fn generar(
        &self,
        req: SolicitudGen,
        cancelar: CancellationToken,
    ) -> Result<BoxStream<'static, EventoGen>, ErrorProveedor>;
}
```

### Tipos neutros

```rust
pub struct BloqueAudio { pub muestras: Arc<[i16]>, pub t_inicio: Instant }

pub enum EventoStt {
    Parcial { segmento: u64, texto: String },
    Final { segmento: u64, texto: String, idioma: Option<String> },
    Reconectando,                 // el adaptador rota o recupera la sesión
    Error(ErrorProveedor),
}

pub struct CapacidadesStt {
    pub frecuencia_hz: u32,       // 16_000 (Gemini) o 24_000 (OpenAI)
    pub requiere_vad_local: bool, // false (Gemini) / true (gpt-live-transcribe)
    pub parciales: bool,
}

pub enum Rol { Clasificador, Respuesta, RespuestaRapida }

pub struct SolicitudGen {
    pub rol: Rol,                       // el adaptador elige el modelo según su configuración
    pub sistema: String,
    pub mensajes: Vec<Mensaje>,         // texto e imágenes
    pub esquema_json: Option<serde_json::Value>, // salida estructurada para el clasificador
    pub max_tokens: u32,
}

pub enum EventoGen {
    Delta(String),
    Fin { uso: UsoGen },                // tokens de entrada, salida y caché, para medir costo
    Error(ErrorProveedor),
}

pub enum ErrorProveedor {
    Red(String), Autenticacion, LimiteDeUso { reintentar_en: Option<Duration> },
    Rechazo(String), Interno(String),
}
```

### Reglas para los adaptadores

1. **La sesión de transcripción no caduca desde el punto de vista del núcleo.** Si el proveedor limita la duración (Gemini: 10 min), el adaptador abre la siguiente sesión con solapamiento, deduplica el texto de la zona común y emite `Reconectando` solo como dato de diagnóstico.
2. El adaptador declara la frecuencia y si necesita VAD local. El núcleo configura PipeWire y el VAD en consecuencia.
3. Los nombres de modelo viven en la configuración del adaptador (`[proveedores.openai.modelos] respuesta = "gpt-5.4-mini"`), nunca en el núcleo.
4. Todos los eventos `Fin` y `cerrar()` devuelven uso (minutos y tokens). El núcleo calcula el costo con una tabla de precios externa.
5. Cancelar el `CancellationToken` corta la conexión. El coordinador lo usa para descartar respuestas obsoletas.
6. Las claves se leen del Secret Service al construir el adaptador; el núcleo no las ve.

### Selección por función

```toml
[ia]
transcripcion = "gemini"     # o "openai"
clasificador  = "openai"
respuesta     = "gemini"
```

Cada función puede usar un proveedor distinto. Esto permite pruebas A/B y combinaciones mixtas.

### Adaptadores previstos

| Adaptador | Uso |
| --- | --- |
| `gemini` | Producción o pruebas |
| `openai` | Producción o pruebas |
| `grabado` | Reproduce transcripciones y respuestas guardadas. Pruebas deterministas del núcleo sin red ni costo |
| `local` (futuro) | whisper.cpp para transcripción sin nube |

## Consecuencias

- Agregar un proveedor = un crate nuevo (`ghost-ia-<proveedor>`) que implementa los puertos. El núcleo no se recompila con cambios de lógica.
- El arnés de P4 usa la misma interfaz: compara proveedores cambiando la configuración, con el mismo corpus.
- Riesgo: una capacidad exclusiva de un proveedor (por ejemplo, un modelo de voz con salida de texto) no cabe en el mínimo común. Se expondría con `capacidades()` como opcional, sin que el núcleo dependa de ella.
- No hay SDK oficial en Rust para ninguno de los dos, así que los adaptadores usan `tokio-tungstenite` y `reqwest` directamente. Eso es más trabajo, pero da control sobre reconexión y cancelación.
