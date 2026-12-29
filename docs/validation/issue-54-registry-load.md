# Latencia, saturación y disponibilidad con dos registros de bajas · #54-BA

29 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#113](https://github.com/JFrancoG/SmartShoppingList/pull/113) en `6c1315c`.

## Qué decisión permite tomar

El [presupuesto de alojamiento](issue-54-hosting-budget.md) contempla un testigo de bajas y un registro de comprobantes en máquinas independientes. El corte de uno de ellos debe impedir nuevas aceptaciones y la asignación de tareas. Un registro conectado pero lento plantea otro problema. El servidor puede seguir esperando su acuse y ocupar las conexiones que necesita para atender consultas.

El [ensayo](../../server/recovery/registry_load.py) reproduce ambos problemas con datos sintéticos, PostgreSQL 18, Vapor y HTTP 0.6 sobre sockets Unix privados. Usa dos laboratorios sucesivos. El primero interviene solo el testigo y el segundo solo los comprobantes. Se conserva el otro registro operativo. Cada ejecución promueve una réplica y verifica seis restauraciones físicas.

## Qué se comprueba

1. **Antes de promover.** Con `remote_apply` y `FIRST 3`, se bloquea la aplicación de la baja 3 en una sola tabla del suscriptor elegido. Se comprueba la espera del proceso de replicación en `pg_locks`, el avance del otro registro y el acuse de reproducción de la réplica física hasta el LSN observado. La réplica ya contiene la baja sin confirmar. El `COMMIT` de Vapor sigue en `SyncRep` y el socket permanece en silencio. Tras liberar el registro se pierde la respuesta, se promueve la réplica y se concilia la baja.
2. **Con los dos registros disponibles.** El promovido exige `FIRST 2 (loss_witness, loss_receipts)`. Se miden 20 transacciones que actualizan ambas tablas con sus mismos valores, se comprueba el avance de los dos orígenes y se cotejan los historiales. Se alternan las dos sesiones de la baja confirmada en 20 consultas.
3. **Durante la desconexión.** Se deshabilita la suscripción elegida. Las 20 consultas y el envío de la baja 4 deben devolver `503`, `service_unavailable` y `Retry-After: 1`. El desafío sigue disponible. El intento de reservar el trabajo ya confirmado falla con `P5401`, incluso tras reconectar. Solo después de comprobar el cambio de emisor, probar la aplicación síncrona de ambos y cotejar los historiales se renueva la admisión. La reserva de prueba debe funcionar y se revierte sin ejecutar una purga.
4. **Con una conexión libre.** Se vuelve a retrasar el mismo registro al aceptar la baja 4. Mientras su `COMMIT` espera, 20 consultas de sesión de la baja 3 deben responder `200` con `deletionAccepted=true`.
5. **Con las dos conexiones ocupadas.** La aceptación de la baja 4 retiene un bloqueo exclusivo. Una consulta privada del estado de la baja 3 solicita el mismo bloqueo en modo compartido y debe esperar. Se identifica al bloqueador con `pg_blocking_pids`. Se envían otras 20 consultas en sockets distintos. Durante al menos 250 ms ninguna de las 22 conexiones HTTP puede responder ni cerrarse. Se vuelven a comprobar ambas esperas y la ausencia de confirmación.
6. **Tras liberar el registro.** Se leen las respuestas por orden de disponibilidad. El estado privado y las 20 consultas de la baja 3 deben devolver `200`. El envío de la baja 4 recibe `503` aunque Vapor ya haya producido un `202` interno. Hasta la confirmación independiente se retienen sus señales y se rechaza la reserva con `P5403`. Al terminar se verifican dos comprobantes, cuatro sesiones y un único intercambio simulado por cuenta.

## Mediciones locales

Una ejecución en macOS arm64 con Swift 6.4.4 y PostgreSQL 18.6, usando la preparación local de CI, dio los siguientes resultados en milisegundos. La referencia y la caída se miden antes de la saturación. Cada columna identifica el registro sobre el que se intervino en ese laboratorio.

