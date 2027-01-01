# Smart List · Contención entre grupos de compra · #54-BS

1 de enero de 2027 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#132](https://github.com/JFrancoG/SmartShoppingList/pull/132) en `27c7cb5`. Laboratorio local independiente de la [#58](https://github.com/JFrancoG/SmartShoppingList/issues/58).

## Resultado y decisión

**Con cuatro conexiones, las lecturas cumplieron el objetivo de recuperación en las 16 ventanas con carga repartida y en 3 de 16 con carga concentrada.** Con la misma demanda por grupo y fase, la concentración en el grupo que recibe la escritura cambia el resultado. Repartir entre cinco grupos las lecturas de cada ciclo eliminó los descartes con cuatro conexiones y los redujo un 95,1 % con dos.

Mantener dos conexiones como referencia. Cuatro son una opción para seguir ensayando si se conoce el grado de concentración de las peticiones reales. El ensayo cambia el destino de las lecturas sintéticas. En la aplicación cada lectura debe seguir consultando el grupo autorizado que ha elegido el usuario. No se modifican los permisos, bloqueos ni límites desplegados.

## Lecturas bajo presión y recuperación

Cada fila resume 16 ventanas con 26.880 lecturas previstas bajo presión. Los tiempos medios de espera del cliente, HTTP y página se ponderan por las lecturas atendidas en esa fase. La página es parte del tiempo HTTP. El rango del p99 muestra el mínimo y el máximo de las 16 ventanas de recuperación.

| Conexiones | Reparto por ciclo | Sin enviar | Espera cliente | HTTP | Página en Vapor | p99 en recuperación | Objetivo de lectura |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | Un grupo | 7.361 | 898,80 ms | 137,48 ms | 38,33 ms | 854,31–932,56 ms | 0/16 |
| 2 | Cinco grupos | 364 | 515,82 ms | 99,06 ms | 29,10 ms | 31,85–807,25 ms | 2/16 |
| 4 | Un grupo | 1.888 | 660,87 ms | 106,72 ms | 50,78 ms | 265,43–876,88 ms | 3/16 |
| 4 | Cinco grupos | 0 | 6,62 ms | 26,41 ms | 18,38 ms | 31,78–40,08 ms | 16/16 |

El tiempo medio del tramo de página y el p99 de recuperación bajaron en las 32 parejas al repartir las lecturas. Con cuatro conexiones, los descartes bajaron en 13 parejas y en otras tres ambos perfiles enviaron todas las lecturas. Con dos conexiones mejoraron las 16 parejas. Durante la recuperación caducó una lectura adicional con dos conexiones y carga concentrada.

Todas las ventanas cumplieron el [objetivo de lectura](issue-54-service-objectives.md) en carga normal y punta. En recuperación, las seis operaciones consiguieron su primer éxito en menos de dos segundos en las 64 ventanas. Ninguna terminó con la ruta cerrada. Con dos conexiones y reparto, las 16 ventanas cumplieron el p95 de lectura de 250 ms, pero 14 superaron los 500 ms de p99.

## Esperas de PostgreSQL bajo presión

Porcentajes sobre las observaciones de todas las conexiones. Las tres clases de bloqueo suman el total antes de redondear. La última columna cuenta las muestras en las que ninguna conexión estaba en estado `idle`.

| Conexiones | Reparto | En bloqueo | Transacción | Tupla | Otros bloqueos | `SyncRep` | Todas fuera de `idle` |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | Un grupo | 19,56 % | 18,17 % | 0,00 % | 1,40 % | 47,90 % | 87,53 % |
| 2 | Cinco grupos | 2,74 % | 1,35 % | 0,00 % | 1,38 % | 60,32 % | 85,75 % |
| 4 | Un grupo | 52,14 % | 23,14 % | 24,06 % | 4,94 % | 27,92 % | 85,75 % |
| 4 | Cinco grupos | 2,68 % | 2,31 % | 0,00 % | 0,38 % | 32,09 % | 44,23 % |

Con cuatro conexiones, la media de sesiones bloqueadas por muestra cayó de 2,086 a 0,107. De las 35.119 observaciones de bloqueo con carga concentrada, 16.203 correspondieron a `tuple`. No se observó ninguna espera de ese tipo con reparto. El p95 de la sonda de adquisición de conexión pasó de 23,38–39,34 ms a 14,06–16,78 ms.

Con dos conexiones, el reparto también alivió los bloqueos en las 16 parejas, pero ambas conexiones seguían ocupadas en el 85,75 % de las muestras y las esperas de replicación síncrona representaban el 60,32 % de las observaciones. Es compatible con la espera del cliente que persiste en ese perfil. El muestreo no permite atribuirla a una única causa.

