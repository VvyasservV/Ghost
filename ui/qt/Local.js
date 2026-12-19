// Respuestas de consulta local. No hay llamadas de red ni almacenamiento.
function respuesta(texto, estado) {
    const entrada = texto.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "")
    const o = estado.observacion
    if (/puede detectar|puedes detectar|puedes ver|limites|alcance|que observa/.test(entrada))
        return "Observo las capturas de Hyprland y su portal. No detecto cámaras externas, capturas directas de la GPU ni las que se hacen desde otra máquina."
    if (/parche/.test(entrada)) {
        const valor = o && o.entorno && o.entorno.parche_captura
        return valor === "activo" ? "El parche está activo. Para saber qué recibe la otra persona, comprueba la transmisión en otro dispositivo."
             : valor === "ausente" ? "El parche no está activo en esta sesión." : "Todavía no puedo confirmar el estado del parche."
    }
    if (/compart|captur|transmi|pantalla|grabando|aplicacion|\bapp\b/.test(entrada)) {
        if (!o || o.confianza !== "completa")
            return "Faltan señales de Hyprland o PipeWire. No puedo confirmar si estás compartiendo."
        if (o.estado === "sin_transmision" || o.estado === "terminada")
            return "No detecto ninguna transmisión ahora. Una captura que no pase por Hyprland ni por su portal puede pasar inadvertida."
        if (o.estado === "pausada") return "La transmisión está en pausa. La sesión aún no ha terminado."
        if (o.estado !== "transmitiendo") return "Hay señales de captura, pero no puedo confirmar una transmisión."
        const apps = o.consumidores.filter(c => c.identificacion === "identificada").map(c => c.nombre || c.app_id_portal).filter(Boolean)
        const tipo = o.tipos.length === 1 && o.tipos[0] === "window" ? "una ventana" :
                     o.tipos.length === 1 && o.tipos[0] === "monitor" ? "la pantalla" : "contenido"
        return "Se está compartiendo " + tipo + ". " + (apps.length ? "El portal identifica a " + apps.join(", ") + ". " : "") +
               "No puedo confirmar si Ghost aparece en destino."
    }
    return "Estoy en modo local, sin IA conectada. Puedo consultar la transmisión, el parche y los límites de detección."
}
