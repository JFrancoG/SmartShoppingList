# Admisión selectiva y continuidad ante saturación · #54-BE

29 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#117](https://github.com/JFrancoG/SmartShoppingList/pull/117) en `e62213a`.

## Cuándo puede continuar el tráfico

En la [#54-BD](issue-54-mixed-load.md), cualquier respuesta 5xx de Vapor cerraba la ruta completa de bajas. Un cliente que encontraba la cola llena podía interrumpir las consultas de sesión de otras cuentas. El [ensayo](../../server/recovery/selective_admission.py) conserva el sondeo periódico de la #54-BD y separa tres decisiones.

| Situación | Respuesta del laboratorio |
| --- | --- |
| Plaza ocupada, cola llena o espera agotada antes de iniciar la operación | Devolver el error reintentable del contrato 0.6 a esa petición. Solo se conserva una ruta ya abierta con una señal de capacidad válida de la misma generación. |
| Falta de cobertura, error sin clasificar, señal caducada o aceptación sin confirmar | Retirar la ruta. Un resultado favorable anterior al fallo nunca basta para autorizar una baja. |
| Recuperación | Exigir la verificación de ambos emisores y sus historiales, la confirmación independiente de las aceptaciones y dos muestras válidas de la misma generación antes de reabrir. |

El [filtro de pruebas](../../server/Tests/SmartShoppingListServerTests/DeletionPromotionHTTP.swift) identifica exclusivamente los rechazos de admisión con la cabecera privada `X-Lab-Busy-Epoch`. El [proxy](../../server/recovery/readiness_proxy.py) descarta esa cabecera si viene del cliente y nunca se la devuelve. Solo admite una coincidencia exacta con una generación vigente, un `503` JSON del contrato y `Retry-After: 1`. Una negativa de capacidad **no renueva la vigencia, no cuenta como sondeo favorable y no reabre una ruta**. Si se pierde la respuesta de Vapor, el proxy cierra la ruta sin repetir la operación y el ensayo falla.

En modo selectivo, la consulta de cobertura puede coincidir con una lectura de estado o sesión. Una operación que pueda modificar datos, incluida una cancelación, impide una muestra positiva si está activa al comenzar la consulta o se admite mientras se ejecuta. La muestra caduca al segundo y debe completarse en menos de 500 ms. El servidor sigue comprobando la cobertura de cada operación. La consulta de disponibilidad no reserva una conexión adicional.

## Pruebas de continuidad

El laboratorio usa dos conexiones de servicio, un bucle NIO y sockets Unix privados. Se reconstruye una vez para el testigo y otra para los comprobantes.

1. Retener una lectura de estado y encolar otra. Intentar una baja, su cancelación y una tercera lectura. Las tres deben recibir `503` en menos de 750 ms cada una. Comprobar la integridad del desafío y una respuesta positiva para la sesión de la cuenta ya confirmada.
2. Mantener el sondeo durante la espera. La consulta en cola debe expirar entre 1000 y menos de 2000 ms. Comprobar que hubo cobertura favorable, que la ruta sigue abierta y que una nueva lectura ocupa la plaza libre. Liberar la primera consulta y verificar ambos comprobantes.
3. Retener una respuesta de sesión. Rechazar otra consulta de sesión sin interrumpir la lectura del comprobante. Desconectar el registro elegido con la respuesta aún retenida. Comprobar `/hello` disponible y `/ready` cerrado. Verificar que se retira la ruta y que la respuesta retenida acaba en `503`. La reconexión por sí sola mantiene bloqueado al trabajador.
4. Tras verificar la nueva pareja, repetir las 20 ráfagas de cuatro clientes y 20 escrituras síncronas de la [#54-BD](issue-54-mixed-load.md#carga-y-mediciones). Registrar por separado las respuestas correctas de cada cliente y los rechazos de capacidad reconocidos por el proxy. La carga se ejecuta con ambos registros disponibles.
5. Repetir la pérdida de un emisor, el envío entre dos sondeos y la espera en `SyncRep`. El trabajo pendiente sigue bloqueado hasta la confirmación. Exigir un único intercambio simulado por cuenta, los dos comprobantes correctos, las cuatro sesiones conciliadas y seis restauraciones físicas por escenario.

## Reproducción

Desde `server/`, con el [entorno de recuperación](../../server/recovery/README.md) y un usuario sin privilegios, ejecutar lo siguiente.

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py mixed-load
python3 recovery/ci_rehearsals.py selective-admission
```

La [CI](../setup/ci.md#selective-deletion-admission--54-be) conserva la comparación anterior y añade el modo selectivo al trabajo de continuidad. El [validador](../../server/recovery/mixed_reports.py) exige dos informes `SELECTIVE_ADMISSION` en orden y el coordinador exigía 68 marcas en la #54-BE. La [#54-BF](issue-54-admission-diagnostics.md) amplía ese mismo paso a 72 marcas y añade el diagnóstico de los cierres. La suma de los cuatro clientes debe coincidir con los éxitos. Los rechazos selectivos son un subconjunto de los `503` de Vapor. Las [pruebas negativas](../../server/recovery/test_selective_admission.py) cubren señales incompletas, duplicadas, tardías o con una generación distinta, pérdida de respuesta e informes inconsistentes. Para diagnóstico se puede ejecutar `bash recovery/rehearse.sh --selective-admission`.

## Mediciones locales

Para la comparación se volvió a ejecutar `mixed-load` en la misma revisión con PostgreSQL 18.6. Cada fila reúne los dos escenarios de 80 peticiones. El registro afectado se desconecta después de la carga. Los escenarios anteriores conservan sus propios criterios de admisión y retirada.

| Política | HTTP 200 | Proporción | 503 del proxy | 503 de Vapor | Sondeos válidos / total |
| --- | ---: | ---: | ---: | ---: | ---: |
| Por petición · #54-BD | 40/160 | 25,0 % | 120 | 0 | 40/40 |
| Periódica · #54-BD | 59/160 | 36,9 % | 80 | 21 | 43/57 |
| Periódica con admisión selectiva · #54-BE | 117/160 | 73,1 % | 4 | 39 | 55/57 |

La variante selectiva atendió 58 peticiones más que la periódica de referencia. Los rechazos del proxy bajaron de 80 a 4 y los de Vapor subieron de 21 a 39. Los 39 se clasificaron como rechazos locales de capacidad. Hubo 57 sondeos con ambas variantes periódicas. El mínimo de consultas SQL de disponibilidad pasó de 129 a 165 al completarse más sondeos favorables. Es una cota deducida de las tres consultas por respuesta favorable, sin contabilizar el trabajo de los sondeos fallidos.

### Resultados de la variante selectiva

La primera tabla distingue las respuestas correctas de cada cliente sobre 20 intentos. La columna «Locales» cuenta los rechazos que conservaron la ruta, ya incluidos en «503 Vapor». Los tiempos están en ms.

| PostgreSQL | Registro | Sesión | Estado aceptado | Estado preparado | Cancelar aceptada | 503 proxy | 503 Vapor | Locales | 200/s | p95 de 200 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 18.6 | Testigo | 20 | 17 | 15 | 8 | 0 | 20 | 20 | 35,01 | 22,37 |
| 18.6 | Comprobantes | 19 | 13 | 15 | 10 | 4 | 19 | 19 | 32,31 | 22,66 |
| 18.7 | Testigo | 19 | 9 | 19 | 10 | 4 | 19 | 18 | 32,80 | 24,00 |
| 18.7 | Comprobantes | 19 | 13 | 13 | 12 | 4 | 19 | 19 | 32,61 | 22,21 |

| PostgreSQL | Registro | Vencimiento en cola | Retirada por pérdida | Retirada por espera de replicación | Reapertura |
| --- | --- | ---: | ---: | ---: | ---: |
| 18.6 | Testigo | 1010,94 | 54,34 | 52,93 | 18,70 |
| 18.6 | Comprobantes | 1007,94 | 63,37 | 61,59 | 18,50 |
| 18.7 | Testigo | 1006,11 | 56,60 | 52,92 | 18,99 |
| 18.7 | Comprobantes | 1012,79 | 54,03 | 53,55 | 19,72 |

El máximo observado fue de dos conexiones activas de Vapor. Las retiradas se miden desde el inicio de la comprobación tras verificar el fallo e incluyen una pausa de 50 ms. La reapertura parte de la confirmación independiente y utiliza dos sondeos explícitos. Las mediciones excluyen la detección externa y la reparación.

## Interpretación y límites

Las consultas de sesión conservaron 39 de 40 respuestas correctas en 18.6. Las cancelaciones sobre una baja ya aceptada obtuvieron 18 de 40. Esa asimetría importa porque solo las lecturas privadas pueden esperar. Un `200` en esta cancelación acredita que el comprobante continúa aceptado. No demuestra que se haya cancelado una baja preparada.

En 18.7, con el testigo, una de las 19 negativas del servidor quedó fuera del recuento local. El informe no permite determinar su causa exacta. La política conservadora mantiene el cierre ante negativas sin una clasificación válida. No se debe ignorar indiscriminadamente un `503`.

El ensayo combina el tratamiento selectivo de los rechazos y la posibilidad de consultar cobertura durante las lecturas. El resultado mide el conjunto de ambos cambios. Las ráfagas sintéticas, la planificación de los hilos y las demás tareas del equipo impiden extrapolar estas proporciones a usuarios reales. Antes de adoptar la política conviene medir el reparto entre operaciones y el coste de los sondeos con tráfico representativo entre máquinas independientes. El servidor distribuible, los clientes y el alojamiento permanecen sin cambios.

## Validación local

PostgreSQL 18.6 y 18.7 superaron cada uno las 68 comprobaciones de la #54-BE, con dos informes y 12 restauraciones físicas por versión. En ambos entornos pasaron las 535 pruebas Python de recuperación sin omisiones.

En la copia preparada con las revisiones fijadas de las #65 y #66 y PostgreSQL 18.6 pasaron las regresiones de la #54-BB (66 comprobaciones), la #54-BC (64) y la #54-BD (128). La suite Swift informó de 231 pruebas en 14 suites y 20 omisiones condicionales. Persiste la advertencia conocida de [JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571).

Pasaron los validadores locales de contrato, diseño y reparto de ensayos, `actionlint`, la comprobación de sintaxis Bash y `git diff --check`. La CI remota queda pendiente de publicación.