## Operaciones de cuenta bajo presión

Se enviaron las 7.680 llamadas de cuenta previstas por fila. Se cuentan respuestas validadas. Las restantes fueron HTTP 503.

| Conexiones | Reparto | Sesión / 1.920 | Estado / 3.840 | Cancelación / 1.920 | Total 503 |
| ---: | --- | ---: | ---: | ---: | ---: |
| 2 | Un grupo | 1.241 | 1.261 | 446 | 4.732 |
| 2 | Cinco grupos | 1.273 | 1.416 | 580 | 4.411 |
| 4 | Un grupo | 1.187 | 1.504 | 651 | 4.338 |
| 4 | Cinco grupos | 1.808 | 2.672 | 1.172 | 2.028 |

Los 503 bajaron en las 32 parejas. Con cuatro conexiones y reparto, la diferencia entre políticas es importante. Cada una recibe 960 consultas de sesión, 1.920 consultas de estado y 960 peticiones de cancelación.

| Política | Consultas de sesión correctas | Consultas de estado correctas | Peticiones de cancelación correctas | 503 de cancelación en proxy | 503 de cancelación en Vapor |
| --- | ---: | ---: | ---: | ---: | ---: |
| FIFO | 852 | 1.080 | 852 | 108 | 0 |
| Selectiva | 956 | 1.592 | 320 | 4 | 636 |

La política selectiva atendió más consultas de sesión y de estado, pero atendió 532 peticiones de cancelación menos. Bajo presión estas bajas ya estaban aceptadas. El éxito confirma que la petición conserva el estado `accepted`. La prueba de cancelación de bajas preparadas es independiente.

**Siguiente ensayo recomendado.** Medir el punto en que se deteriora la recuperación al aumentar gradualmente la proporción de lecturas concentradas en el grupo de escritura. Mantener el número de solicitudes y los límites de admisión, y comprobar por separado el p99 de recuperación y las cancelaciones con ambas políticas. Los dos extremos actuales no permiten fijar ese umbral.

## Método

