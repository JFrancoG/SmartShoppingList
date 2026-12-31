# Smart List · Espera de las lecturas y conexiones PostgreSQL bajo saturación · #54-BQ

31 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#130](https://github.com/JFrancoG/SmartShoppingList/pull/130) en `e547b13`. Laboratorio local independiente de la [#58](https://github.com/JFrancoG/SmartShoppingList/issues/58).

## Pregunta

En la [#54-BP](issue-54-load-generator.md), los 6.996 descartes del generador reservado fueron lecturas de compra. Duplicar los lectores empeoró el tiempo HTTP y la recuperación. ¿Qué ocurre desde que Vapor recibe una lectura de tiendas hasta que entrega su respuesta? ¿Hay conexiones disponibles durante ese intervalo?

## Resultado y decisión

**La saturación afecta a todo el recorrido de lectura.** Con retardo, la mayor parte del tiempo HTTP transcurre dentro de Vapor. Las esperas crecen antes de autenticar, durante la autenticación, durante la consulta de tiendas y al verificar la cobertura final. Al tardar más cada lectura, los ocho trabajadores de lectura permanecen ocupados y se acumula una segunda espera en el cliente.

La réplica promovida, el testigo y el registro de comprobantes son procesos locales de PostgreSQL 18.6. Se comparan 16 ventanas por perfil. Los intervalos muestran el mínimo y el máximo de los p95 por ventana en la fase de presión, con 120 llamadas/s, 84 de ellas lecturas.

| Indicador bajo presión | 0 ms añadidos | 10 ms añadidos |
| --- | ---: | ---: |
| Lecturas programadas | 26.880 | 26.880 |
| Descartadas antes de HTTP | 0 | 7.532 |
| Correctas | 26.880 | 19.348 |
| Espera del cliente, p95 | 10,22–10,32 ms | 995,31–997,36 ms |
| HTTP completo, p95 | 17,93–18,46 ms | 150,49–171,97 ms |
| Dentro de Vapor, p95 | 17,07–17,51 ms | 149,86–171,25 ms |
| Adquisición independiente de conexión, p95 | 5,12–6,15 ms | 37,53–49,33 ms |
| Ambas sesiones fuera de `idle` | 4.844/16.843 (28,76 %) | 14.770/16.839 (87,71 %) |
| Ambas en `SyncRep` | 0/16.843 | 2.610/16.839 (15,50 %) |
| Observaciones de conexión en `SyncRep` | 110/33.686 (0,33 %) | 16.318/33.678 (48,45 %) |
| Observaciones de conexión en `Lock` | 1.235/33.686 (3,67 %) | 6.520/33.678 (19,36 %) |

Todos los descartes correspondieron a lecturas bajo presión, 3.700 con retardo en el testigo y 3.832 con retardo en los comprobantes. Hubo 3.665 con sondeo periódico y 3.867 con rápido. Se mantuvo la señal con ambos órdenes. El p95 de las transacciones síncronas de control de cada ventana pasó de 0,71–0,93 ms a 12,94–15,39 ms. La combinación de `SyncRep`, bloqueos y demora de adquisición es coherente con conexiones retenidas más tiempo bajo replicación síncrona. Las muestras abarcan todas las operaciones del servidor y no identifican la causa exacta de cada espera.

### Reparto del tiempo HTTP

Medias por lectura atendida bajo presión, ponderadas por el número de éxitos de cada ventana. Se calculan con las sumas antes de redondear. El tiempo de adquisición de la sonda se analiza aparte.

| Tramo | 0 ms añadidos | 10 ms añadidos |
| --- | ---: | ---: |
| Cobertura inicial y entrada a la ruta | 4,74 ms | 42,12 ms |
| Autenticación | 1,78 ms | 38,48 ms |
| Página de tiendas | 5,31 ms | 38,43 ms |
| Comprobación final | 3,50 ms | 18,96 ms |
| Total medido dentro de Vapor | 15,32 ms | 137,99 ms |
| Resto del intervalo HTTP | 0,86 ms | 0,67 ms |

Con 10 ms añadidos, el tramo de la página representa aproximadamente el 28 % del tiempo interno. Atribuir los 138 ms medios a su consulta SQL sobreestimaría el tiempo de esa consulta. Hay varias adquisiciones de conexión a lo largo del recorrido y la transacción conserva una conexión mientras trabaja.

### Recuperación y siguiente paso

En carga normal y punta todas las ventanas cumplieron el [objetivo de lectura](issue-54-service-objectives.md). Con 10 ms bajo presión, hubo 4.579 respuestas 503 en las operaciones de cuenta, frente a 1.338 sin retardo. Las cancelaciones correctas de bajas ya aceptadas bajaron de 1.197 a 366 de 1.920. Son comprobaciones del estado `accepted`.

Tras retirar la presión, las seis operaciones volvieron a responder en un máximo de 1.352 ms. Con retardo se atendieron las 4.480 lecturas de recuperación, pero el p99 desde la llegada programada hasta validar la respuesta fue de 867–938 ms frente al límite de 500 ms en las 16 ventanas. El p95 superó 250 ms en 15 de ellas. Sin retardo el p99 fue de 23–26 ms. Un primer éxito dentro de dos segundos no basta para considerar recuperada la latencia.

**Siguiente ensayo recomendado.** Comparar dos y cuatro conexiones por bucle con la misma mezcla, el mismo generador y las mismas garantías de cobertura y durabilidad. Medir a la vez descartes, latencia de adquisición, esperas por bloqueo, p99 de recuperación y disponibilidad de bajas. Un aumento de concurrencia podría trasladar la espera a bloqueos de fila. Se conserva el límite actual hasta comprobarlo.

Las sondas generan trabajo adicional. Las 7.532 lecturas descartadas en esta ejecución y las 6.996 de la #54-BP corresponden a corridas distintas. La diferencia no aísla el coste de observar. Estas cifras locales no dimensionan un alojamiento ni sustituyen la [medición entre servidores](issue-54-host-latency.md).

## Recorrido de una lectura

La ruta real [GET de tiendas](../../server/Sources/SmartShoppingListServer/Shopping/ShoppingRoutes.swift) comparte las dos conexiones del laboratorio con las escrituras, las operaciones de cuenta y los sondeos de disponibilidad. El [servidor de pruebas](../../server/Tests/SmartShoppingListServerTests/DeletionPromotionHTTP.swift) usa un bucle de eventos y el [límite existente](../../server/Tests/SmartShoppingListServerTests/IntegratedRecovery.swift) de dos conexiones por bucle. Las lecturas de tiendas pasan por las comprobaciones de cobertura sin ocupar el turno reservado a las bajas.

| Tramo | Qué se mide dentro de Vapor |
| --- | --- |
| `before` | Desde la entrada en el control de cobertura hasta el inicio de la autenticación. Incluye dos consultas de cobertura y el encaminamiento. |
| `auth` | La [autenticación de sesión](../../server/Sources/SmartShoppingListServer/Identity/AppleAuthenticationService.swift), que vuelve a consultar la sesión antes de devolver el usuario. |
| `page` | Parámetros, [transacción de consulta](../../server/Sources/SmartShoppingListServer/Shopping/ShoppingPages.swift) y construcción de la respuesta. Incluye el [bloqueo compartido de cuenta](../../server/Sources/SmartShoppingListServer/AccountDeletion/AccountTransaction.swift), el [bloqueo de la fila del grupo con FOR UPDATE](../../server/Sources/SmartShoppingListServer/Shopping/ShoppingService.swift), pertenencia, capacidad, datos, recuentos y confirmación de la transacción. |
| `after` | Desde la devolución de la ruta hasta terminar la comprobación final de cobertura. |

El [observador](../../server/Tests/SmartShoppingListServerTests/ReadWait.swift) usa un reloj monotónico y guarda los instantes de autenticación en la petición correspondiente. El servidor de pruebas entrega solo duraciones en nanosegundos por el socket privado. Cada lectura atendida se concilia individualmente. `server` suma los cuatro tramos y `outside` es el resto del intervalo HTTP, incluida la conexión, el procesamiento fuera de esos tramos y la recepción del cuerpo. La espera del generador (`wait`) termina antes de HTTP. Los descartes carecen de duración HTTP y de tiempos internos.

## Qué miden las sondas

- **Adquisición de conexión.** Aproximadamente cada 237 ms, el cliente del laboratorio pide al mismo servidor que llame a `withConnection`. El reloj mide desde la solicitud a Fluent hasta entrar en su cierre. Se devuelve la conexión inmediatamente sin enviar SQL. Incluye la planificación del bucle de eventos. Es una muestra independiente de la espera para entrar en el grupo. Restar su p95 al de una lectura mezclaría poblaciones distintas.
- **Actividad de PostgreSQL.** Cada 19 ms, una conexión aparte de solo lectura al escritor promovido consulta `pg_stat_activity` en autocommit. El [muestreo](../../server/recovery/read_wait.py) exige exactamente dos sesiones cliente `deletion_lab` de la base del ensayo. Excluye la propia sonda, los demás clientes y los procesos de replicación. No recoge texto SQL, parámetros ni identificadores.
- **Denominadores.** Hay `pg_n` fotografías y `2 × pg_n` observaciones de conexión por fila. `pg_both_busy` cuenta fotografías sin conexiones en estado `idle`, incluidas las pausas dentro de una transacción. `pg_both_sync` cuenta fotografías con ambas en `SyncRep`. Cada conexión se clasifica una vez como inactiva, inactiva en transacción, activa en espera de replicación síncrona, activa en espera de bloqueo u otra actividad. Una sesión `idle` puede seguir prestada al código. La vista no indica qué petición utiliza cada conexión.
- **Cobertura.** Se omiten los intervalos perdidos y las observaciones que cruzan el límite de fase. El informe exige al menos el 70 % de la cadencia prevista en cada fase para ambas sondas. Las lecturas se agrupan por la llegada prevista, incluso si terminan en la fase siguiente. Las sondas se agrupan por el momento de observación. Los porcentajes de estados describen muestras, sin equivalencia directa con uso de CPU ni con una fracción exacta de tiempo de cada lectura.

## Control independiente de la sonda

Después de las series sostenidas se ejecutó el [control de bloqueos](../../server/recovery/read_control.py) en un ensayo corto separado. Una transacción del laboratorio bloqueó filas de dos grupos sintéticos distintos. Se envió una lectura y después la segunda. Otra conexión verificó que el bloqueador de cada sesión era esa transacción mediante `pg_blocking_pids`. Con las dos lecturas pendientes se mantuvo el bloqueo al menos 250 ms tras enviar la sonda. Se liberaron las filas mediante reversión y se comprobó el contenido de ambas tiendas.

| Laboratorio | Adquisición con una lectura bloqueada | Con dos bloqueadas | Tras liberar | Menor tiempo de página de las dos lecturas |
| --- | ---: | ---: | ---: | ---: |
| Testigo | 0,032 ms | 263,994 ms | 0,017 ms | 276,868 ms |
| Comprobantes | 0,024 ms | 268,704 ms | 0,037 ms | 278,806 ms |

El control confirma que la sonda compite por las conexiones que utilizan las lecturas y que el tramo de página registra un bloqueo de fila conocido. En las series sostenidas, la categoría `Lock` puede incluir otros bloqueos.

## Diseño y reproducción

Se conservan los [24 trabajadores reservados](issue-54-load-generator.md#diseño), ocho para lecturas. Cada ventana programa 4.400 llamadas, 3.080 de ellas lecturas, en cuatro fases de 20 segundos a 20, 60, 120 y 20 llamadas/s. Se repiten las dos políticas de admisión con el testigo y con el registro de comprobantes. Se añade retardo a una sola suscripción lógica por laboratorio, con 0 o 5 ms por sentido. El control de 0 ms conserva el intermediario. El orden de sondeo es periódico, rápido, rápido, periódico. Cada retardo va primero una vez con cada sondeo.

Preparar el [laboratorio](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/`, ejecutar sin otras cargas simultáneas. Mantener los informes temporales fuera del repositorio.

```bash
set -eu
out=$(mktemp -d)
for entry in 1-10 1-0 2-0 2-10 3-10 3-0 4-0 4-10; do
  python3 recovery/ci_rehearsals.py selective-admission --leg "${entry%%-*}" \
    --link-ms "${entry#*-}" --generator reserved --read-wait > "$out/$entry.log"
  cat "$out/$entry.log" >> "$out/all.log"
done
python3 recovery/read_wait_report.py < "$out/all.log" > "$out/read-wait.csv"
python3 recovery/ci_rehearsals.py selective-admission --read-control > "$out/control.log"
grep '^READ_CONTROL ' "$out/control.log"
```

El [exportador](../../server/recovery/read_wait_report.py) comprueba las ocho series completas antes de escribir la cabecera. El [CSV](issue-54-read-wait.csv) contiene una fila por ventana y fase. Los tiempos se expresan en milisegundos. Para calcular medias ponderadas se dividen las sumas por las lecturas correctas o, en el caso de la sonda de conexión, por `checkout_n`. Los campos de ventana `link_p95_ms`, `writes_n`, `writes_p95_ms`, `checks`, `closed_end` y `recovery_all_ms` se repiten en sus cuatro filas y solo se cuentan una vez. No se suman percentiles.

## Validación local

- Las ocho series sostenidas pasaron las 86 comprobaciones y los ocho informes por ejecución. Se cotejaron 140.800 llamadas programadas, 98.560 lecturas previstas, 91.028 lecturas medidas, 10.812 adquisiciones de conexión y 134.751 muestras de actividad. El CSV de 128 filas se reprodujo byte a byte.
- El control independiente pasó las 86 comprobaciones y 14 informes. El ensayo corto ordinario conservó las 86 comprobaciones y los 12 informes anteriores sin métricas adicionales.
- Pasaron 718 pruebas Python en el árbol de trabajo y otras tantas en la copia preparada con las revisiones fijadas de #65 y #66. Las [20 pruebas nuevas](../../server/recovery/test_read_wait.py) cubren tiempos, límites de fase, ocupación, bloqueos y rechazo de evidencia parcial. También pasaron contrato, diseño, reparto de 21 y 29 ensayos, `actionlint`, sintaxis Bash y `git diff --check`.
- Compilación Swift de pruebas y ejecución de los casos del laboratorio con el [aviso conocido de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571). La revisión de estilo de los cambios en los dos archivos Swift no encontró incidencias. La única sugerencia automática corresponde a una firma previa con un cierre asíncrono que se conserva. Sin cambios en el código de producción, en Railway ni en servicios contratados. La suite general Swift y la CI remota quedan fuera de esta validación.
