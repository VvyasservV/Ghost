// Respuestas de consulta local. No hay llamadas de red ni almacenamiento.
function respuesta(texto, estado, datos, activas) {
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
    if (activas) {
        if (!datos.length) return "No encontré coincidencias en las fuentes activas. Prueba con el nombre de un proyecto o una tecnología."
        return datos.map(d => d.fuente + (d.pagina ? " · pág. " + d.pagina : "") + "\n" + d.texto).join("\n\n")
    }
    return "Estoy en modo local, sin IA conectada. Puedo consultar la transmisión, el parche y los límites de detección."
}

// Propuesta editable. Si no hay indicios sólidos, conservar la lectura completa.
function enunciado(texto) {
    const lineas = texto.split("\n")
    const inicio = /^\s*(?:given\b|dado[s]?\b|dada[s]?\b|write a\b|implement\b|implementa\b|escribe\b|devuelve\b|crea una?\b|diseña\b|find the\b|calcula\b|return the\b|¿)/
    const seccion = /^\s*(?:example|ejemplo|entrada|salida|input|output|constraints|restricciones|explicacion|explanation|limites|follow.up)\b/
    let a = -1, b = -1
    for (let i=0; i<lineas.length; ++i) {
        const l = lineas[i].toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"")
        if (a < 0 && inicio.test(l)) a = i
        if (a >= 0 && seccion.test(l)) b = i
    }
    if (a < 0 || b < a) return texto
    if (a > 0 && lineas[a-1].trim() && lineas[a-1].length < 70 && !/[|]/.test(lineas[a-1])) {
        --a
    }
    while (b+1 < lineas.length && (lineas[b+1].trim() ||
           /^\s*(?:\d|[-+*•]|[a-z]+\s*[<>=])/i.test(lineas[b+2] || ""))) ++b
    return lineas.slice(a,b+1).join("\n").trim()
}
