# Diagnóstico de rechazos por operación y fase · #54-BI

29 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#122](https://github.com/JFrancoG/SmartShoppingList/pull/122) en `b71b85c`.

En la [#54-BH](issue-54-service-objectives.md) hubo 25 respuestas HTTP 503 al consultar el estado de una baja en punta. La política selectiva atendió 169 de 180 consultas y la FIFO, 166 de 180. Faltaba saber cuántas rechazó el servidor por capacidad y cuántas se quedaron en el proxy durante una retirada de tráfico. Aquella medición carece de motivos individuales. Para contestar la pregunta se repite la carga.

## Resultado de la repetición

**En punta, los 33 rechazos de consultas de estado se produjeron en el proxy antes de llegar a Vapor.** En 16 casos la ruta estaba cerrada porque había una operación potencialmente modificadora al iniciar el sondeo. En los otros 17, la operación empezó durante la comprobación. Estos recuentos describen peticiones afectadas. Una misma retirada puede afectar a varias. No se observó pérdida de cobertura de los registros durante la carga.

| Fase y operación | Política | Éxitos / ofrecidas | HTTP 503 del proxy | HTTP 503 de Vapor |
| --- | --- | ---: | --- | --- |
| Punta, estado | Selectiva | 162 / 180 | 7 por operación activa y 11 por solapamiento | 0 |
| Punta, estado | FIFO | 165 / 180 | 9 por operación activa y 6 por solapamiento | 0 |
| Presión, estado | Selectiva | 309 / 360 | 0 | 50 por cola ocupada con decisión local y 1 con ruta ya cerrada |
| Presión, cancelación | Selectiva | 51 / 180 | 0 | 59 por operación en curso y 70 por cola ocupada |
| Presión, estado | FIFO | 297 / 360 | 38 por plaza llena y 25 esperas interrumpidas | 0 |
| Presión, cancelación | FIFO | 180 / 180 | 0 | 0 |

Las 25 esperas interrumpidas en FIFO se reparten entre 13 con operación activa y 12 con solapamiento. En las ráfagas, FIFO atendió 129 solicitudes de cancelación más y 12 consultas de estado menos que la selectiva. Estas cancelaciones comprueban que se conserva una baja ya aceptada. Las cancelaciones que sí cambian el estado se ensayan aparte.

En total, 12.924 de las 13.200 peticiones obtuvieron el resultado esperado. Se conciliaron 96 rechazos del proxy y 180 de Vapor, sin llegadas perdidas. Las 10.560 compras y las 660 consultas de sesión se completaron correctamente. Tanto en carga normal como al volver a ella se atendieron las 1.200 peticiones de cada fase. Tras la presión, todas las operaciones registraron su primer éxito en menos de 663 ms. Se realizaron 660 escrituras de fondo con confirmación síncrona.

**Las cuatro ventanas incumplen el objetivo provisional del 99 % para estado en punta.** Los éxitos agregados por política fueron del 90 % y del 91,7 %, aunque el peor p99 de las consultas atendidas en esa fase fue de 11,458 ms. La latencia de los éxitos por sí sola oculta el problema de disponibilidad.

**Siguiente ensayo recomendado.** Medir cuánto dura cada retirada y cuánto tarda el rearme tras finalizar una operación que se solapa con el sondeo. Comparar el sondeo periódico con una comprobación inmediata al terminar la operación. Mantener el cierre ante pérdida de cobertura y exigir dos observaciones válidas de la misma generación antes de reabrir. Ampliar la cola por sí solo no aborda el motivo observado en punta.

Los datos proceden de cuentas sintéticas, sockets Unix y un único equipo compartido con otras pruebas. Los resultados dependen del orden y del tiempo de ejecución. No permiten elegir proveedor, dimensionar producción ni atribuir retrospectivamente los 25 rechazos de la #54-BH. La política de admisión se mantiene sin cambios.

La [#54-BJ](issue-54-fast-rearm.md) ensaya esa comprobación anticipada y mide su coste con la misma mezcla de carga.

## Cómo se atribuye un rechazo

El [generador](../../server/recovery/service_load.py) conserva la fase de la llegada programada, incluso cuando el cliente empieza tarde o la respuesta llega en otra fase. El [proxy privado](../../server/recovery/readiness_proxy.py) acepta una única cabecera `X-Lab-Phase` con uno de los cuatro valores previstos. Identifica la operación por la ruta. La cabecera termina en el proxy y carece de efecto sobre la admisión. Los informes solo contienen agregados. Se excluyen identificadores, comprobantes, cuerpos y generaciones.

El [CSV de la ejecución](issue-54-service-diagnostics.csv) contiene 96 filas, una por laboratorio, política, fase y operación. En cada fila se cumplen `offered = ok + refused + missed` y `refused = proxy_503 + vapor_503`. La suma de los recuentos en `reasons` coincide con `refused`. Una fila sin rechazos lleva los dos contadores a cero y el desglose vacío.

| Motivo en `reasons` | Interpretación |
| --- | --- |
| `proxy.full`, `proxy.timeout` | La plaza FIFO de la operación ya estaba ocupada o se agotó la espera. La sesión evita esa cola. |
| `proxy.probe_mutation`, `proxy.probe_overlap` | Al comenzar la comprobación había una operación potencialmente modificadora o se admitió una durante el sondeo. Se retiró el tráfico por precaución. Ninguna de estas señales demuestra una caída de un registro. |
| `proxy.probe_coverage` | La comprobación de cobertura falló y la ruta estaba cerrada al llegar la petición. |
| `proxy.withdrawn.<causa>` | Una retirada interrumpió la espera en FIFO. Se conserva la primera causa aunque haya una reapertura inmediata y otro cierre. |
| `server.<motivo>.local` | Vapor rechazó por capacidad y el proxy conservó la ruta. Por ejemplo, `occupied` indica una cancelación que no podía esperar y `queue` una cola ocupada. |
| Otras decisiones de Vapor | Se distinguen ruta ya cerrada, vigencia agotada, cambio de generación, señal ausente y respuesta inválida, según la [#54-BF](issue-54-admission-diagnostics.md). |

El [validador](../../server/recovery/service_objectives.py) contrasta las filas con los totales por operación de cada capa y los reenvíos al servidor. En `diagnostics` se conservan también los sondeos, sus fallos y los cierres de cada ventana. Un cierre puede afectar a varias peticiones o a ninguna. Se exige evidencia para las retiradas por sondeo o respuesta del servidor y dos observaciones favorables por cada reapertura necesaria. La ventana excluye el arranque y el rearme posterior al ensayo.

Las llegadas perdidas antes del envío (`missed`) se contabilizan aparte. Las compras acceden al servidor directamente. Una respuesta de compra inesperada, una desconexión de cliente o una respuesta perdida invalidan el ensayo. La prueba mantiene los controles de integridad de compras y bajas, incluidos los de restauración fuera de la medición.

## Reproducción

Desde `server/`, con el [entorno local](../../server/recovery/README.md#repetir-el-ensayo) preparado, ejecutar

```bash
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py selective-admission
python3 recovery/ci_rehearsals.py selective-admission --sustained > servicio.log
python3 recovery/service_objectives.py < servicio.log > servicio.csv
```

La primera comparación ofrece 880 peticiones y comprueba el circuito de CI. El exportador exige la versión sostenida completa. Se mantienen los [objetivos provisionales y la mezcla de la #54-BH](issue-54-service-objectives.md#diseño). En cuatro ventanas de un minuto se alterna el orden de las políticas. Cada ventana dedica 15 segundos a cada fase, con 20, 60, 120 y 20 peticiones por segundo. El 80 % son compras. Ambos registros están disponibles durante la carga. La columna `registry` identifica el fallo provocado en otro momento del ensayo.

## Validación local

- La comparación breve con PostgreSQL 18.7 y la sostenida con 18.6 completaron cada una las 84 marcas en orden, ocho informes y doce restauraciones aisladas. Se volvieron a validar ambas salidas y se contrastaron los totales del CSV con sus 96 desgloses.
- Pasaron 588 pruebas Python en el árbol de trabajo y en la copia preparada para CI. Los [diez controles nuevos](../../server/recovery/test_service_diagnostics.py) cubren respuestas tardías, reaperturas, etiquetas privadas y diagnósticos incoherentes. Las [pruebas de exportación](../../server/recovery/test_service_load.py) verifican también el desglose de ambas capas en una misma fila.
- La suite Swift pasó con PostgreSQL local desechable. Registró 229 pruebas en 14 suites y 18 omisiones condicionales. Persiste el aviso conocido de [JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571).
- Pasaron los validadores de contrato, diseño y reparto de los 50 ensayos, además de `actionlint`, sintaxis Bash y `git diff --check`. El diagnóstico se integra en el paso de comparación existente. La CI remota queda pendiente de publicación.
