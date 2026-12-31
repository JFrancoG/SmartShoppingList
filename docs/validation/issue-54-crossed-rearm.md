# Smart List · Reapertura sostenida en ambos órdenes · #54-BM

31 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#126](https://github.com/JFrancoG/SmartShoppingList/pull/126) en `8b469da`. Laboratorio local con PostgreSQL, Vapor y datos sintéticos, independiente de la [#58](https://github.com/JFrancoG/SmartShoppingList/issues/58).

## Preguntas del ensayo

En la [#54-BJ](issue-54-fast-rearm.md) la variante rápida atendió 360 de 360 consultas de estado en punta. Cada ventana tenía solo 90 consultas. Además, uno de los 101 cierres rápidos carecía de respuesta asociada. Aquí comprobamos si mejora la disponibilidad con muestras mayores en los dos órdenes de ejecución, cuánto cuesta adelantar sondeos y qué se observa cuando el supervisor no aprovecha una respuesta.

## Resultados locales

**La variante rápida alcanzó el objetivo de estado en punta en las ocho ventanas, en ambos órdenes.** Atendió 960/960 consultas frente a 899/960 con la estrategia periódica. La diferencia se repitió con ambos registros y políticas de admisión. Los 61 rechazos de la referencia procedieron del proxy, 32 por mutación activa y 29 por solapamiento. En las ventanas rápidas el p99 de esas consultas estuvo entre 10,51 y 15,14 ms.

| Serie | Estado en punta | Ventanas que cumplen el objetivo de estado en punta | Cancelaciones atendidas bajo presión | Cierres con respuesta aprovechada / completos | Sondeos |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 · Periódica | 454/480 | 0/4 | 292/480 | 119/120 | 5.130 |
| 2 · Rápida | 480/480 | 4/4 | 293/480 | 134/137 | 5.538 |
| 3 · Rápida | 480/480 | 4/4 | 288/480 | 137/137 | 5.593 |
| 4 · Periódica | 445/480 | 0/4 | 299/480 | 161/164 | 5.425 |

**Tiempo de cierre.** El p95 desde la respuesta aprovechada hasta la reapertura estuvo entre 8,46 y 9,87 ms en las ventanas rápidas y entre 116,27 y 135,05 ms en las periódicas. Esta medida deja fuera siete cierres con aviso tardío, cuatro periódicos y tres rápidos. En la serie 2 los tres casos se concentraron en comprobantes con admisión selectiva. Allí el p95 del cierre completo fue 116,82 ms, frente a los 9,69 ms medidos desde las respuestas aprovechadas. En las otras siete ventanas rápidas el p95 completo estuvo entre 13,74 y 19,06 ms. Ningún cierre quedó abierto al final. No hubo cierres clasificados como aviso ausente, rechazado o ambiguo en las series medidas. Las pruebas sintéticas cubren esas categorías. No se puede reclasificar retrospectivamente el caso de la #54-BJ.

**Coste observado.** Se contaron 11.131 sondeos rápidos, incluidos 542 adelantados, frente a 10.555 periódicos (+5,5 %). La cota inferior de consultas SQL subió de 31.125 a 32.934 (+5,8 %) y el tiempo acumulado de sondeo de 51,95 a 54,72 segundos (+5,3 %). La cota usa los recorridos SQL conocidos de cada respuesta de disponibilidad. El tiempo acumulado incluye esperas. Quedan por medir CPU y tráfico entre máquinas.

**Bajo presión**, la variante rápida atendió 1.619/1.920 consultas de estado frente a 1.616/1.920. Las cancelaciones atendidas bajaron de 591 a 581 sobre 960. FIFO atendió las 480 que recibió por estrategia. Con admisión selectiva la comparación fue 111 frente a 101 y la diferencia cambió de signo según el orden. Se trata de cancelaciones sobre bajas ya aceptadas que conservan su estado. Las cuatro series sumaron 70.400 peticiones sin llegadas perdidas. Todas las operaciones volvieron a registrar éxito en menos de 672 ms tras retirar la presión.

**Decisión.** Mantener la referencia periódica y evaluar la estrategia rápida con latencia entre procesos independientes. Antes de elegir política, volver a comprobar las cancelaciones bajo presión y el coste de los sondeos. En cada estrategia 112 de las 192 combinaciones de ventana, fase y operación quedaron con muestra insuficiente para valorar su propio objetivo. El resultado de estado en punta no se extiende a esas combinaciones ni acredita disponibilidad en producción.

## Diseño

| Serie | Orden de comparación | Sondeo | Ventanas |
| --- | --- | --- | --- |
| 1 | Primero periódico | Periódico | Testigo con selectiva y FIFO, comprobantes con FIFO y selectiva |
| 2 | Primero periódico | Rápido | Mismo recorrido |
| 3 | Primero rápido | Rápido | Mismo recorrido |
| 4 | Primero rápido | Periódico | Mismo recorrido |

Cada serie usa dos laboratorios desechables independientes, con promoción y cortes provocados en un registro diferente. Cada ventana combina uno de esos registros, una política de admisión y una estrategia de sondeo. Se conservan las llegadas programadas de la [#54-BH](issue-54-service-objectives.md). Las cuatro fases duran 20 segundos cada una, a 20, 60, 120 y 20 peticiones por segundo. En cada ventana se ofrecen 4.400 peticiones, incluidas 120 consultas de estado en punta. Se usan cinco hogares para repartir 220 altas, con 44 por hogar más el elemento inicial para reintentos. Se conservan los cuatro hogares del perfil de 15 segundos.

La comparación es entre ventanas equivalentes dentro del mismo orden. Las ejecuciones ampliadas se realizan en serie, fuera de la CI breve. No se combinan muestras de distintos registros para decidir si una ventana alcanza su objetivo. Para estado en punta se exigen al menos 100 éxitos, 99 % de respuestas correctas, p95 de hasta 500 ms y p99 de hasta 1.000 ms. Con 120 llegadas, dos fallos bastan para incumplir. La fase de presión caracteriza la saturación. Tras ella se mide también si cada operación vuelve a tener éxito en dos segundos.

## Qué sabe el proxy

El [supervisor](../../server/recovery/fast_rearm.py) distingue los cierres que empiezan por una mutación activa o solapada con el sondeo. La estrategia periódica observa las respuestas y conserva la espera de 50 ms. La rápida puede adelantar hasta dos sondeos. En ambas hacen falta dos comprobaciones válidas de la misma generación. Una respuesta 2xx por sí sola nunca abre el tráfico. El ensayo conserva la pérdida de cobertura entre los dos sondeos y la comprobación de que la solicitud no se reenvía.

Durante cada ventana ampliada, el proxy conserva en memoria los intervalos de reenvío de las operaciones potencialmente modificadoras y el resultado HTTP. En esta carga se reenvían cancelaciones sobre bajas aceptadas. El instante de respuesta corresponde al momento en que el proxy la registra bajo el bloqueo de la ruta. Al terminar la ventana se clasifican los cierres elegibles una sola vez.

| Columna del [CSV](issue-54-crossed-rearm.csv) | Interpretación |
| --- | --- |
| `hint_used` | El supervisor registró una respuesta correcta mientras esperaba, incluida una recibida durante el sondeo fallido. En periódico sirve de referencia temporal. |
| `hint_late` | Una única respuesta correcta de una petición solapada llegó cuando el supervisor ya había dejado de esperar. |
| `hint_rejected` | La única respuesta solapada fue un rechazo de Vapor. Las peticiones rechazadas localmente por el proxy nunca se reenviaron. |
| `hint_absent` | El supervisor no registró un aviso aprovechable ni se encontró una respuesta solapada con el sondeo inicial. |
| `hint_ambiguous` | Hay varios candidatos o una respuesta coincide con más de un cierre. Se evita atribuirle una causa única. |

La suma de las cinco columnas se contrasta con los cierres por mutación y solapamiento, no con todos los sondeos fallidos. Los demás motivos de retirada se incluyen en el total de cierres. Los intervalos indican coincidencia temporal, sin identificar la transacción interna. Un fallo de transporte durante la carga invalida la ejecución. Los casos de respuesta perdida se prueban aparte. El informe excluye identificadores, instantes individuales y contenido de peticiones.

`closure` mide desde el cierre hasta la reapertura. `after` solo mide desde una respuesta aprovechada hasta la reapertura. Puede ser mayor que el cierre si la respuesta llegó durante el sondeo fallido. Un cierre pendiente al final se cuenta en `closed_end` y no recibe una duración inventada. Los percentiles de distintas ventanas se publican por separado.

## Reproducción

Preparar el [entorno de recuperación](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/`, ejecutar en orden con el mismo equipo y sin otros ensayos de carga simultáneos.

```bash
set -eu
out=$(mktemp -d)
for leg in 1 2 3 4; do
  python3 recovery/ci_rehearsals.py selective-admission --leg "$leg" > "$out/$leg.log"
  python3 recovery/service_objectives.py --leg "$leg" < "$out/$leg.log" > "$out/$leg.csv"
done
cat "$out/1.log" "$out/2.log" "$out/3.log" "$out/4.log" |
  python3 recovery/rearm_comparison.py --crossed > "$out/comparison.csv"
```

El [validador](../../server/recovery/service_objectives.py) exige las cuatro ventanas de cada serie, los recuentos por operación, el desglose de rechazos y la conciliación de avisos. El [exportador](../../server/recovery/rearm_comparison.py) rechaza las series incompletas, repetidas, fuera de orden o mezcladas con perfiles de otra duración antes de emitir filas. Los CSV auxiliares ofrecen 96 filas por serie. El CSV resumido contiene 16 filas en orden de ejecución. Las opciones anteriores `--sustained` y `--sustained --fast-rearm` mantienen el perfil de 15 segundos. El paso breve de CI sigue ejecutando ambas estrategias y conserva su límite de siete minutos.

## Validación local

- Las cuatro series pasaron con 86 marcas ordenadas y ocho informes cada una. Se descartó una ejecución preliminar por un error de validación de categorías, corregido antes de empezar la serie 1. Se volvieron a validar las 384 filas por operación frente al [CSV comparativo](issue-54-crossed-rearm.csv) y se comprobó su reproducción byte a byte desde las mismas mediciones.
- El ensayo breve pasó con 1.760 peticiones, 86 marcas y doce informes. En ambos laboratorios se mantuvo el bloqueo al perder la cobertura entre sondeos. Se usó PostgreSQL 18.6 compilado con el archivo y la suma de CI. La compilación de pruebas Swift terminó con el aviso conocido del manifiesto de [JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571).
- Pasaron 644 pruebas Python en el árbol de trabajo y en la copia preparada con los ensayos fijados de #65 y #66. Las [14 pruebas nuevas](../../server/recovery/test_crossed_rearm.py) cubren la llegada tardía de una respuesta HTTP, la pérdida de cobertura, las atribuciones ambiguas, la carga prevista, el orden y el rechazo de informes incompletos.
- Pasaron contrato, diseño, reparto de 21 y 29 ensayos, `actionlint`, sintaxis Bash y `git diff --check`. Se ejecutaron las pruebas Swift específicas del laboratorio. La suite general Swift y la CI remota quedan fuera de esta validación.
