# Smart List · Dos y cuatro conexiones PostgreSQL bajo saturación · #54-BR

31 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#131](https://github.com/JFrancoG/SmartShoppingList/pull/131) en `2fe9176`. Laboratorio local independiente de la [#58](https://github.com/JFrancoG/SmartShoppingList/issues/58).

## Pregunta

En la [#54-BQ](issue-54-read-wait.md), el retardo de la replicación coincidió con esperas para conseguir conexión y bloqueos dentro de PostgreSQL. ¿Permitir cuatro conexiones en lugar de dos reduce los descartes, mantiene disponibles las operaciones de cuenta y permite recuperar el p99 de lectura por debajo de 500 ms?

## Resultado y decisión

**Mantener dos conexiones como referencia y seguir evaluando cuatro en el laboratorio.** Con 10 ms de retardo añadido, cuatro conexiones redujeron un 68,9 % los descartes de lectura bajo presión y mejoraron las cancelaciones en las 16 parejas. La contrapartida fue más espera por bloqueos, menos consultas de sesión atendidas y un p99 de lectura todavía fuera del objetivo en 13 de las 16 ventanas de recuperación. Los resultados no justifican cambiar el límite de producción.

### Lecturas y uso de conexiones bajo presión

Cada fila resume 16 ventanas con 26.880 lecturas previstas en total. Los rangos son los extremos de los p95 por ventana. Las proporciones se calculan sobre todas las muestras del perfil.

| Retardo añadido | Conexiones | Lecturas sin enviar | Adquisición p95 | Dentro de Vapor p95 | Todas fuera de `idle` | En `SyncRep` | En `Lock` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 ms | 2 | 0 | 3,65–6,02 ms | 16,78–17,82 ms | 29,1 % | 0,4 % | 4,3 % |
| 0 ms | 4 | 0 | 0,74–2,14 ms | 14,44–26,71 ms | 14,9 % | 0,3 % | 8,5 % |
| 10 ms | 2 | 6.165 | 32,31–45,26 ms | 147,29–175,01 ms | 87,7 % | 47,8 % | 19,1 % |
| 10 ms | 4 | 1.919 | 26,21–42,56 ms | 124,10–160,05 ms | 85,9 % | 28,0 % | 51,4 % |

Con 10 ms, el p95 de adquisición bajó en las 16 parejas, aunque se solapan los rangos. Se enviaron 4.246 lecturas adicionales bajo presión. Los descartes bajaron en los dos órdenes de ejecución, tanto con retardo en el testigo (3.092 a 1.037) como con retardo en los comprobantes (3.073 a 882). Sin retardo añadido, dos conexiones ya permitían enviar todas las lecturas.

**Dónde se acumula la espera.** Con retardo, la media de sesiones en espera de replicación síncrona por muestra subió de 0,96 a 1,12, aunque su porcentaje bajó al duplicarse el denominador. La media en espera de bloqueo subió de 0,38 a 2,06. Las muestras abarcan todas las operaciones del servidor.

| Tiempo medio por lectura atendida bajo presión con 10 ms | 2 conexiones | 4 conexiones |
| --- | ---: | ---: |
| Espera del cliente antes de HTTP | 888,72 ms | 628,95 ms |
| Cobertura inicial y entrada a la ruta | 39,05 ms | 23,67 ms |
| Autenticación | 35,71 ms | 20,47 ms |
| Página de tiendas | 36,01 ms | 50,59 ms |
| Verificación final | 18,01 ms | 11,24 ms |
| Total dentro de Vapor | 128,78 ms | 105,97 ms |

La espera se redujo antes y después del tramo de página. Dentro de ese tramo creció un 40,5 %. La [transacción de tiendas](../../server/Sources/SmartShoppingListServer/Shopping/ShoppingPages.swift) toma un [bloqueo de fila del grupo](../../server/Sources/SmartShoppingListServer/Shopping/ShoppingService.swift). Los datos son compatibles con una mayor contención al admitir más concurrencia, pero la categoría `Lock` no permite asignar cada espera a una fila o consulta concreta. Las medias ponderan por las lecturas correctas de cada ventana y excluyen las que caducaron antes del envío.

### Disponibilidad de operaciones de cuenta

Se enviaron todas las llamadas de cuenta previstas durante la presión. Los recuentos de éxito corresponden a respuestas validadas. Las respuestas restantes son HTTP 503.

| Retardo añadido | Conexiones | Sesión / 1.920 | Estado / 3.840 | Cancelación / 1.920 | Total 503 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0 ms | 2 | 1.919 | 3.182 | 1.204 | 1.375 |
| 0 ms | 4 | 1.919 | 3.225 | 1.223 | 1.313 |
| 10 ms | 2 | 1.326 | 1.486 | 404 | 4.464 |
| 10 ms | 4 | 1.266 | 1.813 | 559 | 4.042 |

Con 10 ms y cuatro conexiones hubo 155 cancelaciones y 327 consultas de estado correctas adicionales, junto con 60 éxitos menos de sesión. Los rechazos de cancelación del proxy bajaron de 767 a 723 y los de Vapor de 749 a 638. La mejora se observó con FIFO (312 a 392 éxitos de 960) y con admisión selectiva (92 a 167 de 960). Las consultas de sesión perdieron éxitos con ambas políticas. Los 503 totales de presión bajaron en las 16 parejas, pero en punta subieron de 218 a 232.

### Recuperación de las lecturas

| Retardo añadido | Conexiones | Primer éxito de las seis operaciones en 2 s | p99 de lectura por ventana | Ventanas que cumplen el objetivo de lectura |
| --- | ---: | ---: | ---: | ---: |
| 0 ms | 2 | 16/16 | 17,65–24,16 ms | 16/16 |
| 0 ms | 4 | 16/16 | 18,23–130,11 ms | 16/16 |
| 10 ms | 2 | 16/16 | 842,07–914,15 ms | 0/16 |
| 10 ms | 4 | 16/16 | 103,80–903,18 ms | 3/16 |

Todas las ventanas cumplieron el [objetivo de lectura](issue-54-service-objectives.md) en carga normal y punta. En recuperación con retardo, el p99 bajó en 14 de 16 parejas. Superó 500 ms en 16 ventanas con dos conexiones y en 13 con cuatro. El p95 superó 250 ms en ocho y una, respectivamente. Con dos conexiones caducó una lectura adicional durante la recuperación. Ninguna ventana terminó con la ruta cerrada.

En el conjunto de las cuatro fases con retardo, cuatro conexiones permitieron 64.190 respuestas correctas de 70.400 frente a 59.537 con dos. La diferencia se explica por 4.247 descartes menos y 406 respuestas 503 menos. Las garantías de cobertura, el primer éxito tras la presión y el cumplimiento de la latencia se evalúan por separado.

**Siguiente ensayo recomendado.** Mantener los dos tamaños y comparar una carga concentrada en pocos grupos de compra con la misma tasa repartida entre más grupos. Distinguir las esperas por tipo de bloqueo y comprobar si mejoran el tramo de página, el p99 de recuperación y la disponibilidad de sesión. Conservar los bloqueos, las comprobaciones y la confirmación síncrona durante esa comparación.

## Qué cambia en el laboratorio

El [servidor Swift de pruebas](../../server/Tests/SmartShoppingListServerTests/IntegratedRecovery.swift) cambia únicamente el límite de conexiones por bucle en el escritor promovido. Se exige un único bucle, el generador reservado, el ensayo sostenido y las sondas de lectura. Sin `--pool-size` se conservan la configuración y los informes anteriores. Los límites de la aplicación desplegada quedan intactos.

- **Capacidad verificada.** Antes de introducir retardo y medir cada laboratorio, el [control de bloqueos](../../server/recovery/read_control.py) retiene una fila distinta por grupo sintético. Se bloquean una o tres lecturas, según el tamaño. Se comprueba que la sonda todavía obtiene la última conexión y que están abiertas las dos o cuatro sesiones del servidor. Después se bloquea una lectura más. Se verifica el bloqueador de cada sesión, se mantiene la sonda pendiente al menos 250 ms y se revierten los bloqueos. La sonda y las lecturas deben haber esperado al menos 200 ms. La sonda con una plaza libre y la posterior a la liberación deben tardar menos de 200 ms. Se comprueban las tiendas y se retiran los datos de control.
- **Carga comparable.** Se mantienen los [24 trabajadores de la #54-BP](issue-54-load-generator.md), ocho para lecturas, el plazo de un segundo antes de descartar y las fases de 20 segundos a 20, 60, 120 y 20 llamadas/s. Cada ventana ofrece 4.400 llamadas, 3.080 de ellas lecturas, y 220 transacciones síncronas de control. La presión ofrece 1.680 lecturas y 120 peticiones de cancelación por ventana.
- **Durabilidad y admisión.** Continúan activos los dos registros independientes, la confirmación síncrona con `remote_apply`, la comprobación de avance en ambos registros, las barreras ante pérdida de cobertura y la conciliación de artículos y comprobantes. Se conservan las políticas selectiva y FIFO, las plazas de admisión y los límites de espera de las operaciones privadas.
- **Orden.** Cada ronda cruza los dos límites y los dos retardos. En cada serie se prueba el testigo con admisión selectiva y FIFO y después los comprobantes con FIFO y selectiva. Se añaden 0 o 5 ms por sentido a una sola suscripción lógica. El control de 0 ms conserva el intermediario. Las rondas siguen sondeo periódico, rápido, rápido y periódico. Cada combinación de límite y retardo ocupa las cuatro posiciones una vez. Se comparan ventanas con igual ronda, registro, política y retardo.
- **Alcance.** PostgreSQL 18.6 y Vapor de pruebas se ejecutan en un mismo equipo, con datos ficticios y sockets Unix privados. Las sondas añaden trabajo. El sondeo de adquisición mide la espera de una solicitud independiente al mismo grupo y cada lectura mide su propio recorrido. Los [límites de atribución de la #54-BQ](issue-54-read-wait.md#qué-miden-las-sondas) siguen vigentes. La carga del equipo puede variar entre series. No se ha medido una red externa ni la capacidad de un proveedor.

## Reproducción

Preparar el [laboratorio](../../server/recovery/README.md#repetir-el-ensayo). Ejecutar desde `server/` en serie, sin otras pruebas de carga simultáneas. Cada etiqueta indica ronda, retardo de ida y vuelta añadido en milisegundos y conexiones por bucle.

```bash
set -eu
out=$(mktemp -d)
for entry in 1-10-4 1-10-2 1-0-2 1-0-4 \
             2-0-2 2-0-4 2-10-4 2-10-2 \
             3-10-2 3-10-4 3-0-4 3-0-2 \
             4-0-4 4-0-2 4-10-2 4-10-4; do
  profile=${entry#*-}
  python3 recovery/ci_rehearsals.py selective-admission --leg "${entry%%-*}" \
    --link-ms "${profile%%-*}" --generator reserved --read-wait \
    --pool-size "${entry##*-}" > "$out/$entry.log"
  cat "$out/$entry.log" >> "$out/all.log"
done
python3 recovery/read_wait_report.py --compare-pools < "$out/all.log" > "$out/pool-size.csv"
```

El [exportador](../../server/recovery/read_wait_report.py) exige las 16 series completas, las marcas en orden, los límites en los informes mixtos, las calibraciones y el mismo control para las dos políticas de cada laboratorio. Los informes de la #54-BQ se siguen exportando sin `--compare-pools`.

## Cómo leer el CSV

El [CSV de resultados](issue-54-pool-size.csv) contiene una fila por ventana y fase. Los tiempos se expresan en milisegundos y se redondean al exportar. Los percentiles se calculan antes del redondeo y las celdas vacías indican ausencia de muestra.

- `pool_size` es el límite comprobado. Los tiempos `pool_*` del control se repiten en ambas políticas y en todas sus fases. Las calibraciones y métricas de ventana, como `writes_n`, `checks`, `recovery_all_ms` y `recovered_2s`, se cuentan una vez por ventana.
- `offered`, `missed`, `ok`, `target` y los tiempos sin prefijo de operación se refieren a lecturas de tiendas. `validated` incluye la espera del cliente, HTTP y la comprobación del resultado. El p95 de `checkout` pertenece a la sonda independiente.
- `all_offered` equivale a `all_ok + missed + other_missed + refused`. Para cada operación de cuenta, las llegadas se reparten entre descartes anteriores al envío, rechazos del proxy, respuestas 503 de Vapor y éxitos. Las cancelaciones bajo presión usan bajas ya aceptadas. Un HTTP 200 conserva el estado `accepted`. La cancelación efectiva de bajas preparadas se verifica aparte en los controles de admisión.
- El denominador de `pg_all_busy` y `pg_all_sync` es `pg_n`, el número de muestras. El primero cuenta muestras sin sesiones en estado `idle`, incluidas las pausas dentro de una transacción. Para `pg_sync`, `pg_lock`, `pg_idle`, `pg_transaction` y `pg_other` el denominador es `pool_size × pg_n`. Conviene mirar también el número medio de sesiones por estado, porque se duplica el número de conexiones observadas. No se registran consultas, identificadores ni credenciales.

## Validación local

- Se excluyó un intento inicial que se detuvo antes de la carga sostenida. El control de carga mixta todavía exigía dos conexiones. Se corrigieron el ensayo y los validadores para exigir el límite solicitado y se ejecutaron las 16 series completas desde el principio. Cada serie pasó las 86 comprobaciones en orden.
- En los 32 controles de capacidad, la sonda tardó entre 0,021 y 3,640 ms con una conexión libre, entre 258,268 y 274,507 ms con todas ocupadas y entre 0,018 y 0,080 ms tras la liberación.
- Se cotejaron las 256 filas del CSV con los informes originales. Dos exportaciones produjeron archivos idénticos. En las 64 ventanas se programaron 281.600 llamadas y se validaron 261.688 respuestas correctas, incluidas 189.035 lecturas. Se recogieron 21.627 sondas de adquisición y 269.461 muestras de PostgreSQL.
- Pasaron las 735 pruebas Python de recuperación en el árbol de trabajo y en la copia preparada para CI. También pasaron el ensayo corto y el control de bloqueos sin indicar tamaño, con el formato anterior, y las validaciones de contrato, diseño, reparto de trabajos, shell y `actionlint`.
- Compilación Swift con pruebas y dependencias fijadas. Se ejecutaron los ensayos integrados indicados. Quedan fuera de esta validación la suite Swift completa y la CI remota.
