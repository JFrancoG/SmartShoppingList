# Smart List · Concentración de lecturas y recuperación · #54-BT

1 de enero de 2027 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#133](https://github.com/JFrancoG/SmartShoppingList/pull/133) en `1e90897`. Ensayo local independiente de la [#58](https://github.com/JFrancoG/SmartShoppingList/issues/58).

## Resultado y decisión

**Con cuatro conexiones, el primer nivel que incumplió el p99 de recuperación fue el 92,9 % de concentración**, con 13 de 14 lecturas del ciclo dirigidas al grupo de escritura. El último nivel que cumplió fue el 85,7 % (12 de 14). El cambio queda acotado entre esos dos niveles con este patrón de ráfagas y 10 ms de retardo añadido. No se midieron porcentajes intermedios.

- **Primeras señales.** Hasta el 71,4 % ningún p99 de recuperación superó 46 ms. Al 78,6 % el peor p99 llegó a 205 ms y al 85,7 % alcanzó 323 ms. Aún se cumplía el objetivo de 500 ms. Estos máximos corresponden a FIFO. Con admisión selectiva el máximo se mantuvo por debajo de 42 ms en esos dos niveles.
- **Incumplimiento.** Las 104 ventanas de los 13 niveles hasta el 85,7 % cumplieron el objetivo de lectura. Fallaron las 16 ventanas de los dos niveles superiores. El primer fallo, la primera mayoría y la mayoría sostenida coincidieron al 92,9 %, tanto en conjunto como por separado con FIFO y admisión selectiva. Se repitió con ambos registros y en las dos rondas.
- **Dos conexiones.** El p99 ya superó 500 ms al 0 % y siguió por encima en las 40 ventanas de los cinco niveles medidos. Con esta carga no se encontró un tramo inicial que cumpliese el objetivo. Excluir las lecturas del grupo de escritura deja cuatro grupos compartiendo la capacidad del mismo servidor.

Mantener dos conexiones como referencia de laboratorio. Cuatro ofrecen más margen con carga repartida. Los datos no justifican fijar el 85,7 % como límite de producción. Las cancelaciones se deterioran antes y el tiempo de respuesta varía entre ensayos. El siguiente paso recomendado es probar las mismas proporciones con distintos órdenes de llegada dentro de las ráfagas, sobre todo de 11 a 13 lecturas de 14. Así se podrá distinguir el efecto de la concentración del de la posición de cada lectura respecto a la escritura.

## Lecturas y operaciones de cuenta

Cada fila resume ocho ventanas. La mediana y el rango corresponden al p99 de lectura en recuperación. Las dos últimas columnas describen la presión previa, con 13.440 lecturas ofrecidas y 960 peticiones de cancelación por nivel. El [resumen completo](issue-54-read-concentration-summary.csv) separa las dos políticas.

