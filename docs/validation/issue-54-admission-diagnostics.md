# Diagnóstico de rechazos y retirada de tráfico ante saturación · #54-BF

29 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#118](https://github.com/JFrancoG/SmartShoppingList/pull/118) en `b80e27b`.

## Pregunta y alcance

En la [CI de la #54-BE](https://github.com/JFrancoG/SmartShoppingList/issues/54#issuecomment-8185169547), dos respuestas de Vapor quedaron fuera del contador de rechazos locales. Ese contador solo aumentaba si la ruta seguía abierta con una generación vigente al procesar la respuesta. El diagnóstico separa el motivo que observa el servidor de la decisión que toma el proxy. Los informes antiguos no permiten atribuir retrospectivamente esos dos casos.

Se conserva la política de la [#54-BE](issue-54-selective-admission.md). Solo el [servidor de pruebas](../../server/Tests/SmartShoppingListServerTests/DeletionPromotionHTTP.swift) emite `X-Lab-Reason` en la variante selectiva. El [proxy privado](../../server/recovery/readiness_proxy.py) descarta las cabeceras internas de entrada y salida. El motivo por sí solo nunca autoriza una operación. Un rechazo local exige la respuesta del contrato, la señal de capacidad, la misma generación y la ruta abierta dentro de plazo. Una respuesta perdida sigue invalidando el ensayo sin repetir la petición.

## Control de una respuesta tardía

El [coordinador](../../server/recovery/selective_admission.py) repite el control con el testigo y con el registro de comprobantes en dos laboratorios aislados.

1. Retener una consulta de estado, llenar la cola y exigir tres rechazos locales inmediatos y un vencimiento. Verificar que se reutiliza la plaza y que el desafío sigue intacto.
2. Ocupar la plaza reservada de sesión. Verificar que otra consulta de sesión se rechaza localmente y el estado continúa disponible.
3. Retener un segundo rechazo real de sesión antes de que el proxy lo clasifique, sin bloquear los sondeos. Desconectar el emisor elegido y exigir que falle la cobertura aunque el proceso siga vivo.
4. Liberar el rechazo. Exigir `session.session.closed`, conservar el primer instante de retirada y bloquear el tráfico. La respuesta positiva retenida también debe acabar en un `503`. Verificar los dos registros antes de reabrir.
5. Con ambos registros disponibles, medir la misma carga que en la #54-BE. Después provocar la pérdida de un emisor, un envío con una muestra anterior al fallo y una espera de escritura síncrona. Distinguir cobertura perdida, escritura activa y aceptación aún sin confirmar. Conservar la conciliación de ambas bajas, las cuatro sesiones y seis restauraciones físicas por escenario.

Los fallos provocados quedan fuera de las cifras de carga. El control tardío demuestra un motivo posible para que un rechazo de capacidad quede fuera del contador local.

## Cómo leer cada informe

Cada informe `SELECTIVE_ADMISSION` abarca 20 ráfagas de cuatro peticiones HTTP y 20 escrituras síncronas. La carga usa sockets Unix, un único bucle NIO y dos conexiones del servidor. El [medidor](../../server/recovery/mixed_load.py) conserva el desglose de respuestas correctas entre sesión, estado aceptado, estado preparado y cancelación de una baja ya aceptada. Un éxito de la última operación confirma que sigue aceptada.

| Campo de `diagnostics` | Interpretación |
| --- | --- |
| `server` | Operación, motivo de Vapor y decisión del proxy. Por ejemplo, `cancel.queue.local` indica que la cola ya estaba ocupada y solo se rechazó esa petición. `cancel.occupied.local` indica que había una operación en curso y la cancelación no podía esperar. |
| `decisions` | `local` conserva la ruta, `closed` encuentra la ruta ya cerrada, `expired` indica vigencia agotada y `mismatch` una generación distinta. `unmarked` e `invalid` cubren la ausencia de señal de capacidad y una respuesta inválida. Solo `local` incrementa `local_503`. |
| `probes` | Sondeos fallidos. `mutation` indica una operación potencialmente modificadora en curso al empezar el sondeo. `overlap` indica que se admitió durante la comprobación. Se distinguen también cobertura ausente, confirmación pendiente, generación cambiada, otro sondeo activo, transporte y causa desconocida. |
| `withdrawals` y `proxy` | Número de cierres por causa inicial y peticiones rechazadas sin reenviar por operación y causa. Los dos tipos de consulta de estado comparten ruta y se agrupan sin inspeccionar el cuerpo. |
| `closed_ms`, `longest_ms`, `closed_end` | Tiempo total, mayor intervalo y estado de cierre al final de la ventana. Un segundo fallo no vuelve a iniciar el intervalo. Una muestra favorable aislada tampoco lo termina. |

El [contador](../../server/recovery/admission_diagnostics.py) utiliza tiempo monótono. Si caduca la autorización, el intervalo empieza en el vencimiento. Se cierra con la segunda comprobación favorable de la misma generación o se recorta al final de la medición si la ruta sigue cerrada. La ventana incluye la finalización del último sondeo. Las duraciones de detección y reapertura de los fallos provocados mantienen sus métricas separadas.

El [validador](../../server/recovery/mixed_reports.py) exige que cuadren las 80 peticiones, los totales por operación y capa, las decisiones, los sondeos y los tiempos. Solo admite etiquetas acotadas y datos agregados. Las [pruebas negativas](../../server/recovery/test_admission_diagnostics.py) cubren, entre otros casos, cambios de generación, muestras tardías, causas desconocidas, datos privados y conteos imposibles. No se fija una cuota de éxitos ni se exige que haya cierres durante las ráfagas.

## Reproducción

Desde `server/`, con el [entorno de recuperación](../../server/recovery/README.md#repetir-el-ensayo) preparado y sin privilegios, ejecutar lo siguiente.

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py selective-admission
```

La [CI](../setup/ci.md#refusal-and-withdrawal-diagnostics--54-bf) mantiene un único paso de siete minutos para #54-BE y #54-BF. En la #54-BF se exigían 72 marcas ordenadas y dos informes. La [#54-BG](issue-54-fair-admission.md) amplía ese paso a 82 marcas y cuatro informes.

## Mediciones locales

En cada fila se desconecta el registro indicado fuera de las ráfagas. Las duraciones se expresan en milisegundos. La suma de los dos tipos de rechazo y las respuestas correctas debe ser 80.

| PostgreSQL | Registro | HTTP 200 | 503 proxy | 503 Vapor | Ventana | Cierres | Total cerrado | Mayor cierre |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 18.6 | Testigo | 57 | 4 | 19 | 1754,07 | 1 | 125,97 | 125,97 |
| 18.6 | Comprobantes | 51 | 12 | 17 | 1751,24 | 3 | 382,80 | 132,20 |
| 18.7 | Testigo | 54 | 8 | 18 | 1677,27 | 2 | 228,93 | 115,51 |
| 18.7 | Comprobantes | 54 | 8 | 18 | 1672,93 | 2 | 229,89 | 116,23 |

| PostgreSQL | Registro | Sesión atendida / 20 | Estado atendido / 40 | Cancelación atendida / 20 | Cancelación con plaza ocupada | Cancelación con cola llena | Cancelación rechazada por el proxy |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 18.6 | Testigo | 19 | 30 | 8 | 4 | 7 | 1 |
| 18.6 | Comprobantes | 17 | 28 | 6 | 7 | 4 | 3 |
| 18.7 | Testigo | 18 | 28 | 8 | 5 | 5 | 2 |
| 18.7 | Comprobantes | 18 | 30 | 6 | 3 | 9 | 2 |

En las dos versiones se atendieron 108 de 160 peticiones (67,5 %). En cada una, 36 rechazos fueron locales de Vapor y 16 del proxy. Se atendieron 36 de 40 consultas de sesión, 58 de 80 consultas de estado y 14 de 40 solicitudes de cancelación sobre una baja ya aceptada. De las 26 cancelaciones rechazadas en cada versión, 22 encontraron la plaza ocupada o la cola llena y cuatro llegaron durante una retirada.

- En 18.6, dos cierres se debieron a operaciones en curso al empezar el sondeo y dos a operaciones admitidas durante la comprobación. La ruta estuvo cerrada 508,77 ms en las dos ventanas combinadas.
- En 18.7, los cuatro cierres coincidieron con operaciones en curso al empezar el sondeo. El tiempo acumulado fue de 458,82 ms.
- Todas las ventanas terminaron con la ruta abierta. En las ráfagas no hubo rechazos de Vapor sin clasificar. El control de respuesta tardía se verificó por separado en los cuatro escenarios.

En esta carga, la cancelación es la única petición HTTP que el filtro trata como potencialmente modificadora. Las escrituras síncronas de fondo se hacen mediante otra conexión. La distribución observada justifica evaluar el acceso a la plaza de las operaciones que modifican datos antes de aumentar la capacidad. Conviene ensayar también cancelaciones de bajas preparadas que sí puedan cambiar de estado. Estas muestras locales no permiten establecer objetivos para usuarios reales ni atribuir las diferencias a la versión de PostgreSQL.

## Validación

PostgreSQL 18.6 y 18.7 superaron cada uno las 72 comprobaciones, dos informes y 12 restauraciones físicas. Pasaron 549 pruebas Python sin omisiones en el árbol de trabajo y en la copia preparada con las revisiones fijadas de las #65 y #66. En 18.6 también pasaron las regresiones de admisión acotada (66), disponibilidad (64) y carga mixta (128).

La suite local de Swift informó de 229 pruebas en 14 suites y 18 omisiones condicionales. Persiste la advertencia conocida de [JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571). Pasaron los validadores de contrato, diseño y reparto de ensayos, además de `actionlint`, sintaxis Bash y `git diff --check`. Queda pendiente ejecutar la CI remota al publicar la rama. El ensayo no modifica el servidor distribuible, los clientes ni el alojamiento.
