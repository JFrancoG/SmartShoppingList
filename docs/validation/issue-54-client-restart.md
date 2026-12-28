# Reinicio del cliente de baja durante la promoción · #54-AX

28 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#110](https://github.com/JFrancoG/SmartShoppingList/pull/110) en `97a6c4e`.

## Criterio de aceptación

Tras perder una respuesta o recibir un rechazo temporal, un proceso nuevo debe identificar la operación enviada, consultar su estado y conservar los datos locales hasta recibir la confirmación de esa misma baja. La recuperación no puede preparar otro desafío, repetir el envío ni depender de las credenciales de Apple. Volver a abrir el cliente después de confirmar debe dejar la limpieza ya hecha.

## Qué se conserva al terminar el proceso

El [cliente de prueba](../../server/recovery/deletion_client.py) usa las rutas HTTP del contrato 0.6 de la [#54-AW](issue-54-http-deletions.md). Antes de preparar el desafío guarda el identificador de operación, el secreto de consulta, la revisión y la marca de envío a falso. Antes de solicitar la baja sustituye el registro con la marca a verdadero y verifica su lectura. Usa la publicación atómica del laboratorio con sincronización de fichero y directorio. Cada cuenta tiene un directorio privado, una clave local independiente y un registro cifrado con AES-GCM vinculado a la cuenta. Las sesiones, el desafío y la autorización simulada quedan fuera del registro.

El [coordinador](../../server/recovery/client_restart.py) proporciona las sesiones sintéticas por una tubería al proceso inicial y recibe el identificador de la operación para contrastarlo con PostgreSQL. Conserva las sesiones para consultar las dos señales de cada cuenta por separado. Cada reapertura ejecuta otro intérprete con el entorno vacío. Recibe el identificador de cuenta por entrada estándar y las rutas del almacén local y del socket por argumentos. Recupera el comprobante del disco y solo envía `POST /v1/account/deletions/status`.

## Dos puntos de interrupción

1. **Respuesta perdida en el origen.** Vapor alcanza la aceptación local de la cuenta 3 y retiene la respuesta. El cliente verifica que todavía no puede leerla y termina abruptamente con la conexión abierta. El coordinador comprueba la salida antes de liberar la respuesta. Se pierde el escritor durante la copia física y se promueve la réplica.
2. **Reapertura en el promovido.** Cada fase de reconexión usa un proceso nuevo. Con ambos registros desconectados, solo el testigo, solo los comprobantes y ambos sin verificar, se exige `503` con `service_unavailable` y `Retry-After: 1`. El coordinador espera al menos un segundo antes de repetir la consulta. También se prueba la falta de un comprobante. Se verifica la huella del registro guardado, el contenido de los datos locales sintéticos, ambas sesiones y la identidad del único trabajo aceptado. Tras conciliar los dos historiales, solo un `200` con el estado `accepted` de la operación original permite eliminar el fichero de datos locales.
3. **Confirmación interrumpida en el promovido.** Para la cuenta 4 se retrasa el registro independiente y se interrumpe la espera del `COMMIT`. El cliente recibe el `503` y termina sin registrar un resultado. Se reabre durante el bloqueo y después de la llegada del comprobante, todavía sin confirmación. La cuenta 3 mantiene sus señales de aceptación. Tras confirmar la 4 se comprueba la limpieza de ambas cuentas en nuevas aperturas.
4. **Comprobación externa.** Las rutas de prueba verifican un solo intercambio simulado con Apple por cuenta y ninguna revocación anticipada. Las cuatro sesiones y los trabajos se contrastan con PostgreSQL. Se mantienen las seis restauraciones físicas y la purga de las tres bajas pendientes en cada una de las tres restauraciones finales.

## Reproducción

Seguir la [preparación local](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/`, con un usuario sin privilegios y PostgreSQL 18 en el PATH, ejecutar

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py client-restart
```

Para diagnóstico se puede ejecutar `bash recovery/rehearse.sh --client-restart`. La [CI](../setup/ci.md#deletion-client-restart-during-promotion--54-ax) exige 28 marcas en orden, sin repeticiones. Rechaza la salida del ensayo de la #54-AW. Las [pruebas del cliente](../../server/recovery/test_client_restart.py) observan el estado guardado al recibir las solicitudes y comprueban que las reaperturas solo consultan el estado. Incluyen fallos de escritura, falta de clave o comprobante, datos truncados, permisos excesivos, cuenta u operación distinta y respuestas ambiguas.

## Validación local del 28 de diciembre

En macOS arm64 con Swift 6.4.4 pasaron los 28 controles y las seis restauraciones con PostgreSQL 18.6 en el laboratorio preparado con las revisiones fijadas de #65 y #66 y con PostgreSQL 18.7 en el árbol de trabajo. La regresión de #54-AW pasó sus 27 controles en ambos entornos y la de #54-AV pasó los 22 en 18.6.

Cada entorno superó 429 pruebas Python sin omisiones, incluidas las doce del cliente y el control de las evidencias de CI. La suite ordinaria del servidor con PostgreSQL 18.6 informó de 229 pruebas en 14 suites con 18 omisiones condicionales. Persiste el [aviso conocido del manifiesto de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571).

Pasaron los validadores de contrato, diseño y reparto de ensayos, además de `actionlint` y la comprobación de sintaxis de Bash. La ejecución remota de la CI queda pendiente de publicación.

## Límites

El fichero de datos locales representa la limpieza. La clave y el comprobante sobreviven al proceso en el mismo equipo desechable. El coordinador, los dos registros independientes y el almacenamiento siguen disponibles. El filtro de confirmación es experimental. Se usan sockets Unix privados y datos sintéticos. Quedan fuera la pérdida del dispositivo, el llavero y la interfaz de iOS, el comportamiento de clientes instalados, HTTPS público, Apple real y el alojamiento de producción.