| Conexiones | Lecturas en el grupo de escritura | Concentración | Ventanas que cumplen | Mediana del p99 | Rango del p99 | Lecturas sin enviar | Cancelación HTTP 200 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 0/14 | 0,0 % | 0/8 | 752,2 ms | 622,0–796,0 ms | 141 | 271 |
| 2 | 1/14 | 7,1 % | 0/8 | 753,2 ms | 642,6–811,0 ms | 185 | 273 |
| 2 | 2/14 | 14,3 % | 0/8 | 725,7 ms | 635,2–775,4 ms | 169 | 280 |
| 2 | 7/14 | 50,0 % | 0/8 | 854,4 ms | 809,8–878,0 ms | 1.527 | 261 |
| 2 | 14/14 | 100,0 % | 0/8 | 904,0 ms | 882,4–971,8 ms | 3.846 | 208 |
| 4 | 0/14 | 0,0 % | 8/8 | 39,4 ms | 39,1–39,9 ms | 0 | 570 |
| 4 | 1/14 | 7,1 % | 8/8 | 39,2 ms | 38,9–39,7 ms | 0 | 575 |
| 4 | 2/14 | 14,3 % | 8/8 | 39,3 ms | 31,3–39,5 ms | 0 | 595 |
| 4 | 3/14 | 21,4 % | 8/8 | 39,5 ms | 39,0–40,0 ms | 0 | 552 |
| 4 | 4/14 | 28,6 % | 8/8 | 39,3 ms | 38,9–40,5 ms | 0 | 592 |
| 4 | 5/14 | 35,7 % | 8/8 | 39,7 ms | 39,1–40,3 ms | 0 | 576 |
| 4 | 6/14 | 42,9 % | 8/8 | 39,4 ms | 38,6–39,8 ms | 0 | 583 |
| 4 | 7/14 | 50,0 % | 8/8 | 39,2 ms | 38,8–39,8 ms | 0 | 519 |
| 4 | 8/14 | 57,1 % | 8/8 | 39,4 ms | 39,2–40,1 ms | 0 | 445 |
| 4 | 9/14 | 64,3 % | 8/8 | 39,6 ms | 39,1–40,3 ms | 0 | 361 |
| 4 | 10/14 | 71,4 % | 8/8 | 40,1 ms | 39,0–45,9 ms | 0 | 345 |
| 4 | 11/14 | 78,6 % | 8/8 | 41,0 ms | 39,5–204,7 ms | 0 | 355 |
| 4 | 12/14 | 85,7 % | 8/8 | 40,2 ms | 39,5–322,7 ms | 0 | 360 |
| 4 | 13/14 | 92,9 % | 0/8 | 854,9 ms | 836,9–862,1 ms | 1.100 | 328 |
| 4 | 14/14 | 100,0 % | 0/8 | 863,1 ms | 828,6–875,7 ms | 1.465 | 319 |

### Qué cambió entre 12 y 13 lecturas con cuatro conexiones

- **Durante la presión**, el porcentaje de observaciones de conexión en espera de bloqueo subió del 47,34 % al 51,58 %. La espera media del cliente antes del envío entre las lecturas atendidas pasó de 171 a 766 ms. La duración HTTP media subió de 96 a 109 ms. Caducaron 1.100 lecturas antes de poder enviarse, frente a cero al nivel anterior.
- **Durante la recuperación**, el p99 de espera del cliente pasó de 10–235 ms a 742–787 ms. El p99 de HTTP pasó de 29–77 ms a 108–130 ms. La mayor parte de la demora ya estaba presente antes del envío. Los percentiles de cada tramo se calculan por separado y no se pueden sumar.
- **Disponibilidad inicial.** Las seis operaciones tuvieron un primer éxito en menos de dos segundos en las 160 ventanas y ninguna terminó con la ruta cerrada. Todas cumplieron el objetivo de lectura en carga normal y punta. En las ocho ventanas al 92,9 % con cuatro conexiones el p95 de recuperación quedó entre 162 y 195 ms, dentro del objetivo de 250 ms. Mirar solo el primer éxito o el p95 ocultaría el problema del p99.

Con dos conexiones y concentración cero, solo el 2,61 % de las observaciones correspondió a bloqueos, pero el 61,87 % correspondió a espera de replicación síncrona. Ambas conexiones estaban fuera de `idle` en el 86,1 % de las muestras. El muestreo incluye todas las operaciones y no permite atribuir una espera concreta a una consulta.

### Cancelaciones bajo presión con cuatro conexiones

Cada política recibe 480 peticiones por nivel. Las respuestas HTTP 200 preservan una baja ya aceptada. Las demás son HTTP 503. Se muestran algunos niveles para comparar la caída de disponibilidad con el umbral de recuperación.

| Concentración | FIFO, HTTP 200 | Selectiva, HTTP 200 | 503 de todas las operaciones de cuenta, ambas políticas |
| ---: | ---: | ---: | ---: |
| 14,3 % | 422 | 173 | 996 |
| 50,0 % | 350 | 169 | 1.358 |
| 64,3 % | 225 | 136 | 2.141 |
| 78,6 % | 223 | 132 | 2.130 |
| 85,7 % | 228 | 132 | 2.066 |
| 92,9 % | 204 | 124 | 2.181 |
| 100,0 % | 198 | 121 | 2.210 |

