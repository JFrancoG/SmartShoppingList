# Recuperación de la disponibilidad tras operaciones concurrentes · #54-BJ

30 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#123](https://github.com/JFrancoG/SmartShoppingList/pull/123) en `607addb`.

En la [#54-BI](issue-54-service-diagnostics.md) el proxy rechazó 33 consultas de estado en punta cuando una operación coincidió con la comprobación de disponibilidad. La pregunta es cuánto tiempo de cierre se puede evitar después de que termine esa operación y qué coste tiene comprobar la cobertura antes de la siguiente pausa de 50 ms.

## Resultado

**Las consultas de estado en punta pasaron de 327/360 a 360/360.** En esta medición la variante rápida evitó los 33 rechazos de la referencia en esa fase. Las cuatro ventanas rápidas registraron 90/90, aún por debajo de los cien éxitos por ventana que exige la [#54-BH](issue-54-service-objectives.md) para clasificar el resultado como suficiente. Las cuatro se etiquetan `small`. El objetivo provisional del 99 % queda pendiente de una muestra más amplia.

| Medición sostenida | Periódica | Rápida |
| --- | ---: | ---: |
| Éxitos sobre 13.200 peticiones | 12.899 | 12.930 |
| HTTP 503 en carga normal / punta / presión / vuelta a normal | 0 / 33 / 268 / 0 | 0 / 0 / 270 / 0 |
| Llegadas perdidas antes del envío | 0 | 0 |
| Cierres completos / con respuesta de operación asociada | 126 / 126 | 101 / 100 |
| Sondeos totales / adelantados | 4.094 / 0 | 4.055 / 200 |
| Consultas SQL mínimas de disponibilidad | 12.036 | 11.994 |
| Tiempo acumulado de sondeo | 19,43 s | 20,18 s |

Los 200 sondeos adelantados se repartieron entre 100 cierres. Adelantar un sondeo desplaza el inicio de la siguiente espera periódica. El total bajó en 39 y la cota inferior de consultas bajó en 42. El tiempo acumulado de sondeo aumentó 0,75 s (3,9 %). El coste en CPU y el volumen de tráfico entre máquinas quedan por medir.

| Laboratorio y admisión | Estado en punta, periódica → rápida | p95 tras la respuesta, periódica → rápida | p95 del cierre completo, periódica → rápida |
| --- | ---: | ---: | ---: |
| Testigo, selectiva | 80 → 90 | 117,21 → 8,76 ms | 119,89 → 123,48 ms |
| Testigo, FIFO | 84 → 90 | 121,36 → 9,22 ms | 123,96 → 14,10 ms |
| Comprobantes, FIFO | 83 → 90 | 123,42 → 9,04 ms | 126,97 → 13,92 ms |
| Comprobantes, selectiva | 80 → 90 | 115,45 → 8,81 ms | 120,57 → 15,68 ms |

**Hay un cierre sin respuesta asociada en la primera fila rápida.** Los 18 cierres cuentan para el p95 completo, que con esa muestra coincide con el máximo. Solo 17 permiten calcular el tiempo desde la respuesta. Los agregados no permiten atribuir el cierre largo a una petición concreta. La referencia registró exactamente un sondeo fallido por cierre en las cuatro ventanas.

**Bajo presión persiste la saturación.** Las consultas de estado con éxito aumentaron de 573 a 582 sobre 720. Las solicitudes de cancelación atendidas bajaron de 239 a 228 sobre 360. FIFO atendió las 180 que recibió con cada estrategia. Las diferencias de cancelación se concentraron en la admisión selectiva. Son solicitudes sobre bajas ya aceptadas, sin reversión del estado. Tras volver a carga normal, todas las operaciones tuvieron su primer éxito en menos de 670 ms en las ocho ventanas.

**Siguiente comprobación propuesta.** Repetir con ventanas que superen cien consultas de estado por serie, invertir también el orden de las estrategias sostenidas y distinguir cierres sin aviso, aviso tardío y respuesta rechazada. Medir la latencia entre procesos antes de decidir si compensa adelantar sondeos. Mantener la referencia periódica para comparar.

## Qué cambia en el laboratorio

El [supervisor](../../server/recovery/fast_rearm.py) usa una sola secuencia de peticiones HTTP a `/ready`. La referencia periódica espera 50 ms entre sondeos. En la variante rápida, cuando el primer cierre se debe a una operación activa (`mutation`) o admitida durante el sondeo (`overlap`), la respuesta 2xx de una petición de baja o cancelación puede despertar al supervisor. Si llegó mientras seguía en curso el sondeo que falló, se aprovecha ese aviso. Un aviso anterior al inicio del sondeo se descarta. Si la operación sigue en curso durante varios sondeos se conserva una sola espera, que se anula si falla la cobertura.

La señal solo adelanta comprobaciones. Se permite una primera consulta y, si ofrece una muestra válida, una segunda inmediata. Se mantienen los requisitos del [proxy](../../server/recovery/readiness_proxy.py) para abrir la ruta, incluidas dos observaciones recientes de la misma generación. Una respuesta fallida, un cambio de generación o una retirada concurrente impiden aprovechar una muestra anterior. La comprobación periódica sigue funcionando sin avisos. Nunca se reenvía la petición original para recuperar la disponibilidad.

La señal se refiere a la respuesta observada por el proxy. Una solicitud de cancelación sobre una baja ya aceptada conserva el estado de la baja. La medición carece de una marca interna de fin de transacción. Las compras siguen utilizando el acceso directo a Vapor. El cambio se limita al laboratorio privado.

## Comprobación ante pérdida de cobertura

En cada laboratorio, [el coordinador](../../server/recovery/fair_admission.py) bloquea en PostgreSQL la fila de una baja aceptada, envía una cancelación válida y comprueba que la petición espera al bloqueo. Un sondeo durante la espera retira el tráfico. El siguiente comprueba que la operación continúa en curso. Al liberar la fila, la cancelación devuelve el estado aceptado y despierta al supervisor.

1. Ejecutar el primer sondeo de recuperación y exigir que siga cerrada la ruta. Verificar los rechazos de sesión, estado, cancelación y envío sin reenvíos a Vapor.
2. Desconectar el testigo en un laboratorio y el registro de comprobantes en el otro. El segundo sondeo debe fallar por cobertura y descartar la muestra previa. El trabajador tampoco puede adquirir la baja.
3. Reconectar el registro. Rechazar al emisor sin verificar, validar los dos registros y exigir dos observaciones de la generación nueva. Comprobar el estado y la sesión antes de dar por recuperado el servicio.

Se avanza el mismo supervisor paso a paso para situar el fallo entre los sondeos. Estas interrupciones quedan fuera de las mediciones de carga y de sus percentiles.

## Medición y límites

Se repite la [mezcla de la #54-BH](issue-54-service-objectives.md#diseño) para cada estrategia. Por variante se ofrecen 13.200 peticiones y se ejecutan 660 escrituras síncronas de fondo. Cada una de las cuatro ventanas cubre cuatro fases de 15 segundos a 20, 60, 120 y 20 peticiones por segundo. En el laboratorio del testigo se prueba primero la admisión selectiva y en el de comprobantes se empieza por FIFO. Ambos registros están disponibles durante la carga.

El [CSV comparativo](issue-54-fast-rearm.csv) contiene una fila por laboratorio, política y estrategia. Los recuentos se suman por estrategia. Se comparan los percentiles de cada ventana por separado.

| Medida | Interpretación |
| --- | --- |
| `closure` | Desde que el proxy retira la ruta hasta que vuelve a abrirla. Se cuentan solo cierres completos. Un cierre pendiente al final lleva `closed_end=1`. |
| `after` | Desde la respuesta satisfactoria de la operación hasta la reapertura, para los cierres con aviso observado. Puede incluir el final de un sondeo solapado. Si falta la respuesta se omite la muestra. |
| `checks`, `accelerated`, `ready` | Sondeos totales, adelantados y con respuesta favorable. Los adelantados forman parte del total. Se cuenta cada muestra favorable aunque aún falte otra para abrir. |
| `sql_min`, `probe_ms` | Cota inferior según el [filtro de Vapor](../../server/Tests/SmartShoppingListServerTests/DeletionPromotionHTTP.swift). Se cuentan tres consultas para una respuesta favorable, un solapamiento o un cambio de generación, dos para una confirmación pendiente y una para cobertura ausente. Con una operación activa se responde antes de consultar. Se desconoce el coste de los fallos de transporte. El tiempo acumulado de sondeo incluye HTTP y esperas. |
| `*_503`, `*_missed`, `*_misses` | Rechazos HTTP, llegadas perdidas antes del envío y operaciones que incumplen objetivos. En presión solo se observa la carga. |
| `recovery_all_ms` | Tiempo desde el regreso a carga normal hasta que cada una de las seis operaciones ha tenido al menos un éxito. Se deja vacío si falta alguno. |

Las mediciones sostenidas de referencia y de la variante rápida se ejecutan en serie para conservar el plazo de 240 segundos por servidor promovido. Se usan cuentas sintéticas, sockets locales y un único equipo. Los resultados dependen de la coincidencia entre las llegadas y los sondeos. La muestra breve valida el circuito. La serie sostenida permite comparar los dos comportamientos bajo esta carga concreta.

## Reproducción

Desde `server/` con el [entorno de recuperación](../../server/recovery/README.md#repetir-el-ensayo) preparado, ejecutar

```bash
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py selective-admission
python3 recovery/ci_rehearsals.py selective-admission --sustained > periodic.log
python3 recovery/ci_rehearsals.py selective-admission --sustained --fast-rearm > fast.log
cat periodic.log fast.log | python3 recovery/rearm_comparison.py > comparison.csv
python3 recovery/service_objectives.py < periodic.log > periodic.csv
python3 recovery/service_objectives.py --fast-rearm < fast.log > fast.csv
```

El [exportador](../../server/recovery/rearm_comparison.py) exige las dos series sostenidas completas. Los dos últimos comandos permiten auditar las 96 filas por estrategia y sus motivos de rechazo. El paso breve de CI alterna el orden de las estrategias entre laboratorios y mantiene el límite de siete minutos.

## Validación local

- La comparación breve pasó con 1.760 peticiones, 86 marcas ordenadas y doce informes. Comprobó la retirada ante la pérdida de cada registro entre el primer sondeo favorable y la comprobación de confirmación, incluso tras dos sondeos consecutivos ocupados antes del primer éxito.
- Cada serie sostenida pasó con 86 marcas, ocho informes y doce restauraciones aisladas. Se volvieron a validar las salidas y las 192 filas por operación frente al [CSV comparativo](issue-54-fast-rearm.csv). El control de operación prolongada se reforzó durante la referencia periódica. Sus 126 cierres medidos tuvieron una respuesta asociada y ninguno abarcó dos sondeos fallidos. La muestra breve final y la serie rápida incluyen el control reforzado.
- Pasaron 605 pruebas Python sin omisiones en el árbol de trabajo y en la copia preparada con los ensayos fijados de las PR #65 y #66. Los [17 controles específicos](../../server/recovery/test_fast_rearm.py) incluyen pérdida de respuesta, operación prolongada, solapamiento, sustitución de generación, retirada concurrente y exportación incompleta.
- Se usó PostgreSQL 18.6 compilado con el archivo y la suma de CI. La compilación de pruebas Swift terminó con el aviso conocido de [JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571). Se ejecutaron los ensayos de recuperación correspondientes. La suite general Swift y la CI remota quedan fuera de esta validación.
- Pasaron contrato, diseño, reparto de 21 y 29 ensayos, `actionlint`, sintaxis Bash y `git diff --check`. Sin cambios en producción ni en la política del servidor desplegado.
