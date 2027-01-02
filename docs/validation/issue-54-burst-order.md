# Smart List · Orden de llegada de las lecturas en ráfagas · #54-BU

2 de enero de 2027 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#134](https://github.com/JFrancoG/SmartShoppingList/pull/134) en `158dd63`. Ensayo local independiente de la [#58](https://github.com/JFrancoG/SmartShoppingList/issues/58).

## Resultado y decisión

**La posición de las lecturas cambia la recuperación incluso al 78,6 %.** Con cuatro conexiones, colocar todas las lecturas de otros grupos en la primera o la última ráfaga de compra hizo que el p99 de recuperación superara los 500 ms en las 32 ventanas medidas al 78,6 % y al 85,7 %. En las dos ráfagas centrales, las 32 ventanas equivalentes cumplieron. El resultado se repitió con ambas políticas de admisión y con el retardo en cualquiera de los dos registros.

**Al 92,9 % incumplieron 47 de 48 ventanas.** Mover la única lectura de otro grupo a la ráfaga de repetición redujo los descartes del cliente de 1.078 a 165 frente al orden original. Aun así, el p99 superó el objetivo en siete de ocho ventanas. En las cuatro con admisión selectiva no se descartó ninguna lectura y tres incumplieron. La única que cumplió usó sondeo rápido y retardo en los comprobantes (248 ms).

No adoptar el 85,7 % como límite de capacidad ni confiar en reordenar el cliente para proteger las bajas. Conservar los dos extremos del ciclo como casos adversos al dimensionar. Para acotar dónde empieza el deterioro, el siguiente ensayo debería extender esos casos por debajo del 78,6 % frente al orden original. Con 10 de 14 quedan cuatro lecturas de otros grupos y solo tres huecos junto al alta. Se puede comparar el bloque de cuatro posiciones iniciales con el de cuatro finales, documentando el cruce entre ráfagas y manteniendo las escrituras fijas.

## Recuperación con la misma demanda

Cada celda indica **ventanas con p99 de lectura superior a 500 ms / ventanas medidas**. Los nombres indican dónde se colocan las lecturas de otros grupos. Invertir conserva la composición de cada ráfaga.

| Grupo de escritura | Original | Invertido | Primera | Segunda | Tercera | Cuarta |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 11/14 · 78,6 % | 0/8 | 0/8 | 8/8 | 0/8 | 0/8 | 8/8 |
| 12/14 · 85,7 % | 1/8 | 0/8 | 8/8 | 0/8 | 0/8 | 8/8 |
| 13/14 · 92,9 % | 8/8 | 8/8 | 8/8 | 8/8 | 7/8 | 8/8 |

En los 24 pares de ventanas con el orden original y el invertido, **solo uno cambió de lado del objetivo**. Al 85,7 %, con FIFO, sondeo rápido y retardo en los comprobantes, el orden original llegó a 504,9 ms. En la #54-BT las ocho ventanas originales de este nivel cumplieron. La variación entre ensayos importa cerca de los 500 ms.

### Qué entró en el servidor

De 69.120 ráfagas de lectura programadas, 69.058 entregaron alguna lectura y 68.666 entregaron al menos dos. En **1.061 de las 68.666 comparables (1,55 %)** Vapor observó al menos una inversión entre las lecturas recibidas. Esta cifra excluye las lecturas que el cliente descartó antes de enviarlas.

- **Al 78,6 %**, en las ráfagas segunda y cuarta, una lectura de otro grupo entró en primer lugar 2 de 1.920 veces con el orden original y 1.901 de 1.920 al invertirlo. En esos mismos ciclos, el total de lecturas de las cuatro ráfagas que entraron antes de la repetición pasó de 264 a 2.568. Ambos órdenes cumplieron en las ocho ventanas.
- **Al 85,7 %**, al mover las dos lecturas de otros grupos de la cuarta a la tercera ráfaga, las lecturas que entraron antes de la repetición pasaron de 110 a 2.880. La espera media del cliente en presión bajó de 769 a 71 ms y el tiempo HTTP medio de 108 a 95 ms. El mayor cambio medido corresponde a la espera previa al envío.
- **Al 92,9 %**, mover la lectura de otro grupo entre las posiciones 12, 13 y 14 de la misma ráfaga dejó pasar 925, 689 y 392 de sus 960 intentos, respectivamente. Los descartes totales de lectura crecieron en ese mismo orden en los ocho tríos emparejados. Las 24 ventanas incumplieron el p99. La posición afecta a qué solicitudes alcanzan el servidor.

