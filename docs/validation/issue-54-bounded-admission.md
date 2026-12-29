# Control de admisión, espera limitada y capacidad reservada · #54-BB

29 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#114](https://github.com/JFrancoG/SmartShoppingList/pull/114) en `f46334f`.

## Decisión que se ensaya

En la [#54-BA](issue-54-registry-load.md), una aceptación detenida en `SyncRep` y una consulta privada que esperaba su bloqueo llegaron a ocupar las dos conexiones del servidor promovido. Las consultas de sesión de otra cuenta quedaron en cola. La [#54-R](issue-54-replica-availability.md) separaba las peticiones por método HTTP. Las [rutas de baja](../../server/Sources/SmartShoppingListServer/AccountDeletion/AccountDeletionRoutes.swift) utilizan `POST` tanto para consultar la sesión como para aceptar una baja.

La #54-BB mantiene las dos conexiones y un único bucle NIO. El [filtro del servidor de pruebas](../../server/Tests/SmartShoppingListServerTests/DeletionPromotionHTTP.swift) limita las peticiones antes de que consulten PostgreSQL. Reserva capacidad por concurrencia en estas rutas, sin crear un tercer canal de base de datos.

| Petición | Capacidad | Si está ocupada |
| --- | --- | --- |
| `POST /v1/account/deletion-session-status` | Una consulta de sesión | Rechazo inmediato de una segunda consulta simultánea |
| `POST /v1/account/deletions/status` | Una plaza general compartida | Una única espera de hasta un segundo, con prioridad frente a nuevas entradas |
| Resto de rutas de baja, incluida cancelación | La misma plaza general | Rechazo inmediato, aunque la posición de espera esté libre |

Los rechazos devuelven el error JSON del contrato 0.6 con HTTP `503`, `service_unavailable` y `Retry-After: 1`. El plazo afecta a la entrada. Un `COMMIT` en curso conserva la plaza general hasta finalizar. Un `503` tras un envío deja pendiente consultar el comprobante original.

## Evidencia exigida

El [coordinador](../../server/recovery/bounded_admission.py) ejecuta dos laboratorios sucesivos con datos sintéticos, primero con el testigo y luego con los comprobantes como registro afectado. Conserva los controles de promoción de la #54-BA, incluida la prueba de que el acuse de la réplica física no sustituye al registro retrasado.

1. Desconectar el registro. Las sesiones y el envío deben recibir errores reintentables. El trabajador sigue sin poder reservar el trabajo confirmado al reconectar. Solo puede hacerlo tras verificar los dos emisores y sus historiales. La reserva de prueba se revierte.
2. Retener una consulta privada. Rechazar el envío de la baja 4 antes de consumir el desafío. Poner en espera una consulta de su comprobante, liberar la plaza y comprobar que la consulta devuelve el estado preparado correcto. Verificar de nuevo el desafío.
3. Reintentar el mismo envío y frenar la aplicación de cambios en el suscriptor elegido. Comprobar el avance del otro registro y la espera real del `COMMIT`. Encolar una consulta privada. Abrir 20 conexiones HTTP adicionales, alternando estado y cancelación de la baja 3. Todas deben recibir `503` antes de que venza la consulta en cola.
4. Volver a ocupar la posición de espera. Retener una consulta de sesión y comprobar el rechazo de una segunda. Liberarla y comprobar 20 respuestas positivas para las dos sesiones de la baja 3. Las dos sesiones de la baja 4 deben recibir `503`. PostgreSQL debe mostrar solo el `COMMIT` activo del servicio en los puntos de control.
5. Tras el segundo vencimiento, comprobar que el envío sigue pendiente. Liberar el registro. El envío recibe `503` pese a la aceptación interna. Hasta la confirmación independiente se rechaza la reserva del trabajo con `P5403`. Reconciliar los dos comprobantes y las cuatro sesiones, exigir un intercambio simulado por cuenta y seis restauraciones físicas por escenario.

### Una sesión puede ver datos anteriores al COMMIT

La primera ejecución obtuvo `200` al consultar la baja pendiente. Mientras el escritor esperaba al suscriptor, otra conexión aún veía la cuenta con el desafío consumido, la sesión vigente y sin el comprobante de sesión. El ensayo comprueba esa vista mediante SQL antes de consultar por HTTP. El filtro retiene una respuesta negativa si esa cuenta tiene la baja preparada con un desafío reclamado o una aceptación ya registrada. Las señales positivas siguen requiriendo confirmación independiente. Una cuenta preparada con el desafío intacto sigue recibiendo `false`.

Esta regla es conservadora. Un desafío consumido con un intercambio fallido también podría requerir conciliación. El laboratorio no determina por sí solo si un intercambio externo incierto llegó a completarse.

## Reproducción y límites

Desde `server/`, con el [entorno de recuperación](../../server/recovery/README.md) y un usuario sin privilegios, ejecutar lo siguiente.

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py bounded-admission
```

Para diagnóstico se puede ejecutar `bash recovery/rehearse.sh --bounded-admission`. La [CI](../setup/ci.md#bounded-deletion-admission--54-bb) exige 66 marcas ordenadas y dos informes agregados `BOUNDED_ADMISSION`. Las [pruebas negativas](../../server/recovery/test_bounded_admission.py) rechazan, entre otros casos, un rechazo inmediato presentado como vencimiento, la pérdida de muestras, una espera excesiva o una respuesta sin la indicación correcta de reintento.

Los límites de laboratorio admiten menos de 750 ms para el rechazo sin cola, menos de un segundo para la consulta liberada a tiempo, de uno a menos de dos segundos para observar cada vencimiento y menos de cinco segundos para recibir la respuesta del envío. Los márgenes incluyen el transporte HTTP local y la planificación de tareas.

## Resultados locales

En macOS arm64 con Swift 6.4.4 pasaron las 66 comprobaciones y las 12 restauraciones físicas por versión de PostgreSQL. Se usó el laboratorio preparado con las revisiones fijadas de #65 y #66 para 18.6 y el árbol de trabajo para 18.7. Los tiempos se expresan en milisegundos. Cada p95 corresponde a la posición 19 de 20 observaciones ordenadas. El resto son mediciones individuales.

| Observación | 18.6 testigo | 18.6 comprobantes | 18.7 testigo | 18.7 comprobantes |
| --- | ---: | ---: | ---: | ---: |
| Sesión en condiciones normales · p95 | 5,05 | 4,85 | 4,71 | 4,86 |
| Sesión confirmada con reserva · p95 | 8,53 | 4,94 | 6,25 | 5,21 |
| Exceso de estado o cancelación · p95 | 4,53 | 4,46 | 10,78 | 8,00 |
| Espera resuelta con éxito | 84,17 | 93,28 | 91,02 | 86,38 |
| Primer vencimiento | 1007,12 | 1012,63 | 1008,24 | 1004,21 |
| Segundo vencimiento | 1007,68 | 1003,22 | 1013,30 | 1001,35 |
| Envío pendiente de confirmación | 2127,43 | 2131,39 | 2132,14 | 2110,13 |

En cada escenario, las 20 consultas de sesión de la cuenta confirmada recibieron `200` mientras las 20 solicitudes privadas en exceso recibieron `503`. Las dos esperas expiraron antes de liberar la replicación. El tiempo del envío incluye ambos vencimientos provocados por el coordinador. La #54-BA y la #54-BB usan cargas y pausas distintas, por lo que sus percentiles no permiten estimar una mejora porcentual del rendimiento.

Pasaron las 487 pruebas de recuperación en ambos entornos. La suite Swift de la copia preparada con #65 y #66 informó de 231 pruebas en 14 suites con 20 omisiones condicionales. También pasaron los ensayos de #54-AW (27 comprobaciones), #54-AX (28), #54-AY (32) y #54-BA (64), además de los validadores de contrato, diseño y reparto de ensayos, `actionlint` y `git diff --check`.

La advertencia conocida de [JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571) se mantiene. La ejecución remota queda pendiente de publicación.

El filtro se instala solo en el servidor promovido de este ensayo. Se mantiene la #54-BA sin esta reserva para poder comparar ambos comportamientos. El proceso de pruebas, los dos registros y los clientes utilizan sockets Unix del mismo equipo. La [#54-BC](issue-54-traffic-readiness.md) ensaya la retirada de tráfico en un proxy local. Siguen pendientes la medición entre máquinas y la mezcla de tráfico habitual. El ensayo no cambia el servidor distribuible, el cliente, Railway ni la configuración de un proveedor.
