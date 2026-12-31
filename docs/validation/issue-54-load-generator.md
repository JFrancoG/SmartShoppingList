# Smart List · Capacidad del generador y latencia HTTP · #54-BP

31 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#129](https://github.com/JFrancoG/SmartShoppingList/pull/129) en `f7624b0`. Laboratorio local independiente de la [#58](https://github.com/JFrancoG/SmartShoppingList/issues/58).

## Pregunta y alcance

En la [#54-BO](issue-54-sustained-latency.md), el cliente dejó sin enviar 1.192 de las 1.920 cancelaciones bajo presión con 10 ms de retardo añadido. Sin retardo envió todas las peticiones. Repetimos el perfil de 10 ms con dos generadores instrumentados para comprobar qué parte de la espera se produce antes del envío y cuántas llamadas llegan a la ruta de bajas.

Las cancelaciones usan el comprobante de una baja ya aceptada. Un HTTP 200 debe conservar `accepted`. La prueba de transición de `prepared` a `cancelled` se mantiene en los [controles independientes](issue-54-sustained-latency.md#control-de-bajas-preparadas).

## Resultados con 10 ms de retardo añadido

**Usar la reserva por operación para estudiar las bajas bajo presión.** Se enviaron las 1.920 cancelaciones programadas y se redujeron un 48,7 % los descartes del conjunto de la carga. Queda una limitación en las lecturas de compra. Conservar el sondeo periódico de referencia y posponer la elección de política para el alojamiento.

| Generador | Programadas | Sin enviar | Enviadas | HTTP 503 del proxy | HTTP 503 de Vapor | Correctas | Ventanas con las seis operaciones recuperadas en 2 s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Compartido | 70.400 | 13.626 | 56.774 | 1.374 | 476 | 54.924 | 10/16 |
| Reservado | 70.400 | 6.996 | 63.404 | 3.385 | 1.418 | 58.601 | 16/16 |

El generador reservado envió 6.630 peticiones adicionales. El saldo fue de 3.677 respuestas correctas y 2.953 rechazos adicionales. Todos sus descartes fueron lecturas de compra bajo presión. En el compartido se descartaron peticiones de las seis operaciones bajo presión y una lectura durante la recuperación.

**Cancelaciones bajo presión.** Cada fila cubre ocho ventanas y 960 llegadas previstas. El resultado correcto verifica que la baja permanece aceptada.

| Generador | Admisión | Sin enviar | Enviadas | 503 del proxy | 503 de Vapor | HTTP 200 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Compartido | Selectiva | 648 | 312 | 0 | 312 | 0 |
| Compartido | FIFO | 513 | 447 | 268 | 0 | 179 |
| Reservado | Selectiva | 0 | 960 | 115 | 765 | 80 |
| Reservado | FIFO | 0 | 960 | 656 | 0 | 304 |

**Dónde se acumula el tiempo.** Rangos de p95 por ventana de las respuestas correctas en presión, en ms. Se muestran únicamente las ventanas con algún éxito en la operación correspondiente. En particular, el compartido solo obtuvo cancelaciones correctas con FIFO.

| Operación | Generador | Ventanas con éxito | Espera previa | HTTP |
| --- | --- | ---: | ---: | ---: |
| Cancelación | Compartido | 8 | 997,20–999,89 | 255,90–301,97 |
| Cancelación | Reservado | 16 | 5,23–10,59 | 157,97–485,42 |
| Sesión | Compartido | 16 | 992,50–998,36 | 91,55–111,42 |
| Sesión | Reservado | 16 | 5,15–10,35 | 112,83–204,57 |
| Lectura | Compartido | 16 | 996,85–997,96 | 135,59–166,23 |
| Lectura | Reservado | 16 | 995,76–997,40 | 149,44–255,18 |

**Recuperación y límites.** Las seis ventanas tardías del compartido esperaron entre 2.163,93 y 2.169,50 ms por la primera sesión correcta. Con reserva, la primera sesión llegó como máximo a los 1.274,77 ms y la última de las seis operaciones a los 1.345,13 ms. Ninguna ventana terminó cerrada. Este criterio solo mide el primer éxito. Bajo presión, las respuestas correctas de sesión bajaron de 1.407 a 1.319 y las de estado de 1.671 a 1.436. En punta, el sondeo rápido cumplió el objetivo de estado en 7/8 ventanas con el compartido y 6/8 con reserva. El periódico lo incumplió en todas. Las diferencias de tráfico que realmente llega al servidor impiden atribuirle de forma aislada las variaciones de latencia.

### Comprobación adicional de las lecturas

Para comprobar si bastaba con ampliar el grupo más ocupado, se repitió la primera serie periódica con 16 lectores en una copia temporal del laboratorio. El único cambio fue pasar de 8 a 16 el valor de `read` en `RESERVED` de [load_generator.py](../../server/recovery/load_generator.py), con 32 trabajadores en total. Se ejecutó `selective-admission --leg 1 --link-ms 10 --generator reserved` después de completar las ocho series. Los informes de esta variante deben guardarse aparte porque conservan la etiqueta `reserved`.

| Lectores | Lecturas sin enviar en presión | p95 HTTP de lectura en presión | Cancelaciones atendidas en presión | Ventanas con sesión recuperada en 2 s |
| ---: | ---: | ---: | ---: | ---: |
| 8 | 1.908/6.720 | 166,46–171,63 ms | 85/480 | 4/4 |
| 16 | 1.712/6.720 | 284,14–322,25 ms | 41/480 | 2/4 |

Se mantienen ocho lectores. La comprobación de cuatro ventanas quedó fuera de los CSV de la comparación principal. Su orden fijo y la variación entre series limitan la interpretación. Antes de aumentar de nuevo la concurrencia, conviene medir dónde esperan las lecturas dentro del servicio y verificar el uso de las conexiones a PostgreSQL bajo la misma carga.

## Diseño

- `shared` usa una cola de ocho trabajadores HTTP para las seis operaciones. `reserved` usa seis colas y hasta 24 trabajadores. Reserva ocho para lectura de compra, cuatro para estado y tres para cada una de las otras cuatro operaciones. Conserva la concurrencia máxima de lectura y permite atender las dos consultas de estado de una ráfaga sin ocupar la plaza de cancelación. Se prueban juntos el aumento de capacidad y la separación de colas.
- El [plan de llegadas](../../server/recovery/service_objectives.py) es independiente de las respuestas. Cada ventana ofrece 4.400 peticiones en cuatro fases de 20 segundos a 20, 60, 120 y 20 peticiones/s. En presión coinciden cuatro llegadas por ráfaga. Se mantienen las 220 transacciones síncronas por ventana en un ejecutor aparte, los controles de integridad, los límites del servidor y el cierre ante pérdida de cobertura.
- Cada pareja usa el mismo sondeo, primero periódico, luego rápido dos veces y finalmente periódico. El orden de los generadores se invierte entre las parejas 1 y 2 y de nuevo entre la 3 y la 4. Cada serie prueba testigo con admisión selectiva y FIFO, después comprobantes con FIFO y selectiva. Se añaden 5 ms por sentido a una suscripción lógica por laboratorio.
- El escritor promovido y los dos registros usan PostgreSQL 18.6 en procesos locales independientes. Vapor se ejecuta en modo de pruebas con datos sintéticos y sockets Unix privados. Estas medidas dependen del equipo y del orden de ejecución. La [medición entre servidores](issue-54-host-latency.md) sigue pendiente.

## Cómo leer los tiempos

El [detalle por operación y fase](issue-54-load-generator-operations.csv) distingue respuestas correctas (`ok`), HTTP 503 (`refused`, con causa y capa) y descartes previos al envío (`missed`). Se cumple `offered = missed + sent` y `sent = ok + proxy_503 + vapor_503`. Las columnas de tiempo se expresan en milisegundos. Una celda vacía indica que falta la muestra o que el indicador no aplica.

| Medida | Intervalo del reloj monotónico |
| --- | --- |
| `queue` | Desde que se entrega la tarea al ejecutor hasta que empieza a trabajar. |
| `wait` | Desde la llegada programada hasta justo antes de llamar a HTTP. Incluye el retraso del planificador, la cola y la preparación del mensaje. |
| `http` | Desde la llamada HTTP, incluida la conexión, hasta leer el cuerpo completo. Incluye la espera del proxy cuando interviene. La decodificación JSON se hace después. |
| `total` | Desde la llegada programada hasta completar la lectura. Se suman espera y HTTP de cada petición antes de calcular percentiles. |
| `validated` | Desde la llegada programada hasta comprobar la respuesta correcta. Conserva los [objetivos originales](issue-54-service-objectives.md). |
| `expired` | Desde la llegada programada hasta descartar la tarea al alcanzar un segundo antes del envío. Se comprueba al empezar el trabajo y justo antes de llamar a HTTP. |
| `first_ms` | Desde el comienzo de la fase hasta el primer éxito validado. Incluye el tiempo hasta la primera llegada. En recuperación se aplica el límite de dos segundos antes de redondear. |

El [resumen por ventana](issue-54-load-generator.csv) conserva calibraciones, sondeos, rechazos, aperturas y recuperación. Los percentiles usan el rango superior entero dentro de cada grupo. Los tiempos se redondean al exportar. Los descartes cuentan en el denominador del objetivo y carecen de duración HTTP. La presión solo caracteriza la saturación.

## Reproducción

Preparar el [laboratorio](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/`, ejecutar las series en orden, sin otro ensayo de carga simultáneo. Conservar los informes temporales fuera del repositorio.

```bash
set -eu
out=$(mktemp -d)
for entry in 1-reserved 1-shared 2-shared 2-reserved 3-shared 3-reserved 4-reserved 4-shared; do
  python3 recovery/ci_rehearsals.py selective-admission --leg "${entry%%-*}" \
    --link-ms 10 --generator "${entry#*-}" > "$out/$entry.log"
  cat "$out/$entry.log" >> "$out/all.log"
done
python3 recovery/generator_report.py --link-ms 10 < "$out/all.log" > "$out/windows.csv"
python3 recovery/generator_report.py --link-ms 10 --operations < "$out/all.log" > "$out/operations.csv"
```

El [exportador](../../server/recovery/generator_report.py) exige las dos secuencias de marcas de cada serie, el orden completo, el retardo declarado, las calibraciones y la conciliación de tiempos y recuentos antes de escribir la cabecera. Para repetir el control sin retardo añadido, usar 0 en las tres opciones `--link-ms` y un directorio nuevo. Las ejecuciones sin `--generator` conservan la carga y el formato de la #54-BO. La CI ordinaria conserva el ensayo corto.

## Validación local

- Las ocho series pasaron las 86 comprobaciones y los ocho informes por ejecución. Se cotejaron 140.800 llegadas, 32 ventanas y 768 desgloses de operación y fase con los informes originales. Los dos CSV se reprodujeron byte a byte. La serie adicional de 16 lectores pasó las 86 comprobaciones por separado.
- El ensayo corto habitual pasó las 86 comprobaciones y los 12 informes con el formato anterior. Los dos controles complementarios con `--prepared-cancel` pasaron 86 comprobaciones y 20 informes cada uno. Las 16 bajas preparadas terminaron canceladas, ocho tras un 503 y un reintento con admisión selectiva y ocho al primer intento con FIFO. Se verificaron la repetición idempotente, el 409 de aceptación tardía y la continuidad de ambas sesiones.
- Pasaron 698 pruebas Python en el árbol de trabajo y otras tantas en la copia preparada con las revisiones fijadas de #65 y #66. Las [18 pruebas nuevas](../../server/recovery/test_load_generator.py) cubren aislamiento, caducidad, límites del reloj, conciliación y rechazo de informes incompletos. También pasaron contrato, diseño, reparto de 21 y 29 ensayos, `actionlint`, sintaxis Bash y `git diff --check`.
- La compilación de pruebas Swift terminó con el [aviso conocido de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571). Se ejecutaron las pruebas Swift específicas del laboratorio. Quedan fuera la suite Swift general, la CI remota y la validación en infraestructura externa. Sin cambios en Railway ni contratación.
