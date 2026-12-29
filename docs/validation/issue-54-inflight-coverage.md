# Pérdida de cobertura durante peticiones HTTP · #54-AY

28 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#111](https://github.com/JFrancoG/SmartShoppingList/pull/111) en `a6c0072`.

## Criterio de aceptación

Una petición de baja admitida por el servidor promovido solo puede devolver éxito si al despacharla y al devolver la respuesta sigue vigente la misma pareja de conexiones verificadas al testigo y al registro de comprobantes. Si alguna falta o ha cambiado, el cliente debe recibir `503` con `service_unavailable` y `Retry-After: 1`. Una respuesta temporal deja el resultado de la operación pendiente de consulta.

El [filtro de laboratorio](../../server/Tests/SmartShoppingListServerTests/DeletionPromotionHTTP.swift) compara el arranque de PostgreSQL, la política síncrona y el PID y la hora de inicio de cada emisor. Exige `remote_apply` y conserva las comprobaciones de confirmación individual de la [#54-AW](issue-54-http-deletions.md). Este ensayo solicita pausas mediante `SL_INFLIGHT_COVERAGE=1` y cinco valores fijos de `X-Lab-Hold`. Cada pausa espera una señal privada durante un máximo de 30 segundos.

Los ensayos `--inflight-coverage`, [`--registry-load`](issue-54-registry-load.md) y [`--bounded-admission`](issue-54-bounded-admission.md) fijan `NIO_SINGLETON_GROUP_LOOP_COUNT=1`. Las dos peticiones comparten así el mismo bucle de eventos aunque el equipo tenga muchos núcleos. El [servidor promovido del ensayo](../../server/Tests/SmartShoppingListServerTests/IntegratedRecovery.swift) admite dos conexiones a PostgreSQL en ese bucle. Una puede esperar la aplicación síncrona del `COMMIT` mientras la otra comprueba la cobertura y permite devolver `503` dentro del plazo. Se mantiene la configuración habitual en los demás ensayos.

## Tres interrupciones en el promovido

El [coordinador](../../server/recovery/inflight_coverage.py) desactiva una suscripción de PostgreSQL y comprueba la ausencia del emisor y la continuidad del otro. Mientras falta cobertura debe rechazarse incluso la reserva de un trabajo confirmado. Para renovar la admisión se verifica qué conexión cambió, se prueba la aplicación síncrona y se concilian los dos historiales.

1. **Antes de tramitar la baja.** Con la cuenta 3 confirmada, se detiene el envío de la 4 y se desconectan los comprobantes. Tras el `503` debe seguir habiendo una única operación `prepared` con el mismo desafío, sin reclamar y con su `nonce`. Al recuperar la cobertura se comprueban ambas sesiones y se reutiliza el desafío original.
2. **Con cuatro respuestas preparadas.** Se retienen el estado privado, la cancelación y las dos consultas de sesión de la cuenta 3. Se desconecta el testigo y se liberan el estado y una sesión. La cancelación se libera con el testigo reconectado y aún sin verificar. La última respuesta se libera cuando una consulta nueva para esa misma sesión ya tiene éxito. Las cuatro antiguas deben devolver `503`. En estas pausas y en la del envío anterior se exige que el socket siga abierto, sin bytes adelantados y con respuesta en menos de cinco segundos desde la liberación.
3. **Durante el `COMMIT`.** Se bloquea la aplicación del comprobante de la 4, se observa la espera `SyncRep`, se desconecta el testigo y se verifica que sigue la espera antes de interrumpirla. El `202` local queda retenido. El cliente recibe `503`. Al recuperar los dos registros vuelven las señales de la 3, pero la 4 sigue sin mostrar aceptación hasta confirmar su trabajo. Se comprueba un único intercambio simulado con Apple por cuenta, sin revocación anticipada, y la purga de las tres bajas pendientes en cada restauración final.

## Reproducción

Seguir la [preparación local](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/`, con un usuario sin privilegios y PostgreSQL 18 en `PATH`, ejecutar

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py inflight-coverage
```

Para diagnóstico, `bash recovery/rehearse.sh --inflight-coverage` muestra el progreso. La [CI](../setup/ci.md#coverage-loss-during-http-requests--54-ay) exige 32 marcas en orden, incluidas cinco específicas de la #54-AY. Rechaza marcas omitidas, repetidas o desordenadas y la salida más corta de la #54-AW. Las [doce pruebas adicionales](../../server/recovery/test_inflight_coverage.py) cubren cambios de emisor, identidad y consumo del desafío, bytes prematuros y cierre de la conexión.

## Validación local del 28 de diciembre

En macOS arm64 con Swift 6.4.4 pasaron los 32 controles y las seis restauraciones físicas con PostgreSQL 18.6 en el laboratorio preparado para CI y con 18.7 en el árbol de trabajo. En ambos entornos pasaron las regresiones de #54-AW (27 controles) y #54-AX (28), además de 442 pruebas Python sin omisiones. La #54-AV superó sus 22 controles en 18.6.

Como control negativo, en una copia temporal se sustituyó la última comparación de identidad por la mera disponibilidad de los dos registros. El ensayo detectó un `200` en lugar del `503` esperado al liberar la respuesta de sesión anterior a la reconexión. Con la comparación restaurada volvió a pasar.

La suite ordinaria del servidor con PostgreSQL 18.6 informó de 229 pruebas en 14 suites con 18 omisiones condicionales. Persiste el [aviso conocido de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571). Pasaron los validadores de contrato, diseño y reparto de ensayos, `actionlint` y la comprobación de sintaxis de Bash.

En las dos primeras ejecuciones de Linux el subproceso terminó con código 1 sin exponer el motivo. Las tres repeticiones locales pasaron las 32 comprobaciones. Se añadió un diagnóstico que conserva el fallo e informa del progreso, las ubicaciones de código y las discrepancias de estado HTTP sin publicar la salida completa. Con este control adicional pasaron 443 pruebas Python.

En Linux, el diagnóstico de `9207bfb` localizó un `TimeoutError` tras 15 de 32 controles al consultar otra baja durante la espera del `COMMIT`. Con un único bucle y una sola conexión se reprodujeron localmente la misma secuencia y el mismo fallo. Con dos conexiones y el mismo bucle compartido pasaron los 32 controles y las seis restauraciones en PostgreSQL 18.6 y 18.7. Se conserva el límite de cinco segundos y se exige el mismo `503`.

## Límites

El ensayo observa la cobertura de los dos registros independientes en puntos concretos. No detecta cualquier interrupción entre comprobaciones ni garantiza la entrega después de la última. El archivador WAL sigue activo. El laboratorio usa datos sintéticos, sockets Unix privados y la API 0.6 de pruebas. Quedan fuera los cortes del archivado WAL, el transporte HTTPS público, iOS, Apple real y los servidores desplegados.
