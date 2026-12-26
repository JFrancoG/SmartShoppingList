# Smart List · Capacidad, rendimiento y recuperación · #54-L

26 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#71](https://github.com/JFrancoG/SmartShoppingList/pull/71) en `f3271c5`.

## Alcance

Con 15.000 artículos adicionales, el segundo arranque verificado llegó entre **2,00 y 2,99 s** después de solicitar la parada del origen. El destino estaba preparado en la misma máquina. La cifra incluye un intento fallido deliberado. Hace falta otro ensayo en infraestructura representativa para decidir el alojamiento.

Se reconstruye el estado de tres migraciones usado como referencia de producción en [#54-K](issue-54-integrated-recovery.md). Los datos son sintéticos. Antes de la copia cifrada se añaden hogares con una cuenta, una sesión, tres tiendas y 50 artículos pendientes por tienda. Se conservan las cuentas y los tres artículos del escenario de control. Se comprueba el volumen inicial, el inventario de todas las tablas públicas, las bajas, la transferencia, la sesión revocada y los clientes tras dos arranques. La base recuperada debe seguir coincidiendo con el corte después de la carga.

## Reproducción

Desde `server/`, como usuario normal y con los [requisitos del laboratorio](../../server/recovery/README.md#repetir-el-ensayo). No se aceptan destinos externos. PostgreSQL solo escucha en sockets Unix privados. Vapor corre en memoria y el laboratorio se elimina al salir.

```bash
swift build --build-tests --force-resolved-versions --jobs 3
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py capacity
```

El último comando ejecuta el perfil pequeño de CI. Exige una línea `CAPACITY` con JSON agregado, la marca `PASS capacity small` y salida cero. Para repetir la serie local sin mezclar la salida de Swift con las mediciones, usar Bash y conservar solo las líneas de resultados.

```bash
set -eo pipefail
for n in 1 2 3; do
  for profile in small standard; do
    ./recovery/rehearse.sh --capacity-"$profile" | grep -E '^(CAPACITY |PASS capacity )'
  done
done
```

Los perfiles están acotados porque la copia y el cálculo de inventarios usan memoria proporcional a los datos. Una muestra ausente, una fase fuera de orden, una duración imposible, un recuento incorrecto o una respuesta inesperada invalidan el ensayo. Los cinco minutos del paso de CI limitan su ejecución. No hay un umbral de latencia acordado.

## Mediciones locales

macOS 27.3 arm64, Swift 6.4.4 Debug, Python 3.14.0 y PostgreSQL 18.7. Tres ejecuciones por perfil, alternadas con clústeres nuevos. Medianas por columna salvo intervalos indicados. Los totales se miden directamente con reloj monotónico. Las medianas de fases no tienen por qué sumar el total.

| Medida | small · 10 hogares | standard · 100 hogares |
|---|---:|---:|
| Artículos adicionales | 1.500 | 15.000 |
| Base antes de la copia, bytes | 9.041.599 | 13.375.167 |
| Copia cifrada, bytes | 80.402 | 1.064.410 |
| Base recuperada, bytes | 9.934.527 | 14.071.487 |
| WAL durante la carga, bytes | 459.520 | 450.672 |
| Copia y comprobación, ms | 51 | 174 |
| Antigüedad desde el inicio de la copia al parar, ms | 644 | 920 |
| Captura del corte, ms | 19 | 112 |
| Parada e intento fallido, ms | 527 | 647 |
| Restauración limpia y cotejo, ms | 92 | 218 |
| Arranque con migración a doce, ms | 174 | 190 |
| Reaplicación de bajas y preparaciones, ms | 59 | 227 |
| Prueba de rechazo y reversión, ms | 8 | 17 |
| Primera conciliación, ms | 13 | 97 |
| Segunda conciliación, ms | 13 | 98 |
| Dos arranques con clientes y cotejos, ms | 386 | 696 |
| Desde la restauración limpia hasta la segunda verificación, ms | 754 | 1.734 |
| Desde la parada hasta la primera verificación, ms | 1.087 | 2.087 |
| Desde la parada hasta la segunda verificación, ms | **1.274** | **2.380** |
| Intervalo de este último total, ms | 1.273–1.281 | 1.996–2.989 |

La copia incluye inventario, volcado, cifrado y lectura de control. La captura final precede a la parada. Los tiempos entre fases incluyen coordinación, apertura de procesos y verificaciones. El WAL es el avance del registro del clúster destino desde la creación del clon hasta comprobar el original al final. Incluye preparación y controles, además de las peticiones medidas. El tamaño de cada base se obtiene con `pg_database_size` y excluye el espacio adicional de otras bases, archivos y copias retenidas.

## Carga de la API

Sobre **un clon separado** se preparan usuarios autenticados con grupos independientes y 25 artículos por tienda. Se mide primero un cliente y después cuatro tareas concurrentes. Cada cliente ejecuta 25 ciclos de alta individual, reenvío del mismo lote y lectura de tiendas. Se exige HTTP 201 en ambas escrituras, idéntico cuerpo y un solo incremento. Fuera de la medición se comprueba que el artículo 51 recibe HTTP 409 con `pending_item_limit_reached` y quedan exactamente 50.

Cada ronda mide 75 o 300 peticiones. El rendimiento divide el total por el tiempo transcurrido de la ronda. Las latencias incluyen el cliente de prueba y, para las lecturas, la comprobación del recuento. Cada celda de latencia indica p50 / p95 en ms, por rango más próximo dentro de la ronda y mediana de las tres rondas correspondientes.

| Perfil | Clientes | Peticiones/s | Alta | Reenvío | Lectura | CPU Swift, ms | Pico RSS Swift, MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| small | 1 | 252 | 4,51 / 9,08 | 2,58 / 6,17 | 3,15 / 6,73 | 223 | 61,1 |
| small | 4 | 1.121 | 4,62 / 5,23 | 2,76 / 3,06 | 3,24 / 3,52 | 949 | 62,1 |
| standard | 1 | 176 | 5,66 / 12,72 | 3,11 / 7,06 | 3,84 / 8,39 | 250 | 61,1 |
| standard | 4 | 903 | 5,65 / 6,61 | 3,29 / 3,72 | 3,94 / 4,40 | 1.093 | 62,1 |

El JSON incluye también el máximo de cada operación. En el perfil mayor una lectura con un cliente llegó a 63,61 ms. La muestra es corta y la segunda ronda aprovecha cachés calientes. La CPU suma tiempo de usuario y sistema durante la ronda. El RSS máximo es acumulado desde el inicio del proceso Swift, incluido el cliente. Ambos excluyen PostgreSQL. Faltan red, TLS, tráfico sostenido, competencia por el mismo grupo, trabajadores y proveedores reales. Estas cifras no determinan usuarios simultáneos máximos ni memoria necesaria del servidor.

## Decisiones pendientes para alojamiento

- **Tiempo de recuperación (RTO)**. Acordar el tiempo máximo admisible de interrupción. Medir también detección, provisión, obtención de claves y copia externa, control del escritor único, reapertura y comprobación desde un cliente real. La marca `stop_to_verified` termina antes de reabrir tráfico.
- **Pérdida admisible (RPO)**. El corte requiere que el origen siga disponible y sin escrituras. Se conservaron las dos bajas y todos los cambios previstos hasta ese corte. La antigüedad de la copia no mide la pérdida ante una caída inesperada. El [testigo de #54-G](issue-54-independent-recovery.md) cubre las bajas. Queda acordar cuánto historial de compras y demás cambios se puede perder y contrastarlo con el último punto recuperable independiente.
- **Dimensionamiento**. Repetir con la distribución prevista de datos, concurrencia sostenida, límites de CPU y RAM del candidato, almacenamiento y rotación reales. Comparar percentiles, errores, CPU y memoria del conjunto, espacio libre y crecimiento de WAL con los objetivos acordados antes de elegir un plan. Este trabajo no modifica Railway ni activa servicios.