Cada uno de los cinco grupos sintéticos de la [#54-BR](issue-54-pool-size.md) conserva sus propios usuarios, tienda y artículo inicial. Cada ciclo programa 20 llamadas, de las que 14 consultan tiendas. El grupo de escritura avanza una posición por ciclo. El alta y la repetición idempotente siguen en ese grupo. Solo cambia el destino de las lecturas.

| Perfil | Grupos leídos en un ciclo | Lecturas en el grupo de escritura | Lecturas ofrecidas por grupo en presión |
| --- | ---: | ---: | ---: |
| `clustered` | 1 | 14 de 14 | 336 |
| `spread` | 5 | 2 de 14 | 336 |

El perfil concentrado reproduce la asignación anterior. El repartido empieza en el grupo siguiente al de escritura y avanza un grupo por lectura, volviendo al primero después del quinto. En cada ráfaga de presión las lecturas simultáneas apuntan a grupos distintos. El cambio afecta también a las sesiones sintéticas que autentican las consultas, porque cada grupo tiene su propio lector. La distribución global y el tamaño de las tiendas se mantienen comparables. Al final se concilian los productos, recuentos y comprobantes de cada grupo.

- **Llegadas.** Cada ventana dura 80 segundos. Las fases normal, punta, presión y recuperación duran 20 segundos cada una y ofrecen 20, 60, 120 y 20 llamadas por segundo. Se programan 56, 168, 336 y 56 lecturas por grupo respectivamente. Se conservan los ocho trabajadores de lectura, el límite de un segundo antes del envío y las 220 transacciones síncronas de control por ventana.
- **Condiciones.** Se estudia el caso de la #54-BR con descartes. Se añaden 5 ms por sentido a la replicación lógica de uno de los dos registros independientes. Se mantienen los dos registros, `remote_apply`, la comprobación de avance en ambos, los límites de admisión y la protección ante pérdida de cobertura. Antes de medir se comprueba la capacidad de dos o cuatro conexiones mediante bloqueos controlados.
- **Comparación.** Las cuatro rondas usan sondeo periódico, rápido, rápido y periódico. Cada serie prueba el testigo con admisión selectiva y FIFO y los comprobantes con FIFO y selectiva. Se emparejan ventanas de la misma ronda, registro, política y límite. Las dos distribuciones se alternan dentro de cada pareja. Cada combinación de límite y perfil ocupa una vez cada posición de la ronda.
- **Observación.** Las [sondas de la #54-BQ](issue-54-read-wait.md) miden la espera del cliente, HTTP, el recorrido dentro de Vapor y la adquisición independiente de una conexión. Las muestras de PostgreSQL cubren todas las sesiones del servidor de pruebas. Los eventos `transactionid` y `tuple` distinguen esperas por una transacción y por una tupla. Otras esperas de tipo `Lock` se contabilizan aparte. Las muestras miden ocupación y pueden observar la misma espera varias veces. No permiten identificar la consulta, la fila o el grupo causante.
- **Alcance.** Vapor y PostgreSQL 18.6 se ejecutan en el mismo equipo con datos ficticios. La comparación mantiene la tasa de llegadas y la distribución total entre cinco grupos. No mide otros retardos, el efecto de aumentar la población total de grupos ni la capacidad de un proveedor.

## Reproducción

Preparar el [laboratorio](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/`, ejecutar las 16 series en orden, sin otras pruebas de carga simultáneas.

```bash
set -eu
out=$(mktemp -d)
for entry in 1-4-clustered 1-4-spread 1-2-spread 1-2-clustered \
             2-2-spread 2-2-clustered 2-4-clustered 2-4-spread \
             3-4-spread 3-4-clustered 3-2-clustered 3-2-spread \
             4-2-clustered 4-2-spread 4-4-spread 4-4-clustered; do
  rest=${entry#*-}
  python3 recovery/ci_rehearsals.py selective-admission --leg "${entry%%-*}" \
    --link-ms 10 --generator reserved --read-wait --pool-size "${rest%%-*}" \
    --group-profile "${rest#*-}" > "$out/$entry.log"
  cat "$out/$entry.log" >> "$out/all.log"
done
python3 recovery/read_wait_report.py --compare-groups < "$out/all.log" > "$out/group-contention.csv"
```

El [exportador](../../server/recovery/read_wait_report.py) exige la secuencia completa, los controles de capacidad, las calibraciones y la conciliación de cada fase antes de escribir el CSV. Sin `--group-profile` se conserva el formato de las comparaciones anteriores.

## Lectura del CSV

El [CSV](issue-54-group-contention.csv) conserva las [columnas de la #54-BR](issue-54-pool-size.md#cómo-leer-el-csv) y añade las siguientes medidas por fase.

- `group_profile` y `cycles` identifican la asignación y el número de ciclos. `offered_per_group` es la demanda de lectura de cada uno de los cinco grupos. `min_group_ok` y `max_group_ok` son los extremos de las lecturas correctas por grupo.
- `writer_group_offered` y `writer_group_ok` son las lecturas previstas y atendidas en el grupo al que se dirige el alta del mismo ciclo. La espera en el cliente puede separar el envío real de las operaciones.
- `pg_lock_transactionid`, `pg_lock_tuple` y `pg_lock_other` suman `pg_lock`. Para calcular porcentajes de ocupación se divide entre `pool_size × pg_n`. Para la media de conexiones bloqueadas se divide entre `pg_n`.
- El p99 de lectura mide desde la llegada prevista hasta la validación de la respuesta, incluida la espera del cliente. Los descartes anteriores al envío se cuentan aparte. Las respuestas correctas de cancelación bajo presión conservan la baja ya aceptada. La cancelación efectiva de bajas preparadas se verifica por separado.

## Validación local

- Las 16 series completaron las 86 comprobaciones previstas en orden. Se verificaron 32 controles de capacidad. Las 64 ventanas sumaron 281.600 llamadas previstas y 255.565 respuestas correctas, incluidas 187.506 lecturas de las 197.120 programadas. Se recogieron 21.630 sondas de adquisición y 269.504 muestras de PostgreSQL.
- Se cotejaron las 256 filas con las series originales. La exportación repetida fue idéntica byte a byte. El ensayo corto y el control independiente de bloqueos pasaron 86 comprobaciones cada uno con el formato anterior.
- Pasaron 748 pruebas Python, incluidas 13 nuevas, en el árbol de trabajo y en la copia de CI con las revisiones fijadas de la #65 y la #66. Pasaron contrato, diseño, reparto de 21 y 29 ensayos, sintaxis de Bash, `actionlint` 1.7.12 y `git diff --check`.
- Se compiló Swift con las pruebas y dependencias fijadas. JWTKit mantiene el aviso sobre watchOS 8. La validación se limita a los ensayos locales descritos. Quedan fuera la suite Swift completa y la ejecución remota de CI.
