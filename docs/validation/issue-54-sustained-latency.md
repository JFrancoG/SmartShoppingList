# Smart List · Latencia sostenida y cancelaciones bajo presión · #54-BO

31 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#128](https://github.com/JFrancoG/SmartShoppingList/pull/128) en `2b45379`. Laboratorio local independiente de la [#58](https://github.com/JFrancoG/SmartShoppingList/issues/58).

## Preguntas del ensayo

En la [#54-BN](issue-54-host-latency.md), con 10 ms de retardo añadido, cada estrategia atendió seis de 24 peticiones de cancelación bajo presión. La fase de recuperación de un segundo impedía comprobar el límite de dos segundos. Para distinguir disponibilidad y efecto sobre la baja se separan dos pruebas.

1. ¿Cuántas peticiones de cancelación se atienden al sostener la presión durante 20 segundos? Se conserva la carga de la [#54-BM](issue-54-crossed-rearm.md). Son llamadas autenticadas con el comprobante de una baja ya aceptada. Un HTTP 200 debe conservar el estado `accepted`. Contar esa respuesta como una baja anulada sería incorrecto.
2. ¿Se puede cancelar de verdad una baja todavía preparada con una operación privada en curso o una lectura en espera? El control usa otra preparación en cada caso. Exige la transición a `cancelled`, la repetición idempotente y el rechazo de una aceptación tardía.

## Carga sostenida

**Mantener el sondeo periódico de referencia y aplazar la elección de política.** Con retardo, la reapertura rápida cumplió el objetivo de estado en punta en ocho de ocho ventanas. En presión, el generador dejó sin enviar 1.192 de las 1.920 cancelaciones programadas. Para comparar la capacidad de los servidores hay que separar el tiempo en cola del cliente y asegurar una tasa de envío comparable.

En las [32 ventanas del ensayo](issue-54-sustained-latency.csv) se programaron 140.800 peticiones. Las siguientes cifras agrupan ocho ventanas por fila y mantienen separadas las llegadas sin enviar de los rechazos HTTP.

| Retardo añadido | Sondeo | Estado en punta | Cancelaciones programadas | Sin enviar | Enviadas | 503 del proxy | 503 de Vapor | Atendidas | Sondeos |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 ms | Periódico | 891/960 | 960 | 0 | 960 | 0 | 352 | 608 | 10.437 |
| 0 ms | Rápido | 960/960 | 960 | 0 | 960 | 0 | 362 | 598 | 10.662 |
| 10 ms | Periódico | 733/960 | 960 | 597 | 363 | 143 | 143 | 77 | 9.078 |
| 10 ms | Rápido | 960/960 | 960 | 595 | 365 | 120 | 154 | 91 | 9.977 |

**Efecto de la política.** Sin retardo, FIFO atendió las 960 cancelaciones de presión enviadas en las dos estrategias y la admisión selectiva atendió 246 de 960. Con retardo, la admisión selectiva recibió 297 de las 960 previstas. Vapor rechazó las 297 por cola ocupada. Con FIFO llegaron 431 de las 960 previstas al proxy. Este rechazó 263 y Vapor atendió las 168 restantes. De los 263 rechazos, 240 coincidieron con una mutación o un solapamiento de sondeo, 17 interrumpieron una espera por esas causas y seis encontraron la plaza ocupada.

**Orden y coste.** Con retardo, en el primer par se atendieron 39/179 cancelaciones enviadas con sondeo periódico y 47/184 con rápido. En el orden inverso fueron 44/181 con rápido y 38/184 con periódico. La variante rápida hizo 899 sondeos más (+9,9 %). El p99 de estado en punta con esa variante estuvo entre 30,25 y 31,39 ms. La mejora observada en esa operación no se puede extrapolar a las bajas. El p95 de las transacciones síncronas bajo carga pasó de 0,97–1,09 ms en el control a 14,94–15,35 ms con retardo.

**Generador y recuperación.** Sin retardo se enviaron todas las peticiones. Con retardo quedaron sin enviar 14.424 de 70.400 entre todas las operaciones, 14.420 bajo presión y cuatro en la fase posterior. La primera cancelación atendida tras la presión llegó en menos de 1.688 ms en las 16 ventanas con retardo. Las seis operaciones volvieron a tener éxito dentro de dos segundos en 12 de esas ventanas. En las otras cuatro, todas con FIFO, la primera respuesta correcta de sesión llegó entre 2.168 y 2.170 ms. Tres casos fueron periódicos y uno rápido. Ninguna ventana terminó con la ruta cerrada.

## Control de bajas preparadas

**Las [16 bajas preparadas](issue-54-prepared-cancel.csv) terminaron canceladas.** En todos los casos, repetir la cancelación devolvió el mismo estado, la aceptación tardía recibió HTTP 409 y las dos sesiones del usuario siguieron operativas.

| Retardo añadido | Política | Primer intento | Reintentos | Tiempo hasta confirmar la cancelación |
| --- | --- | --- | ---: | ---: |
| 0 ms | Selectiva | 4 respuestas 503 | 4 | 1.058,11–1.073,09 ms |
| 0 ms | FIFO | 4 respuestas 200 | 0 | 13,08–18,03 ms |
| 10 ms | Selectiva | 4 respuestas 503 | 4 | 1.099,98–1.129,20 ms |
| 10 ms | FIFO | 4 respuestas 200 | 0 | 39,94–59,77 ms |

Los intervalos muestran el mínimo y el máximo observados, con cuatro casos por fila. FIFO permitió esperar a que terminara la lectura en estas secuencias controladas. Durante la carga sostenida también hubo retiradas de tráfico que impidieron llegar a esa cola.

Cada combinación de retardo, registro y política se prueba dos veces. Una lectura de estado queda bloqueada con un `FOR UPDATE` real sobre la baja ya aceptada. En `occupied` se solicita la cancelación de la otra baja mientras esa lectura sigue activa. En `queued` se exige además otra lectura en espera, acreditada por una señal nueva de Vapor o por la cola del proxy. Se comprueba que la petición de sesión sigue disponible y que el desafío de la baja preparada permanece intacto durante la contención.

- Con admisión selectiva se exige un 503 por ocupación o por cola, según el caso. Se comprueban `Retry-After: 1` y la integridad del desafío. El cliente espera al menos un segundo y vuelve a comprobar la cobertura antes de reintentar la misma cancelación.
- Con FIFO se comprueba que la cancelación está en cola, no responde antes de liberar la lectura y se reanuda una sola vez. En ambos casos el cliente debe recibir el estado `cancelled` del mismo comprobante.
- La [prueba HTTP](../../server/recovery/fair_admission.py) contrasta el estado con PostgreSQL. Exige una operación terminada sin usuario asociado, aceptación, concesión al trabajador ni desafío. Repite la cancelación, exige un 409 al intentar aceptar la solicitud antigua y comprueba las dos sesiones. Una preparación nueva del mismo usuario no puede reactivar la anterior.

En el informe de control, `first_ms` mide desde el envío hasta la primera respuesta. `retry_after_ms` mide el intervalo observado entre la negativa y el inicio del reintento, incluida la comprobación de cobertura. `cancelled_ms` incluye la espera y termina cuando el cliente verifica la confirmación. Los casos con la lectura retenida comprueban el comportamiento en esa secuencia concreta. No estiman una tasa de éxito de cancelaciones reales en producción.

## Diseño y límites

El escritor promovido y los dos registros son procesos PostgreSQL 18 independientes en el mismo equipo. Se retrasa una suscripción lógica por laboratorio, con 0 o 5 ms por sentido. El control de 0 ms conserva el intermediario. Se mantienen los dos registros obligatorios, la comprobación de avance en ambos y el cierre de tráfico si se pierde cobertura. Las distribuciones de calibración se repiten en las dos políticas de cada laboratorio. Cada ventana tiene su propia distribución de 220 transacciones síncronas bajo carga.

Por cada perfil se ejecutan cuatro series consecutivas en orden periódico, rápido, rápido, periódico. Cada serie prueba testigo con admisión selectiva y FIFO, después comprobantes con FIFO y selectiva. Son cuatro ventanas por serie. Cada ventana ofrece 4.400 peticiones, a 20, 60, 120 y 20 peticiones por segundo durante 20 segundos por fase. Se comparan ventanas con el mismo registro, política, retardo y orden. Se ejecuta primero el control de 0 ms completo y luego el perfil de 10 ms. El orden de los retardos y la carga del equipo pueden influir en las diferencias.

- **Estado en punta.** Se usa el [objetivo provisional](issue-54-service-objectives.md) por ventana de 120 consultas. Requiere al menos 100 éxitos, un 99 % de respuestas correctas, p95 de hasta 500 ms y p99 de hasta 1.000 ms.
- **Cancelación bajo presión.** Las 120 llegadas programadas por ventana se reparten entre respuestas válidas, 503 del proxy, 503 de Vapor y llegadas perdidas. Los ocho ejecutores del cliente comparten todas las operaciones. Una petición que lleva al menos un segundo esperando su turno se descarta antes de llamar por HTTP. La latencia de las enviadas incluye la espera en el cliente. Se conservan las [causas](issue-54-service-diagnostics.md). Los percentiles de respuesta usan solo éxitos y quedan vacíos cuando faltan. La presión caracteriza la saturación y carece de un objetivo de aprobación propio.
- **Recuperación.** Se cuenta desde el final de la presión hasta la primera respuesta correcta de cada operación ofrecida en la fase siguiente. Incluye la espera hasta la llegada, la cola y la respuesta. Un valor ausente queda vacío y no cumple el límite. Se distingue la primera cancelación atendida de la recuperación de las seis operaciones. La reapertura forzada al salir de la ventana queda fuera de ambas mediciones.

Las columnas `stress_cancel_*` permiten conciliar las cancelaciones. `offered` equivale a `missed` más `sent`. De las enviadas, `proxy` se deniegan en la entrada y `forwarded` se pasan a Vapor. Estas últimas se reparten entre `vapor` y `ok`. En recuperación, `recovery_missing` enumera las operaciones sin respuesta correcta y `recovery_late` las que superaron dos segundos hasta el primer éxito. El límite se comprueba sin redondear.

## Reproducción

Preparar el [laboratorio](../../server/recovery/README.md#repetir-el-ensayo). Ejecutar desde `server/` en serie. Los dos bloques pueden repetirse por separado. Los informes solo contienen agregados y marcadores. Conservarlos en un directorio temporal privado y evitar otros ensayos de carga simultáneos.

```bash
set -eu
out=$(mktemp -d)
for ms in 0 10; do
  for leg in 1 2 3 4; do
    python3 recovery/ci_rehearsals.py selective-admission --leg "$leg" --link-ms "$ms" > "$out/run-$ms-$leg.log"
  done
done
cat "$out/run-0-"[1234].log "$out/run-10-"[1234].log | python3 recovery/cancel_pressure.py > "$out/sustained.csv"
```

El control de bajas preparadas se ejecuta tras las ventanas breves de cada laboratorio y antes de restaurar la ruta directa de replicación. Sus peticiones y tiempos quedan fuera de las series sostenidas.

```bash
set -eu
out=$(mktemp -d)
for ms in 0 10; do
  python3 recovery/ci_rehearsals.py selective-admission --link-ms "$ms" --prepared-cancel > "$out/prepared-$ms.log"
done
cat "$out/prepared-0.log" "$out/prepared-10.log" | python3 recovery/cancel_pressure.py --prepared > "$out/prepared.csv"
```

El [exportador](../../server/recovery/cancel_pressure.py) comprueba las 86 marcas ordenadas de cada ejecución, los registros, el retardo, las políticas, la carga, las calibraciones y el orden de las series antes de escribir la cabecera. Un fallo obliga a descartar el bloque incompleto. Mantener el ensayo largo y los casos de contención fuera de la CI ordinaria.

## Siguiente comprobación

Antes de elegir política, medir por separado la espera en el cliente y la duración HTTP. Repetir con capacidad suficiente en el generador para sostener las llegadas programadas, comprobar cuándo se supera el límite de recuperación de sesión y conservar los controles de cancelación efectiva. La medición entre máquinas autorizadas de la [#54-BN](issue-54-host-latency.md) sigue pendiente. Los retardos locales no representan una red ni un proveedor concretos.

## Validación

- Las ocho series sostenidas se ejecutaron con el generador de la #128 para mantener la carga comparable. Pasaron 86 marcas y ocho informes por serie. Se cotejaron las 32 ventanas y los agregados de las 7.040 transacciones medidas con los informes de referencia. Se verificó el desglose de las 3.840 cancelaciones programadas bajo presión frente a los informes originales.
- Los dos controles complementarios pasaron las 86 marcas y 20 informes cada uno, incluidos ocho casos de cancelación efectiva por perfil. Se ejecutaron con PostgreSQL 18.6, Vapor de pruebas y datos sintéticos. Se excluyó un arranque previo que falló por falta de una dependencia antes de iniciar la carga.
- Ambos CSV se reprodujeron byte a byte a partir de los mismos informes. Pasaron 680 pruebas Python en el árbol de trabajo y en la copia preparada con las revisiones fijadas de #65 y #66. Las [17 pruebas nuevas](../../server/recovery/test_cancel_pressure.py) cubren la conciliación de llegadas, los dos órdenes, los controles de cancelación y el rechazo de evidencia parcial. También pasaron contrato, diseño, reparto de 21 y 29 ensayos, `actionlint`, sintaxis Bash y `git diff --check`.
- La compilación de pruebas Swift terminó con el [aviso conocido de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571). Se ejecutaron las pruebas Swift específicas del laboratorio. La suite general Swift y la CI remota quedan fuera de esta validación. Sin cambios en Railway ni contratación.
