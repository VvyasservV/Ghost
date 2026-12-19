# P0d · Detalles de implementación del v3

El parche archivado coincide con el empleado en el RPM 0.57.2-6.ghostp0d3. Además de la consulta de ADR-0006 contiene dos correcciones observadas durante el laboratorio.

- Al buscar una sesión de región, convierte las coordenadas lógicas a píxeles redondeados con la escala del monitor. A escala 2×, dos consultas durante una captura sostenida dieron un solo identificador estable.
- Al desconectarse el cliente Wayland, finaliza las sesiones gestionadas de ese cliente. Se recorre una copia porque detener una sesión modifica la lista. El portal puede seguir conectado tras terminar una llamada. En ese caso una sesión con compartiendo en falso puede conservar su identificador.

La mención a «Ghost P0d v2» en el comentario de los recursos de escena describe la corrección del desenfoque introducida en v2 y conservada en v3. Se mantiene el fichero de evidencia sin editar para que coincida byte a byte con el parche empaquetado. SHA-256 `3d7714033e4d400c79da52e39029c11cde577ed24e2188e902ef70c7defc3a8b`.