Al 64,3 % ya se atendían 361 de 960 peticiones de cancelación, frente a 595 al 14,3 %. En ambos niveles las ocho ventanas cumplieron el objetivo de recuperación de lecturas. El p99 de lectura por sí solo no garantiza disponibilidad para las bajas.

### Límites de la comparación

La [#54-BS](issue-54-group-contention.md) observó 3 de 16 recuperaciones correctas con cuatro conexiones al 100 %. Aquí fueron 0 de 8. Con dos conexiones al 14,3 % fueron 2 de 16 y 0 de 8 respectivamente. Se conserva cada muestra por separado. El cumplimiento de ventanas individuales puede variar aunque coincidan carga y configuración. Los porcentajes de este informe describen esta ejecución sintética y su secuencia de lecturas.

## Criterio fijado antes de medir

La concentración mide la **fracción de las 14 lecturas programadas por ciclo que consultan el grupo de escritura de ese ciclo**. Se calcula antes de los descartes del cliente. El grupo de escritura rota entre cinco grupos. El 100 % concentra cada ciclo por separado y el 0 % excluye al grupo de escritura solo de las lecturas de ese ciclo.

Para detectar el deterioro uso el [objetivo de lectura](issue-54-service-objectives.md) de 500 ms para el p99 en la fase de recuperación. Cada ventana tiene su propio p99 de lecturas correctas, desde la llegada prevista hasta la validación del resultado. Los descartes anteriores al envío y los HTTP 503 se contabilizan aparte. El p99 se compara antes del redondeo. Un valor de 500 ms exactos cumple.

- **Primer fallo** es el menor nivel medido con al menos un p99 superior a 500 ms.
- **Mayoría de fallos** empieza en el primer nivel que supera el límite en más de la mitad de sus ventanas. Se requieren cinco de ocho en conjunto o tres de cuatro por política.
- **Mayoría sostenida** empieza en el primer nivel con mayoría de fallos en ese nivel y en todos los superiores medidos. Se comprueba expresamente si hay retrocesos. Si solo ocurre en el último nivel, faltan puntos superiores para comprobar la continuidad.

Un fallo en el nivel cero indica que el problema ya está presente sin lecturas dirigidas al grupo de escritura. Cada porcentaje identifica un nivel observado. Los escenarios intermedios, otras secuencias de ráfagas y la concentración de la demanda real quedan fuera de la medición. La mediana de los p99 de ventana da contexto y no equivale al p99 de todas las solicitudes juntas.

## Diseño

- **Distribución.** Se usa la [carga de la #54-BS](issue-54-group-contention.md#método). En cada fase, cada grupo recibe la misma demanda prevista. Las escrituras y los reintentos idempotentes permanecen en el mismo grupo. Por cada incremento de un nivel se cambia el destino de una sola lectura por ciclo. Entre los cuatro grupos restantes hay como máximo una lectura de diferencia. Como cada grupo tiene su propio lector, el reparto también cambia qué sesión autentica las peticiones.
- **Posiciones.** El [generador](../../server/recovery/group_load.py) mueve las lecturas al grupo de escritura en el orden 5, 10, 2, 11, 4, 8, 3, 12, 6, 9, 1, 14, 7 y 13. Se numeran las lecturas de 1 a 14 en orden de programación. Los niveles 2 y 14 reproducen los destinos de los dos controles de la #54-BS. Se vuelven a medir en este ensayo.
- **Niveles.** Con cuatro conexiones se prueban los 15 niveles enteros de 0 a 14, con una resolución de 7,14 puntos porcentuales. Con dos se prueban 0, 1, 2, 7 y 14 porque la #54-BS ya mostraba problemas en 2 de 14. Los resultados con dos conexiones solo describen esos cinco niveles.
- **Orden.** La [primera ronda](../../server/recovery/read_concentration.py) intercala niveles altos y bajos con sondeo periódico. La segunda invierte el orden con sondeo rápido. Cada combinación se prueba con retardo en el testigo y en los comprobantes, con admisión selectiva y FIFO. El orden de las políticas se invierte entre registros. Las ocho ventanas por combinación comparten equipo y algunas comparten laboratorio. Son observaciones descriptivas. No permiten separar el efecto de la ronda del modo de sondeo.
- **Carga.** La carga normal, punta, presión y recuperación duran 20 segundos cada una y ofrecen 20, 60, 120 y 20 llamadas por segundo respectivamente. Cada ventana programa 4.400 llamadas, 3.080 de ellas lecturas. Bajo presión hay 1.680 lecturas y 120 peticiones de cancelación por ventana. Se conservan el generador reservado, el plazo de un segundo antes del envío y las 220 transacciones síncronas de control.
- **Garantías.** Se verifican la capacidad real mediante bloqueos, la calibración del enlace, el avance de ambos registros independientes, las barreras de cobertura y la conciliación de artículos y comprobantes. Se mantiene la confirmación síncrona con `remote_apply`. Se añaden 5 ms por sentido a la replicación lógica de un registro cada vez. PostgreSQL 18.6 y Vapor se ejecutan localmente con datos ficticios. El ensayo no mide un proveedor ni cambia el enrutamiento real.

## Reproducción

Preparar el [laboratorio](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/`, ejecutar sin otros ensayos de carga simultáneos.

```bash
set -eu
out=$(mktemp -d)
python3 recovery/read_concentration.py > "$out/plan"
while IFS=- read -r leg size n; do
  log="$out/$leg-$size-$n.log"
  python3 recovery/ci_rehearsals.py selective-admission --leg "$leg" --link-ms 10 \
    --generator reserved --read-wait --pool-size "$size" --group-profile "writer-$n" \
    </dev/null > "$log"
  cat "$log" >> "$out/all.log"
done < "$out/plan"
for kind in phases summary; do
  python3 recovery/read_wait_report.py --concentration "$kind" \
    < "$out/all.log" > "$out/issue-54-read-concentration-$kind.csv"
done
```

El [exportador](../../server/recovery/read_wait_report.py) valida las 40 series completas y su orden antes de emitir la cabecera. Los [datos por fase](issue-54-read-concentration-phases.csv) conservan las [columnas de la #54-BS](issue-54-group-contention.md#lectura-del-csv). El [resumen](issue-54-read-concentration-summary.csv) contiene una fila por nivel y límite de conexiones para cada política y para el conjunto. Las filas `all` ya incluyen `fair` (FIFO) y `selective` (selectiva).

Las columnas `first_breach`, `first_majority` y `sustained_majority_start` marcan los tres criterios en la escala de concentración. Un indicador sin ningún 1 significa que no se observó ese umbral. `recovery_target_met` comprueba el objetivo de lectura completo, incluidos éxito, p95 y primer éxito. Las columnas `cancel_*` describen las peticiones de cancelación bajo presión. Las bajas de esa fase ya están aceptadas. Un HTTP 200 confirma que se conserva su estado, sin revertirlo. La cancelación efectiva de bajas preparadas se verifica por separado.

## Validación local

- Las 40 series completaron las 86 comprobaciones previstas en orden. Se midieron 160 ventanas con 704.000 llamadas programadas y 658.829 respuestas correctas, incluidas 484.366 lecturas de 492.800 previstas. Se observaron 36.737 respuestas HTTP 503 y 8.434 descartes anteriores al envío, todos de lectura. Se recogieron 54.072 sondas de adquisición de conexión y 673.756 muestras de PostgreSQL.
- Se cotejaron las 640 filas por fase y las 60 filas de resumen con los informes originales. Las exportaciones repetidas coincidieron byte a byte. El ensayo corto y el control independiente de bloqueos pasaron 86 comprobaciones cada uno con el formato anterior.
- Pasaron 762 pruebas Python, incluidas 14 nuevas, tanto en el árbol de trabajo como en la copia preparada para CI con las revisiones fijadas de la #65 y la #66. Pasaron contrato, diseño, distribución de 21 y 29 ensayos, sintaxis de Bash, `actionlint` 1.7.12 y `git diff --check`.
- Compilación Swift con pruebas y dependencias fijadas. JWTKit mantiene el aviso sobre watchOS 8. Esta validación cubre los ensayos locales descritos. Quedan fuera la suite Swift completa y la CI remota.
