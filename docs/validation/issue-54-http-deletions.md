# Respuestas HTTP de bajas durante una promoción · #54-AW

28 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#108](https://github.com/JFrancoG/SmartShoppingList/pull/108) en `6372fb7`.

## Criterio de aceptación

La pérdida de una respuesta HTTP debe permitir consultar la misma operación en el nuevo servidor. Si una aceptación local carece de confirmación independiente, ninguna de las dos sesiones puede recibir la señal que permite borrar datos locales. Una cancelación posterior tampoco debe deshacer la baja aceptada. El cliente debe distinguir una indisponibilidad temporal de una confirmación o de una revocación de sesión.

El ensayo combina la [interrupción de la confirmación](issue-54-interrupted-deletion.md) y la [promoción durante una copia física con nuevas bajas](issue-54-promotion-deletions.md). Se mantienen las dos primeras bajas de control, la rotación con el archivador activo y las seis restauraciones. Las cuentas 3 y 4 empiezan con dos sesiones cada una y sin desafío preparado.

## Frontera HTTP

El [cliente Python](../../server/recovery/http_deletions.py) usa HTTP sobre dos sockets Unix privados y el [contrato 0.6](../contracts/openapi.json). Recibe las sesiones sintéticas por una tubería y mantiene en memoria identificadores, secretos y solicitudes. Los dos [servidores Vapor de prueba](../../server/Tests/SmartShoppingListServerTests/DeletionPromotionHTTP.swift) se ejecutan sucesivamente en el mismo proceso Swift con conexiones nuevas. Se registran las [rutas reales](../../server/Sources/SmartShoppingListServer/AccountDeletion/AccountDeletionRoutes.swift) con autenticación de sesión, PostgreSQL y un proveedor Apple simulado.

El filtro experimental exige que los dos emisores coincidan con la autorización del escritor actual. Bloquea la consulta privada y la cancelación de una aceptación pendiente antes del `FOR UPDATE` que puede detener el `COMMIT`. También coteja la operación de una respuesta aceptada y las sesiones revocadas con `confirmed_jobs`. Solo se instala en este ensayo. Una respuesta temporal deliberada debe incluir `503`, `Retry-After: 1` y el error `service_unavailable` sin campos adicionales. Un fallo SQL genérico, una desconexión o una espera agotada no satisfacen esa comprobación.

## Qué se provoca

1. **Respuesta perdida en el origen.** El cliente consulta el impacto de ambas cuentas y prepara la 3 por HTTP. Exige `201`, estado `prepared` y señal negativa para ambas sesiones. Al solicitar la baja, Vapor alcanza el `202` interno y el filtro retiene la respuesta. El cliente comprueba que no hay bytes disponibles, cierra la conexión y libera la espera. El estado, la cancelación y las dos sesiones deben indicar indisponibilidad. Se detiene el primer servidor antes de perder el escritor.
2. **Promoción.** En el nuevo servidor se comprueban cuatro estados. Se prueban las dos suscripciones deshabilitadas, cada una por separado y las dos conectadas sin verificar. La consulta de impacto, la preparación de la 4, el reintento de la 3, su estado privado, la cancelación y ambas sesiones deben recibir el rechazo temporal en menos de cinco segundos por solicitud. La base debe seguir sin trabajo para la 4. El trabajador sigue bloqueado.
3. **Conciliación de la 3.** Después de verificar los emisores se retira temporalmente un comprobante. Se rechaza la confirmación y se comprueba que la respuesta sigue retenida hasta conciliar los dos historiales. El cliente recupera la operación original, comprueba que cancelar devuelve `accepted` y que las dos sesiones muestran `deletionAccepted=true`. Un reintento con la sesión revocada devuelve `401 invalid_session`.
4. **Confirmación interrumpida en el promovido.** El mismo intento de preparación de la 4 obtiene un desafío nuevo. Se bloquea la aplicación del comprobante. El testigo avanza y se comprueba que el suscriptor espera el bloqueo y que la conexión de prueba espera en `SyncRep` durante el `COMMIT`. Se interrumpe solo esa espera. El servicio genera un `202` local y el cliente recibe el `503` deliberado. Se comprueba que la 4 sigue retenida, tanto antes como después de recibir el comprobante y antes de confirmarlo. Las sesiones de la 3 siguen confirmadas.
5. **Resultado final.** Se repiten las consultas de ambas operaciones y sus cuatro sesiones. Cruzar los secretos de las dos solicitudes debe devolver `404 not_found`. Se exige un intercambio de código por cuenta y cero revocaciones externas en esta fase. Tras la segunda pérdida, las tres restauraciones finales aplican las tres bajas pendientes y conservan la cuenta de control.

## Repetición

Seguir la [preparación local](../../server/recovery/README.md#repetir-el-ensayo). En `server/`, con un usuario normal y PostgreSQL 18 en `PATH`, ejecutar

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py http-deletions
```

Para diagnóstico, ejecutar `bash recovery/rehearse.sh --http-deletions`. El [control de CI](../setup/ci.md#recovery-checks) exige salida cero, las 27 marcas en orden y los seis ficheros de restauración. Se mantiene la ejecución separada de `promotion-deletions`. Sus 22 marcas por sí solas no acreditan el recorrido HTTP.

## Validación local

En macOS arm64 con Swift 6.4.4 pasaron los 27 controles y las seis restauraciones tanto en PostgreSQL 18.6 como en 18.7. Pasaron 416 pruebas Python sin omisiones, incluidos doce controles de respuestas y la comprobación de las marcas de CI. La suite ordinaria de Swift informó de 229 pruebas en 14 suites con 18 omisiones condicionales. El ensayo dedicado se ejecutó por separado. Persiste el [aviso conocido de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571).

Con PostgreSQL 18.6 pasaron nueve regresiones. Se repitieron la interrupción de la confirmación (#54-AH), la baja interrumpida durante la promoción (#54-AK), los tres ensayos de retención y recuperación de #54-AM a #54-AO, las bajas y las copias con archivado activo (#54-AR y #54-AS), la copia interrumpida (#54-AU) y la promoción con bajas nuevas (#54-AV).

Pasaron las comprobaciones del contrato 0.6, el sistema de diseño, `actionlint` y la sintaxis de Bash. Queda pendiente ejecutar la CI remota.

## Límites

El filtro, las barreras de coordinación y las reglas de confirmación pertenecen al laboratorio. La prueba observa un `202` interno ante una confirmación incierta y demuestra el comportamiento de la protección propuesta. El ensayo no activa esa protección en el servicio desplegado. Antes de adoptarla habrá que revisar el tratamiento del `503` en los clientes instalados, los cambios de cobertura durante una petición y la duración de las esperas en el alojamiento real.

El cliente sobrevive al cambio con sus secretos en memoria. No se cubren un reinicio del cliente, HTTPS público, la pérdida simultánea de otro registro, las llamadas reales a Apple ni un cambio de proveedor. Sin cambios en Railway, producción, Sandbox o la aplicación iOS.
