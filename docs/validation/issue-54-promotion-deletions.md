# Nuevas bajas durante una promoción · #54-AV

28 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#107](https://github.com/JFrancoG/SmartShoppingList/pull/107) en `f7cb158`.

## Criterio de aceptación

Una baja aceptada justo antes de perder el origen debe conservar su operación y poder confirmarse en el servidor promovido. Otra solicitud preparada antes del cambio debe seguir siendo utilizable después de cada rechazo. Cada solicitud debe consumir una sola autorización simulada de Apple. El trabajador solo puede tomar una baja cuando está confirmada y el escritor tiene autorización vigente.

El [ensayo Swift](../../server/Tests/SmartShoppingListServerTests/InterruptedDeletion.swift) usa el servicio de bajas y el trabajador reales con un proveedor Apple simulado. El [coordinador](../../server/recovery/promotion_deletions.py) compara el testigo y los comprobantes independientes. La respuesta `accepted` del servicio acredita la aceptación local. El laboratorio condiciona la visibilidad del estado privado y de la señal de una segunda sesión a una fila en `confirmed_jobs`. Esta política solo se aplica en pruebas.

## Secuencia y comprobaciones

Se mantienen la [rotación con WAL activo](issue-54-live-promotion.md) y la [pérdida del escritor durante una copia física](issue-54-interrupted-backup.md). Las dos primeras bajas definen el punto de partida. La 1 ya está purgada y sus evidencias siguen retenidas. La 2 está confirmada y pendiente de purga. Las cuentas 3 y 4 tienen solicitudes preparadas y dos sesiones cada una. Las tres restauraciones preliminares deben conservarlas intactas.

| Momento | Resultado exigido |
| --- | --- |
| Copia en curso, después de retirar la generación caducada en A | El origen acepta la baja 3 con aplicación síncrona en la réplica, el testigo y los comprobantes. Se cierra la conexión Swift sin publicar la confirmación. |
| Antes y después de perder el origen | La réplica conserva la operación 3, su cuenta y el historial fechado vinculado al catálogo. Solo figura confirmada la 2. Se comprueba la cobertura de ambos slots antes de promover. |
| Sin suscriptores, solo testigo, solo comprobantes o ambos sin verificar | La misma solicitud 4 y el trabajador reciben `P5401`. No hay intercambio de código ni revocación. La segunda sesión de la cuenta 3 sigue sin confirmación. |
| Tras comprobar ambos emisores | Una identidad de emisor distinta y un comprobante ausente impiden respectivamente renovar la autorización y confirmar la operación 3. Con las pruebas correctas se confirma la operación original. |
| Nueva aceptación en el servidor promovido | Se bloquea la aplicación del comprobante 4. El testigo avanza hasta 4 y la conexión Swift espera en `SyncRep` durante el `COMMIT`. La confirmación falla mientras falta ese comprobante. |
| Tras liberar el bloqueo | Swift observa la aceptación pendiente. La confirmación exige ambos historiales completos. Los reintentos de las dos operaciones reciben `invalid_session` y los contadores siguen en un intercambio y cero revocaciones por cuenta. |

En las fases de un único suscriptor se consulta la segunda sesión y se verifica en PostgreSQL que la operación sigue pendiente. La consulta privada del servicio utiliza `FOR UPDATE` y su `COMMIT` puede esperar al suscriptor ausente. Se comprueba el estado privado sin suscriptores antes de configurar la pareja síncrona, con ambos conectados y después de confirmar. Se exige `P5403` al intentar asignar directamente cada trabajo sin su confirmación individual.

## Retirada y segunda pérdida

Se rechazan las sesiones de la cuenta 3 asociadas a la confirmación 4. Un corte anterior a la baja 4 o un comprobante 3 ausente o divergente deben impedir la retirada en B. Se conservan las comprobaciones de la copia de sustitución, del WAL de ambas líneas y de la interrupción entre las dos retiradas de evidencia caducada.

Después se pierden el escritor promovido, la clave activa y A. La ausencia del último comprobante impide iniciar la recuperación. Con los registros íntegros se ejecutan otras tres restauraciones.

- En un punto anterior a la promoción se aplican las bajas 2, 3 y 4 desde las evidencias independientes.
- Desde la nueva copia de la línea 2 y desde la última copia de la línea 1 se recupera el mismo cambio posterior a la copia. En ambos destinos se contrastan las tres confirmaciones con las operaciones y las sesiones revocadas antes de purgar.

Cada restauración final comprueba que las cuentas pendientes se han eliminado y que se conservan la cuenta de control, su sesión, su grupo y sus tres artículos.

## Repetición

Seguir la [preparación local](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/`, con un usuario normal y PostgreSQL 18 en `PATH`, ejecutar

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py promotion-deletions
```

Para diagnóstico, ejecutar `bash recovery/rehearse.sh --promotion-deletions`. El [control de CI](../setup/ci.md#recovery-checks) exige salida cero, 22 marcas en orden y los seis ficheros de restauración. Rechaza marcas omitidas, repetidas, desordenadas y la salida de la #54-AU por sí sola.

## Validación local

En macOS arm64 con Swift 6.4.4 pasaron los 22 controles y las seis restauraciones con PostgreSQL 18.6 y 18.7. Pasaron 403 pruebas Python sin omisiones, incluidos diez casos sobre la identidad de la baja y el control del orden de las marcas. La suite ordinaria de Swift informó de 229 pruebas en 14 suites con 18 omisiones condicionales. El ensayo dedicado se ejecutó por separado. Persiste el [aviso conocido de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571).

Con PostgreSQL 18.6 pasaron ocho regresiones. Se repitieron la interrupción de la confirmación (#54-AH), la promoción conjunta (#54-AJ), la baja interrumpida durante el cambio (#54-AK), la retención coordinada (#54-AO) y los cuatro ensayos de #54-AR a #54-AU.

Pasaron las comprobaciones del contrato, el sistema de diseño, `actionlint` y la sintaxis de Bash. La ejecución remota de CI queda pendiente.

## Límites

Un equipo, datos sintéticos, sockets Unix privados y una promoción. Sobreviven los dos registros independientes, el directorio de control y la custodia. Las solicitudes se preparan antes de la promoción y el proceso cliente conserva sus secretos. Quedan fuera un reinicio del cliente, la pérdida simultánea de otro registro, las llamadas reales a Apple, las rutas HTTP públicas y cualquier cambio en Railway o en la configuración desplegada.
