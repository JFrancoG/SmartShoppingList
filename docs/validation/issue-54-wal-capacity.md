# Capacidad y coste del archivado WAL durante 14 días · #54-AP

27 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#101](https://github.com/JFrancoG/SmartShoppingList/pull/101) en `f2c0294`.

## Decisión para el piloto

Los **100 GB por depósito** de [#54-X](issue-54-hosting-capacity.md) dejan alrededor de 1 GB libre con el perfil mixto y la pequeña copia diaria de este laboratorio. Para ese perfil probaría **124 GB por depósito** si se quiere conservar un 20 % libre durante el relevo de copias. Con bases diarias de 1 GB subiría a 143 GB. Son hipótesis para validar con un volumen representativo antes de contratar.

| Carga sintética cada 4 min | Segmentos en 14 días | WAL cifrado por depósito | Total por depósito | Margen sobre 100 GB | Cuota con reserva | Almacenamiento mensual de ambos depósitos |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Baja | 5.054 | 84,79 GB | 84,86 GB | +15,14 GB | 107 GB | 2,73 € |
| Mixta | 5.894 | 98,89 GB | 98,95 GB | +1,05 GB | 124 GB | 3,18 € |
| Alta | 10.094 | 169,35 GB | 169,42 GB | −69,42 GB | 212 GB | 5,44 € |

La tabla proyecta la última muestra local de PostgreSQL 18.6. Usa GB decimales y la [tarifa editable de #54-X](../../server/recovery/hosting_costs.py) de 0,01606 €/GB al mes antes de impuestos. El coste mensual supone una ventana llena estable en cada depósito y se calcula sobre los bytes ocupados. Solo el WAL costaría 2,72 €, 3,18 € y 5,44 € respectivamente. Quedan fuera las solicitudes, transferencias, versiones adicionales, mínimos de facturación, máquinas, otros entornos y trabajo de operación. La referencia de precio no es una oferta actualizada.

## Qué se ha medido

1. Reutilizar [#54-Y](issue-54-point-in-time-recovery.md) con datos ficticios. El cliente Swift usa el origen en loopback. Las herramientas de recuperación acceden por sockets privados. Verificar una copia física con `pg_verifybackup`, cifrarla y comprobarla en los dos depósitos junto con su historial.
2. Entre los cambios de artículos a `Pan` y `Arroz`, generar seis transacciones por perfil. La baja actividad escribe solo la marca. La carga mixta añade 4 MiB en cinco transacciones y 20 MiB en la sexta. La alta añade 20 MiB cada vez. Se usan mensajes lógicos de prueba para controlar el volumen, sin asociarlo a un número de compradores.
3. Por transacción, medir los bytes entre posiciones WAL antes del cierre forzado y contar los segmentos completos que se publican. Las muestras de 112 y 4.206.984 bytes ocuparon un segmento cada una. La de 21.034.536 bytes ocupó dos. Cada fichero WAL cifrado mide 16.777.244 bytes, incluidos 28 bytes de cifrado autenticado. Comprobar el contenido de cada par de segmentos.
4. Perder el origen, un depósito y la clave activa. Recuperar la clave desde custodia. Rechazar la falta y la corrupción del segmento 17 y un historial incompleto de bajas. Restaurar en aislamiento el último cambio archivado y el instante anterior a las ráfagas. Verificar la posición reproducida, los artículos, las bajas y la cuenta de control.

| PostgreSQL | Base diaria de referencia cifrada | Segmentos de la cadena física | WAL antes del cifrado | Puntos recuperados |
| --- | ---: | ---: | ---: | ---: |
| 18.6 | 4.845.656 bytes | 28 | 448 MiB | 2 |
| 18.7 | 4.871.576 bytes | 28 | 448 MiB | 2 |

## Cómo se proyecta la ventana

El [modelo](../../server/recovery/wal_capacity.py) repite cada serie de seis observaciones hasta completar los 5.040 intervalos de la [vigilancia de #54-Z](issue-54-wal-coverage.md). Suma una base diaria del tamaño elegido, su historial y un segmento adicional por el cierre de la copia. La proyección baja parte de 5.040 segmentos de vigilancia y añade 14 por las copias. El volumen diario real dependerá también de los cambios y de la frecuencia de las copias.

PostgreSQL calcula con `pg_walfile_name` el nombre correspondiente a cada posición proyectada. El verificador recorre en orden las tres cadenas, incluidos los cambios de fichero lógico cada 256 segmentos. Rechaza huecos, repeticiones, otra línea temporal y extremos incorrectos. La proyección valida la numeración de miles de segmentos, sin escribir sus contenidos. La restauración física se limita a una muestra de entre 17 y 64 segmentos en la primera línea temporal. Los ensayos cortos conservan su límite de 16.

El informe registra el primer intervalo que alcanza el 80 % de la cuota y el primero que la agota, numerados desde 1. En carga alta se alcanzan en los intervalos 2.380 y 2.975, durante los días 7 y 9. El margen sigue calculándose incluso si es negativo. Para dimensionar la cuota con reserva se suma al total la siguiente base, su historial y un segmento, se divide entre 0,8 y se redondea hacia arriba a GB enteros. Es una propuesta local. No se envían alertas ni se cambia la admisión de escrituras.

## Repetición

Seguir la [preparación local](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/`, como usuario normal, con los binarios de PostgreSQL 18 en `PATH` y espacio para las dos copias y la restauración, ejecutar en Bash

```bash
set -eo pipefail
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
report=$(mktemp)
python3 recovery/ci_rehearsals.py wal-capacity | tee "$report"
python3 recovery/wal_capacity.py --base-bytes 1000000000 < "$report"
python3 recovery/wal_capacity.py --gb 150 --eur-gb-month 0.02 < "$report"
```

El [control de CI](../setup/ci.md#recovery-checks) exige seis marcas ordenadas y un único informe de cada tipo, `PITR` y `WAL_CAPACITY`. Contrasta los tamaños con la restauración y recalcula los totales y umbrales. Para diagnosticar un fallo del proceso Swift, ejecutar `bash recovery/rehearse.sh --wal-capacity`.

## Validación y límites

En macOS arm64 con Swift 6.4.4 pasaron los seis controles en PostgreSQL 18.6 y 18.7. En 18.6 pasaron las siete regresiones de recuperación puntual, cobertura, rotación, promoción, rotación entre líneas temporales, protección de escrituras y retención coordinada. Pasaron 321 pruebas Python sin omisiones. La suite ordinaria de Swift informó de 229 pruebas en 14 suites y 18 omisiones condicionales. Persiste el [aviso conocido de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571). Queda pendiente la CI remota.

La simulación acelera el reloj de las cargas y mantiene constantes los tamaños de las bases y los historiales. No demuestra una recuperación física de 14 días, un tiempo de descarga real, la ejecución simultánea del archivador y la limpieza, ni el cumplimiento de retención del proveedor. Antes de decidir el alojamiento faltan los volúmenes reales, la distribución temporal de las escrituras y los precios de cada destino. Sin cambios en Railway, Sandbox o la aplicación desplegada.
