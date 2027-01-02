# Smart List · Recuperación con órdenes de llegada desfavorables · #54-BV

2 de enero de 2027 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#135](https://github.com/JFrancoG/SmartShoppingList/pull/135) en `57d7737`. Ensayo local independiente de la [#58](https://github.com/JFrancoG/SmartShoppingList/issues/58).

## Resultado y decisión

**El primer incumplimiento apareció al 64,3 % (9/14) y el deterioro se repitió en ambos extremos al 71,4 % (10/14).** Hasta el 57,1 % (8/14) cumplieron las 200 ventanas medidas, con un p99 máximo de 45,9 ms en recuperación. Ningún nivel alcanzó una mayoría estricta de fallos con el mismo orden, ni en conjunto ni al separar las políticas. La muestra permite situar el primer fallo observado entre 8/14 y 9/14. No permite fijar un umbral sostenido ni un límite seguro de producción.

Las columnas de órdenes indican **ventanas con p99 de lectura superior a 500 ms / ventanas medidas**. Principio y final indican dónde se agrupan las lecturas destinadas a otros grupos. La última columna reúne los tres órdenes.

| Lecturas del grupo de escritura | Concentración | Referencia | Principio | Final | Mayor p99 de recuperación |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0/14 | 0,0 % | 0/8 | — | — | 42,3 ms |
| 1/14 | 7,1 % | 0/8 | 0/8 | 0/8 | 44,9 ms |
| 2/14 | 14,3 % | 0/8 | 0/8 | 0/8 | 40,6 ms |
| 3/14 | 21,4 % | 0/8 | 0/8 | 0/8 | 45,9 ms |
| 4/14 | 28,6 % | 0/8 | 0/8 | 0/8 | 40,1 ms |
| 5/14 | 35,7 % | 0/8 | 0/8 | 0/8 | 43,9 ms |
| 6/14 | 42,9 % | 0/8 | 0/8 | 0/8 | 39,8 ms |
| 7/14 | 50,0 % | 0/8 | 0/8 | 0/8 | 44,2 ms |
| 8/14 | 57,1 % | 0/8 | 0/8 | 0/8 | 42,5 ms |
| 9/14 | 64,3 % | 0/8 | 0/8 | 1/8 | 822,6 ms |
| 10/14 | 71,4 % | 0/8 | 2/8 | 2/8 | 849,5 ms |
| 11/14 | 78,6 % | 1/8 | 1/8 | 4/8 | 859,5 ms |

### Qué pasó entre el 57,1 % y el 71,4 %

- **8/14.** Con el bloque al final, el cliente ya esperó más antes del envío en las ocho ventanas de presión emparejadas con la referencia. La espera media pasó de 5,4 a 60,0 ms y el tiempo HTTP medio de 43,3 a 87,5 ms. Todas las lecturas se enviaron y la recuperación cumplió el objetivo.
- **9/14.** Una ventana al final alcanzó 822,6 ms con admisión selectiva, sondeo periódico y retardo en el testigo. Esa ventana concentró los 206 descartes de lectura de este nivel durante la presión. En recuperación, el p99 de espera antes del envío fue de unos 750 ms y el de HTTP de 94 ms. Las otras siete ventanas del mismo orden quedaron por debajo de 46 ms. El fallo aislado no se reprodujo al invertir la secuencia.
- **10/14.** En las ocho ventanas FIFO de los extremos el p99 fue mayor que en la referencia emparejada, cuyo máximo fue 42,2 ms. Con sondeo periódico el p99 quedó entre 187,5 y 287,6 ms. Con sondeo rápido superó el objetivo en los dos extremos y con ambos registros. Las ocho ventanas de admisión selectiva de los extremos cumplieron.

| 10/14 · p99 en recuperación | Referencia | Principio | Final |
| --- | ---: | ---: | ---: |
| FIFO · periódico · testigo | 39,8 ms | 187,5 ms | 287,6 ms |
| FIFO · periódico · comprobantes | 39,8 ms | 249,2 ms | 224,0 ms |
| FIFO · rápido · testigo | 41,5 ms | 849,5 ms | 539,8 ms |
| FIFO · rápido · comprobantes | 42,2 ms | 608,0 ms | 805,0 ms |

En las cuatro ventanas que fallaron al 71,4 %, el p99 del tiempo previo al envío estuvo entre 430 y 760 ms y el de HTTP entre 101 y 122 ms. La mayor demora medida apareció antes del envío. Los percentiles de cada tramo pueden corresponder a peticiones distintas y no se suman. Dos de estas ventanas fallaron incluso sin descartes del cliente durante la presión.