| Serie | Testigo p50 | Testigo p95 | Comprobantes p50 | Comprobantes p95 |
| --- | ---: | ---: | ---: | ---: |
| Transacción con ambos registros | 0,15 | 0,23 | 0,15 | 0,23 |
| Sesión con ambos disponibles · 20/20 HTTP 200 | 4,53 | 4,98 | 4,57 | 4,87 |
| Sesión con un registro desconectado · 20/20 HTTP 503 | 1,47 | 1,53 | 1,58 | 1,68 |
| Sesión con una conexión libre · 20/20 HTTP 200 | 4,77 | 5,44 | 4,69 | 6,21 |
| Sesión en cola · 20/20 HTTP 200 | 292,99 | 298,52 | 317,70 | 323,77 |

| Observación individual | Testigo (ms) | Comprobantes (ms) |
| --- | ---: | ---: |
| Pausa con las dos conexiones ocupadas | 255,02 | 255,35 |
| Espera observada del COMMIT | 461,53 | 467,08 |
| Envío de la baja pendiente · HTTP 503 | 581,74 | 598,21 |
| Estado de la baja anterior · HTTP 200 | 387,77 | 410,25 |
| Vaciado de las 22 peticiones | 42,95 | 62,83 |
| Readmisión verificada | 353,92 | 345,92 |

Cada serie contiene 20 observaciones. Se usa reloj monotónico y el percentil por rango más próximo, posición 19 para p95. La transacción incluye ambos cambios y el `COMMIT`. Los tiempos HTTP incluyen envío, espera y lectura de la respuesta. El mínimo, el p50, el p95 y el máximo quedan en los dos informes agregados `REGISTRY_LOAD`. El límite de cinco segundos por petición y la pausa mínima de 250 ms son controles del ensayo.

`sync_wait` mide desde la observación de `SyncRep` hasta iniciar el desbloqueo. Es una cota inferior de la espera. `drain` incluye la liberación y la lectura de las 22 respuestas. `readmission` comprende la reconexión, las pruebas de escritura y lectura en ambos registros, la renovación de la admisión y la comprobación de reservas y sesiones. El tiempo de detección de una caída externa queda fuera de esta medida.

## Reproducción

Desde `server/`, con el [entorno de recuperación](../../server/recovery/README.md) y un usuario sin privilegios, ejecutar lo siguiente.

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py registry-load
```

Para diagnóstico se puede usar `bash recovery/rehearse.sh --registry-load`. El [control de CI](../setup/ci.md#independent-deletion-registry-load--54-ba) exige las 64 marcas ordenadas y los dos informes completos. Rechaza muestras incompletas, tiempos imposibles, campos inesperados y una ejecución que solo cubra uno de los registros. Las [pruebas](../../server/recovery/test_registry_load.py) incluyen una respuesta anticipada y una conexión cerrada durante la pausa.

## Validación local

En la copia preparada con las revisiones fijadas de #65 y #66 pasaron las 64 comprobaciones con PostgreSQL 18.6 y 18.7, incluidas doce restauraciones físicas por versión. En el árbol de trabajo se verificaron también los ensayos de #54-AV (22 comprobaciones), #54-AW (27), #54-AX (28) y #54-AY (32) con 18.7.

Pasaron las 471 pruebas de recuperación tanto en la copia preparada como en el árbol de trabajo. También pasaron los validadores de contrato, diseño y reparto de ensayos, `actionlint` y `git diff --check`. El aviso conocido de [JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571) se mantiene. La ejecución remota de la #54-BA queda pendiente de publicación.

## Consecuencias para el alojamiento

Con una conexión libre, las 40 consultas de sesión de los dos escenarios respondieron mientras esperaba una baja. Al ocupar ambas, las 40 consultas de las dos ráfagas quedaron en cola hasta liberar el registro retrasado. En este caso, una sola consulta privada que compite por el bloqueo basta para ocupar la segunda conexión. La [#54-BB](issue-54-bounded-admission.md) ensaya una reserva para las consultas de sesión y un límite de espera sin aumentar las conexiones. Antes de fijar la capacidad del piloto, medir con una mezcla representativa de peticiones, límites de espera y capacidad reservada para comprobaciones de disponibilidad. Conservar la condición de confirmación independiente incluso bajo saturación.

El retraso se inyecta en la aplicación de cambios de PostgreSQL. Los procesos comparten una máquina y el servidor de pruebas fuerza un único bucle NIO. Quedan sin medir la latencia entre proveedores, el rendimiento sostenido, los cortes prolongados y la disponibilidad pública por HTTPS. El filtro HTTP pertenece al laboratorio. Todo el ensayo se ejecuta sin habilitar tráfico, modificar Railway ni contratar servicios.