## Latencia, descartes y cancelaciones

Cada fila resume ocho ventanas. El p99 se mide en recuperación y se muestra como mediana y rango en ms. Las otras columnas corresponden a presión. Espera y HTTP son medias en ms de las lecturas correctas. Hay 13.440 lecturas ofrecidas y 960 cancelaciones por fila.

| Concentración | Orden | p99 mediano | Mín.–máx. | Espera | HTTP | Descartes de lectura | Cancelaciones 200 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 78,6 % | `original` | 41,7 | 39,4–307,1 | 150,7 | 96,0 | 0 | 356 |
| 78,6 % | `reverse` | 40,0 | 39,1–41,5 | 68,5 | 95,3 | 0 | 339 |
| 78,6 % | `first` | 851,2 | 824,8–864,4 | 600,6 | 101,1 | 212 | 361 |
| 78,6 % | `second` | 40,6 | 39,8–44,2 | 57,5 | 95,0 | 0 | 349 |
| 78,6 % | `third` | 39,7 | 38,9–39,9 | 31,9 | 92,0 | 0 | 359 |
| 78,6 % | `fourth` | 843,0 | 667,4–874,9 | 599,6 | 102,6 | 406 | 341 |
| 85,7 % | `original` | 58,0 | 39,3–504,9 | 161,6 | 96,2 | 0 | 350 |
| 85,7 % | `reverse` | 42,4 | 39,5–136,6 | 121,2 | 95,7 | 0 | 353 |
| 85,7 % | `first` | 856,2 | 844,7–871,2 | 752,8 | 104,9 | 678 | 317 |
| 85,7 % | `second` | 40,5 | 39,5–300,5 | 147,2 | 96,0 | 0 | 332 |
| 85,7 % | `third` | 39,9 | 39,1–41,3 | 70,8 | 95,3 | 0 | 345 |
| 85,7 % | `fourth` | 851,8 | 827,5–866,0 | 769,2 | 107,6 | 991 | 322 |
| 92,9 % | `original` | 863,9 | 853,4–868,4 | 775,4 | 108,5 | 1.078 | 336 |
| 92,9 % | `reverse` | 861,8 | 831,7–897,9 | 704,3 | 105,3 | 717 | 344 |
| 92,9 % | `first` | 860,1 | 829,2–921,8 | 813,6 | 108,4 | 1.080 | 323 |
| 92,9 % | `second` | 853,7 | 831,0–867,9 | 671,2 | 102,9 | 422 | 332 |
| 92,9 % | `third` | 835,9 | 248,0–886,0 | 516,8 | 100,2 | 165 | 339 |
| 92,9 % | `fourth` | 851,7 | 846,8–863,6 | 807,0 | 110,5 | 1.311 | 319 |

Durante la presión, el cliente descartó 7.060 de 241.920 lecturas y ninguna cancelación. De 17.280 cancelaciones, 6.117 recibieron HTTP 200 (35,4 %), 6.854 recibieron 503 del proxy y 4.309 recibieron 503 de Vapor. Las 2.880 cancelaciones de recuperación recibieron 200. En esa fase el proxy aún rechazó 44 peticiones de sesión y 36 de estado. Todas las ventanas volvieron a obtener una primera respuesta correcta de cada operación antes de dos segundos. Este indicador puede cumplirse aunque las lecturas más lentas sigan superando el objetivo.

## Diseño del ensayo

