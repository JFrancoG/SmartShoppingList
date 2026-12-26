# Smart List · Cambio de tráfico entre servidores y reversión segura · #54-S

26 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#78](https://github.com/JFrancoG/SmartShoppingList/pull/78) en `104ab2a`.

## Cuándo se puede volver al servidor inicial

La primera escritura enviada al destino puede completarse aunque el cliente pierda la respuesta. **Antes de reenviarla, el intermediario registra en PostgreSQL que queda bloqueada la vuelta automática al servidor inicial.** Si el envío se interrumpe a partir de ese momento, se conserva la restricción hasta aclarar el resultado.

| Situación observada | Decisión del laboratorio |
|---|---|
| Permiso caducado, generación anterior o servidor incorrecto | Rechazar la solicitud. Una generación antigua tampoco puede detener una ruta posterior. |
| Solicitud anterior en curso | Detener nuevas entradas y dejar que termine la solicitud admitida. No cambiar el servidor mientras se mantenga el bloqueo compartido. |
| Destino en comprobación | Solo se permite la consulta de cuenta del coordinador. La entrada del cliente sigue respondiendo 503 con `Retry-After: 1`. |
| Destino verificado que solo ha servido lecturas | Se puede pausar el tráfico, verificar de nuevo el servidor inicial y darle un permiso nuevo. |
| Primera escritura preparada para envío al destino | Prohibir la vuelta automática, incluso después de reiniciar el intermediario. Conciliar el recibo y reanudar únicamente en el destino verificado. |

## Repetir el ensayo

Desde `server/`, como usuario normal, preparar los [requisitos locales](../../server/recovery/README.md#repetir-el-ensayo). Incluir `pg_basebackup`, `pg_verifybackup` y `pg_waldump` de PostgreSQL 18 en `PATH`.

```bash
swift build --build-tests --force-resolved-versions --jobs 3
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py traffic
```

Para diagnóstico se puede ejecutar `./recovery/rehearse.sh --traffic`. El [ejecutor de CI](../../server/recovery/ci_rehearsals.py) exige dos marcas de partición, dos de reconstrucción y cuatro de tráfico, todas en orden y sin duplicados. También exige un único informe `TRAFFIC` con dos tiempos positivos, finitos y crecientes.

## Qué se comprueba

El [intermediario de prueba](../../server/recovery/traffic.py) mantiene una entrada privada en `api.sock`. El cliente usa siempre la misma sesión y el contrato 0.6. Dos instancias de Vapor escuchan en `blue.sock` y `green.sock`. Las dos utilizan el escritor que ya cuenta con la [réplica síncrona de #54-P](issue-54-redundancy.md). Cada una aplica el [control de admisión de prueba](../../server/Tests/SmartShoppingListServerTests/TrafficCutover.swift) antes de entrar en la ruta real.

1. **Permiso y vuelta previa.** Una fila de control guarda el servidor, una generación única, la fase, el vencimiento y el bloqueo de la reversión. Se fuerza la caducidad del permiso inicial de 30 segundos. Una petición a través del intermediario y otra directa deben fallar. Una comprobación con la cuenta equivocada mantiene cerrado el tráfico. Tras validar el destino y servir una lectura, se vuelve al servidor inicial con otro permiso. No se admiten escrituras directas en el destino que eviten registrar la decisión.
2. **Solicitudes en curso.** Se retiene la fila de la cuenta hasta observar en PostgreSQL que la petición de «Lentejas» espera por ella. Se pausa la admisión y se rechaza «Garbanzos». El cambio de servidor requiere el bloqueo exclusivo correspondiente al bloqueo compartido de cada solicitud. El intento prematuro debe fallar. Al liberar la fila, «Lentejas» obtiene HTTP 201 y su recibo aparece en las dos bases.
3. **Cambio definitivo.** Se comprueba que el origen de base de datos sigue aislado, que el escritor y la réplica son los previstos, que la réplica rechaza escrituras y que la nueva instancia responde a `/hello` y devuelve la cuenta esperada en `GET /v1/me`. Tras abrir la ruta, se intenta escribir directamente en el servidor anterior con ambas generaciones. Las dos peticiones deben fallar.
4. **Respuesta perdida.** El intermediario registra el bloqueo de vuelta, envía «Garbanzos» y corta la conexión del cliente tras recibir HTTP 201. Se pausa el tráfico y se reinician tanto el intermediario como su conexión de control. La vuelta al servidor inicial debe seguir bloqueada. Antes de reintentar se exige un único recibo de «Garbanzos» y el mismo inventario en escritor y réplica.
5. **Conciliación.** Se valida de nuevo el destino. El cliente repite ambas operaciones con sus identificadores originales y recibe los cuerpos exactos de los dos recibos. Las tablas públicas deben permanecer iguales. Se esperan siete artículos y cuatro recibos de alta contando «Arroz» y «Avena» de #54-P. Se comprueba otra vez el rechazo de la reversión y se valida el acceso de la cuenta activa y el rechazo de las sesiones revocadas al recrear Vapor.

## Mediciones locales

El reloj monotónico arranca al pausar la entrada mientras la escritura de «Lentejas» sigue pendiente. Los dos hitos son acumulados desde esa pausa.

| Respuesta observada por el cliente | Ejecución 1 | Ejecución 2 |
|---|---:|---:|
| Primera lectura correcta en el destino (`read_ms`) | 53,589 ms | 50,739 ms |
| HTTP 201 recuperado tras perder la respuesta de «Garbanzos» (`receipt_ms`) | 160,305 ms | 157,139 ms |

El segundo hito incluye el fallo provocado, otra pausa, el reinicio del intermediario, la verificación de los datos y el reintento. Los tiempos dependen de la máquina y del orden de las comprobaciones. No se fija un objetivo de indisponibilidad para producción.

En macOS arm64 con Swift 6.4.4 y PostgreSQL 18.7, el coordinador completó dos ejecuciones consecutivas con las ocho marcas. Pasaron 83 pruebas Python sin omisiones y la suite ordinaria de Swift con 215 pruebas registradas en 14 suites y cuatro omisiones previstas. También pasaron los ocho ensayos anteriores de disponibilidad, conciliación de respuestas perdidas, redundancia, partición, pérdida del origen, cambio de escritor, recuperación integral desde tres y ocho migraciones y capacidad pequeña. La [CI remota](../setup/ci.md#recovery-checks) queda pendiente.

## Alcance operativo

El ensayo cambia el servidor de aplicación. El [cambio de escritor de PostgreSQL](issue-54-single-writer.md) y la [conciliación de efectos externos](issue-54-uncertain-outcomes.md) tienen pruebas separadas. Dos instancias de Vapor comparten proceso y máquina. La tabla de control, los permisos, el intermediario y sus cabeceras solo existen en este laboratorio. No se prueba la caída del host ni la pérdida del almacenamiento del coordinador.

En el alojamiento elegido quedan por validar el balanceador real, los dominios y certificados, las conexiones persistentes, la coordinación de trabajadores y notificaciones, los plazos, los clientes instalados y la autorización de reapertura. Cambiar el origen público de la app requiere revisar aparte la continuidad de credenciales, borradores e invitaciones. Este ensayo no utiliza Railway, DNS público ni servicios de Apple.