### Orden real, cancelaciones y repetición del 78,6 %

Vapor registró alguna inversión en 6.901 de 11.520 ráfagas comparables al 57,1 %, 3.861 de 11.485 al 64,3 % y 152 de 11.519 al 71,4 %. Con el bloque al final y 10/14, solo 163 lecturas llegaron antes de la repetición del lote del mismo ciclo frente a 1.407 en la referencia, sobre 13.440 intentos por orden. La diferencia se observa en la entrada al servidor. El ensayo no identifica la causa de cada espera.

La disponibilidad de las cancelaciones ya se resintió al 50 %. En presión, de 960 intentos por orden, recibieron 200 un total de 555 en la referencia, 373 con el bloque al principio y 377 al final. En el conjunto de los niveles hubo 16.727 respuestas 200, 6.423 rechazos 503 del proxy y 9.490 de Vapor en presión. Ninguna cancelación caducó en el cliente. Las 5.440 de recuperación recibieron 200 y las 272 ventanas obtuvieron una primera respuesta correcta de cada operación antes de dos segundos.

En la [#54-BU](issue-54-burst-order.md), al 78,6 % fallaron 0/8 referencias y 8/8 ventanas en cada extremo. Aquí fallaron 1/8, 1/8 y 4/8, respectivamente. Con el bloque al final pasaron las cuatro ventanas de la primera ronda y fallaron las cuatro de la segunda. Aunque se configuraron los mismos 10 ms de retardo, el p95 de las escrituras de control de ese orden osciló entre 12,87 y 15,61 ms en este ensayo y entre 14,86 y 15,25 ms en la #54-BU. Se mantienen los resultados separados.

**Siguiente ensayo recomendado.** Repetir 9/14, 10/14 y 11/14 cruzando cada modo de sondeo con las dos secuencias de ejecución. Comparar ventanas de igual registro y política y registrar la cola pendiente justo al terminar la presión. Así se podrá comprobar si los fallos siguen al modo de sondeo o a la carga acumulada antes de cambiar la capacidad o la admisión.

## Diseño del ensayo

La [#54-BU](issue-54-burst-order.md) encontró que al 78,6 % de concentración el p99 superaba los 500 ms cuando las tres lecturas ajenas al grupo de escritura se situaban en los extremos del ciclo. La #54-BV repite ese nivel y cubre todos los inferiores representables con 14 lecturas por ciclo. Cada paso añade una lectura al grupo de escritura y equivale a unos 7,14 puntos porcentuales.

El [generador](../../server/recovery/burst_order.py) mantiene fijos el número de lecturas por grupo en cada ciclo, los cinco grupos, el alta, la repetición idempotente y las operaciones de cuenta. Durante la presión hay cuatro ráfagas de compra con 3, 4, 3 y 4 lecturas. El alta comparte la primera y su repetición la tercera. La quinta ráfaga es de cuenta. El grupo de escritura rota en cada ciclo. Solo se permutan los destinos de las lecturas en presión, con la sesión correspondiente a cada grupo. Las fases normal, punta y recuperación usan siempre el patrón de referencia de ese nivel.

Con **n** lecturas del grupo de escritura, los otros grupos ocupan **14 − n** posiciones. Se conserva el orden relativo dentro de cada bloque. Las posiciones cuentan solo lecturas, de 1 a 14.

| Orden | Posiciones de las lecturas de otros grupos | Ejemplo con 10/14 | Ancla con 11/14 |
| --- | --- | --- | --- |
| `reference` | Patrón de la [#54-BT](issue-54-read-concentration.md) | 1, 7, 13, 14 | 7, 13, 14 |
| `early` | Primeras 14 − n | 1 a 4 | 1 a 3 |
| `late` | Últimas 14 − n | 11 a 14 | 12 a 14 |

Con 10/14, las cuatro lecturas de otros grupos desbordan la primera ráfaga y caben en la última. Con 11/14 las tres variantes reproducen exactamente `original`, `first` y `fourth` de la #54-BU. Con 0/14 los tres órdenes serían idénticos y se mide una sola referencia por ronda. Cada nivel del 1 al 11 se compara únicamente con ventanas de igual política, registro y ronda.

### Medición y criterios

- Se ejecutan [34 series por ronda](../../server/recovery/adverse_report.py). La primera intercala concentraciones altas y bajas y rota el primer orden de cada trío con sondeo periódico. La segunda invierte la secuencia completa con sondeo rápido. Cada serie mide admisión selectiva y FIFO, con 10 ms añadidos de ida y vuelta en el testigo o en los comprobantes. Se verifican cuatro conexiones PostgreSQL mediante bloqueos, 220 escrituras de control por calibración, confirmación síncrona y conciliación final.
- Cada ventana dura 80 s, con fases de 20 s a 20, 60, 120 y 20 llamadas/s. En presión se ofrecen 1.680 lecturas y 120 cancelaciones por ventana. El cliente reserva ocho trabajadores de lectura y descarta las peticiones que llevan un segundo sin enviarse. Un 200 de cancelación conserva una baja ya aceptada.
- El criterio principal es el [p99 de las lecturas correctas en recuperación](issue-54-service-objectives.md), desde el instante programado hasta la validación del resultado. Se evalúa sobre 280 lecturas ofrecidas por ventana, antes del redondeo. La presión sirve para medir colas, descartes y rechazos, sin aplicar a esa fase el objetivo de recuperación.
- `first_breach` marca el primer nivel con algún p99 superior a 500 ms. `first_majority` exige al menos cinco de ocho ventanas, o tres de cuatro por política. `sustained_majority_start` exige además que esa mayoría se mantenga en cada nivel superior medido hasta 11/14. Si un criterio no se observa, toda su columna vale cero en esa serie de niveles. El objetivo completo de lectura incluye también éxito, p95 y primera respuesta.
- El [CSV de fases](issue-54-adverse-order-phases.csv) y el [CSV de llegadas](issue-54-adverse-order-arrivals.csv) conservan las [definiciones de la #54-BU](issue-54-burst-order.md#qué-mide-la-llegada). La hora de entrada la toma Vapor en un reloj monotónico. Se cuentan inversiones entre las lecturas recibidas de cada ráfaga y se excluyen las descartadas. El [resumen](issue-54-adverse-order-summary.csv) agrega por orden, nivel y política. Las filas `all` ya incluyen `fair` y `selective`.
- El equipo de laboratorio aloja Vapor y PostgreSQL 18.6 con datos ficticios. La posición programada, la llegada a Vapor y la adquisición de un bloqueo SQL son sucesos distintos. Las ventanas comparten equipo y el modo de sondeo cambia con la ronda. Los niveles medidos solo permiten acotar intervalos de una lectura. Los resultados describen esta carga y no fijan límites de producción.

## Reproducción

Preparar el [laboratorio](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/`, ejecutar sin otros ensayos de carga simultáneos.

```bash
set -eu
out=$(mktemp -d)
python3 recovery/adverse_report.py > "$out/plan"
while IFS=- read -r leg n order; do
  log="$out/$leg-$n-$order.log"
  python3 recovery/ci_rehearsals.py selective-admission --leg "$leg" --link-ms 10 \
    --generator reserved --read-wait --pool-size 4 --group-profile "writer-$n" \
    --burst-order "$order" </dev/null > "$log"
  cat "$log" >> "$out/all.log"
done < "$out/plan"
for kind in phases arrivals summary; do
  python3 recovery/read_wait_report.py --adverse "$kind" \
    < "$out/all.log" > "$out/issue-54-adverse-order-$kind.csv"
done
```

El [exportador](../../server/recovery/read_wait_report.py) valida el plan completo, las calibraciones y la conciliación de lecturas antes de emitir la cabecera. Los perfiles del ensayo anterior siguen disponibles con `--bursts`.

## Validación local

- Las 68 series superaron las 86 comprobaciones previstas en orden. En 272 ventanas se programaron 1.196.800 llamadas. Hubo 1.142.263 respuestas correctas, 53.878 respuestas HTTP 503 y 659 descartes antes del envío, todos de lectura en presión. Se validaron 837.101 de 837.760 lecturas. El laboratorio registró 91.923 sondas de adquisición de conexión y 1.145.369 muestras de actividad de PostgreSQL.
- Se cotejaron 1.088 filas de fases, 1.088 de llegadas y 102 de resumen con los informes originales. Se recalcularon los incumplimientos y los tres indicadores de inicio por orden y política. Las dos exportaciones de cada CSV coincidieron byte a byte. El ensayo corto y el control independiente de bloqueos conservaron el formato anterior y pasaron las 86 comprobaciones cada uno.
- Pasaron 788 pruebas Python, incluidas 12 nuevas, en el árbol de trabajo y en la copia de CI con las revisiones fijadas de la #65 y la #66. Pasaron contrato, diseño, distribución de 21 y 29 ensayos, sintaxis de Bash, `actionlint` 1.7.12 y `git diff --check`. Las series sostenidas se ejecutan fuera de CI.
- Se compiló Swift con las pruebas y las dependencias fijadas. JWTKit mantiene el aviso sobre watchOS 8. Quedan fuera la suite Swift completa y la CI remota.