El punto de partida es la [#54-BT](issue-54-read-concentration.md). Allí el primer incumplimiento del p99 de recuperación con cuatro conexiones se observó en 13 de 14 lecturas del ciclo dirigidas al grupo de escritura (92,9 %). Aquí se vuelve a medir el mismo patrón junto a cinco alternativas. Se conservan las 14 lecturas del ciclo, los cinco grupos y el mismo número de consultas a cada grupo en **cada ciclo**. El grupo de escritura rota en cada ciclo. Las fases normal, punta y recuperación usan siempre la asignación original.

### Qué cambia en presión

Cada ciclo programa cuatro ráfagas de compra separadas unos 33,3 ms y una quinta de cuenta. En esta tabla los números del 1 al 14 identifican posiciones de lectura en orden de programación. Las posiciones de alta y repetición no cambian.

| Ráfaga | Operaciones en orden de programación |
| --- | --- |
| 1 | Lectura 1, alta, lecturas 2 y 3 |
| 2 | Lecturas 4 a 7 |
| 3 | Repetición idempotente del lote inicial y lecturas 8 a 10 |
| 4 | Lecturas 11 a 14 |
| 5 | Sesión, dos consultas de estado y cancelación |

La [permutación](../../server/recovery/burst_order.py) solo mueve los destinos de las lecturas dentro del ciclo de presión. La tabla indica **qué posiciones leen otro grupo**. Las demás leen el grupo de escritura. Cada consulta utiliza la sesión del lector de su grupo. Los cambios de posición desplazan esa sesión junto al destino.

| Orden | 11 de 14 | 12 de 14 | 13 de 14 |
| --- | --- | --- | --- |
| `original`, referencia de la #54-BT | 7, 13, 14 | 7, 13 | 13 |
| `reverse`, invertir las lecturas dentro de cada ráfaga | 4, 11, 12 | 4, 12 | 12 |
| `first`, junto al alta | 1, 2, 3 | 1, 2 | 1 |
| `second`, segunda ráfaga | 4, 5, 6 | 4, 5 | 4 |
| `third`, junto a la repetición | 8, 9, 10 | 8, 9 | 8 |
| `fourth`, final del bloque de compra | 12, 13, 14 | 13, 14 | 14 |

La comparación `original` frente a `reverse` conserva también el número de lecturas por grupo **en cada ráfaga**. Las otras cuatro variantes concentran las consultas a otros grupos en una sola ráfaga. Para 13 de 14, `original`, `reverse` y `fourth` se diferencian únicamente en la posición de una lectura dentro de la última ráfaga de compra.

### Qué mide la llegada

Las operaciones de una misma ráfaga tienen la misma hora prevista. El generador las entrega a los trabajadores en el orden indicado. La cola de lectura tiene ocho trabajadores y descarta las peticiones que llevan un segundo esperando antes del envío. Las altas y repeticiones disponen de trabajadores propios. El orden de envío y la entrada a Vapor pueden cambiar.

Con la opción de ráfagas, el [middleware del servidor de pruebas](../../server/Tests/SmartShoppingListServerTests/DeletionPromotionHTTP.swift) toma una marca de tiempo monotónica al entrar, antes de consultar la cobertura. Devuelve la marca en `X-Lab-Arrival-Ns` para lecturas y lotes correctos una vez comprobada la cobertura final. El cliente compara marcas de un único servidor y ciclo. No se comparan relojes de máquinas distintas. Las mediciones no describen el orden de adquisición del bloqueo SQL ni el de confirmación de las transacciones.

El [CSV de llegadas](issue-54-burst-order-arrivals.csv) tiene cuatro filas por ventana. Cada fila agrupa las 120 repeticiones de una ráfaga de compra en presión.

- `other_ordinals` indica las posiciones asignadas a otros grupos. `offered` y `other` cuentan las lecturas programadas y el subconjunto destinado a otros grupos. `ok` y `other_ok` cuentan las que llegaron y se validaron. No se atribuye una posición de llegada a una lectura descartada.
- `seen` cuenta ráfagas con alguna lectura recibida. `first_other` cuenta las que recibieron primero una lectura de otro grupo. Su denominador es `seen`.
- `comparable` cuenta ráfagas con al menos dos lecturas recibidas. `reordered` cuenta las que tuvieron al menos una inversión entre las lecturas recibidas respecto a su orden de programación. Su denominador es `comparable`. Una inversión puede afectar a dos consultas del mismo grupo.
- `before_add` y `before_replay` cuentan lecturas que entraron antes del alta o de la repetición del mismo ciclo. No se conservan marcas individuales, identificadores, credenciales ni consultas SQL.

### Controles y alcance

- Se ejecutan las 18 combinaciones en [dos rondas](../../server/recovery/burst_report.py). La primera intercala concentraciones con sondeo periódico. La segunda invierte el orden con sondeo rápido. Cada combinación se mide con retardo en el testigo y en los comprobantes, con FIFO y admisión selectiva. Son ocho ventanas por combinación y cuatro por política.
- Cada ventana dura 80 segundos. Las fases normal, punta, presión y recuperación duran 20 segundos cada una y ofrecen 20, 60, 120 y 20 llamadas por segundo. Se mantienen los 10 ms añadidos de ida y vuelta en un registro, las cuatro conexiones comprobadas con bloqueos, las 220 transacciones de control, la confirmación síncrona, la cobertura de ambos registros y la conciliación de artículos y comprobantes.
- El criterio principal es el p99 de lecturas correctas en recuperación por ventana, desde la llegada prevista hasta la validación del resultado. Un valor superior a 500 ms incumple el [objetivo](issue-54-service-objectives.md). Se comprueba antes de redondear. Una mayoría estricta exige cinco de ocho ventanas o tres de cuatro por política. Se separan los descartes del cliente y los 503 de cuenta. Un HTTP 200 de cancelación conserva una baja ya aceptada.
- El [CSV de fases](issue-54-burst-order-phases.csv) conserva las [mediciones de la #54-BS](issue-54-group-contention.md#lectura-del-csv) y añade `burst_order`. El [resumen](issue-54-burst-order-summary.csv) agrega por concentración, orden y política. Las filas `all` ya incluyen `fair` (FIFO) y `selective`. Las medias de presión se ponderan por lecturas atendidas y el porcentaje de bloqueo se calcula sobre todas las observaciones de conexión.
- Vapor y PostgreSQL 18.6 se ejecutan en el mismo equipo con datos ficticios. La comparación empareja ventanas de igual concentración, ronda, registro y política. Las ventanas comparten equipo y algunas comparten laboratorio. La ronda y el modo de sondeo varían juntos. Las medidas describen esta carga y no fijan límites de producción.

## Reproducción

Preparar el [laboratorio](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/`, ejecutar sin otros ensayos de carga simultáneos.

```bash
set -eu
out=$(mktemp -d)
python3 recovery/burst_report.py > "$out/plan"
while IFS=- read -r leg n order; do
  log="$out/$leg-$n-$order.log"
  python3 recovery/ci_rehearsals.py selective-admission --leg "$leg" --link-ms 10 \
    --generator reserved --read-wait --pool-size 4 --group-profile "writer-$n" \
    --burst-order "$order" </dev/null > "$log"
  cat "$log" >> "$out/all.log"
done < "$out/plan"
for kind in phases arrivals summary; do
  python3 recovery/read_wait_report.py --bursts "$kind" \
    < "$out/all.log" > "$out/issue-54-burst-order-$kind.csv"
done
```

El [exportador](../../server/recovery/read_wait_report.py) comprueba las 36 series en orden, los perfiles, las calibraciones y la conciliación de lecturas antes de escribir la cabecera. Sin `--burst-order` se mantienen los formatos anteriores.

## Validación local

- Las 36 series completaron las 86 comprobaciones previstas en orden. Se programaron 633.600 llamadas en 144 ventanas. Hubo 585.858 respuestas correctas, 40.682 respuestas HTTP 503 y 7.060 descartes antes del envío. Se validaron 436.460 de 443.520 lecturas. El ensayo recogió 48.664 sondas de adquisición de conexión y 606.381 muestras de actividad de PostgreSQL.
- Se cotejaron las 576 filas de fases, 576 de llegadas y 54 de resumen con los informes originales. Las dos exportaciones de cada CSV coincidieron byte a byte. El ensayo corto y el control independiente de bloqueos conservaron el formato anterior y pasaron las 86 comprobaciones cada uno.
- Pasaron 776 pruebas Python, incluidas 14 nuevas, tanto en el árbol de trabajo como en la copia preparada para CI con las revisiones fijadas de la #65 y la #66. Pasaron contrato, diseño, distribución de 21 y 29 ensayos, sintaxis de Bash, `actionlint` 1.7.12 y `git diff --check`. Las 36 series largas quedan fuera de CI.
- Se compiló Swift con las pruebas y las dependencias fijadas. JWTKit mantiene el aviso sobre watchOS 8. Quedan fuera la suite Swift completa y la CI remota.
