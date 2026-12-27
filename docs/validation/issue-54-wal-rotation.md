# Smart List · Rotación de copias físicas y WAL · #54-AA

27 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#86](https://github.com/JFrancoG/SmartShoppingList/pull/86) en `80a8c98`.

La limpieza solo empieza después de restaurar la base que sustituye a la más antigua y alcanzar el último cambio archivado. El ensayo destruye el origen, interrumpe la limpieza entre depósitos y termina recuperando las dos bases vigentes desde un único depósito. Comprueba las bajas aceptadas en cada restauración.

## Repetición

Seguir la [preparación local](../../server/recovery/README.md#repetir-el-ensayo) con PostgreSQL 18, Swift 6.4 y Python 3.11.4 o posterior. Usar una cuenta sin privilegios de administrador y un sistema de archivos que respete permisos Unix. Desde `server/` con el entorno virtual activo y las dependencias instaladas, ejecutar lo siguiente.

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py wal-rotation
```

Para diagnóstico local, `bash recovery/rehearse.sh --wal-rotation` muestra la salida de Swift. Los datos son sintéticos. El ejecutor crea y retira sus propios clústeres y directorios temporales. No acepta destinos externos, rutas de copias ni credenciales de un servicio. Las dos copias y el testigo comparten equipo.

## Qué puede retirarse

Se aplican los plazos del [escenario B](issue-54-hosting-capacity.md) a una muestra de tres generaciones. Cada una tiene una base verificada con `pg_verifybackup`, el historial `.backup` de PostgreSQL, el segmento de inicio y los puntos de recuperación. El catálogo autenticado identifica el clúster y las dependencias. Se usa una línea temporal de PostgreSQL 18 con segmentos de 16 MiB. El intervalo completo del laboratorio está limitado a 16 segmentos.

| Generación | Edad de la base al iniciar la limpieza | Edad simulada del hecho más antiguo | Decisión |
| --- | ---: | ---: | --- |
| Primera | 14 días | 30 días menos un minuto | Retirar la base, su historial y el prefijo WAL exclusivo |
| Segunda | 1 día | 29 días | Conservar desde su primer segmento hasta el último corte, incluso al atravesar la tercera copia |
| Tercera | 1 segundo | 1 día | Conservar la base, el historial y los segmentos compartidos |

Los plazos usan segundos simulados. Las tres copias se crean seguidas con PostgreSQL real. Los tiempos originales son supuestos del ensayo para cada conjunto de archivos. Las fechas del sistema, las transacciones y los puntos de recuperación de PostgreSQL permanecen intactos.

El [plan de rotación](../../server/recovery/wal_rotation.py) aplica el primero de los dos vencimientos, 14 días desde la copia o 30 desde el hecho original. Una nueva copia no debe reiniciar el segundo plazo. Se conserva la unión de las cadenas vigentes. El segmento anterior a la primera base se retiene hasta que esta vence. El plan solo acepta borrar un prefijo. Si no queda una cadena válida, una caducidad rompe una cadena todavía necesaria o falta evidencia, se bloquea la operación y hace falta intervención. Un borrado comprobado fuera del máximo da error incluso si terminó en ambos destinos.

## Ensayo y criterios de aceptación

1. Crear las tres bases y archivar los cambios «Pan» y «Arroz» de cada generación. Verificar los dos inventarios cifrados. Perder el origen y la clave activa. Recuperar la clave bajo [custodia separada](issue-54-independent-recovery.md).
2. Antes del vencimiento, recuperar «Pan» desde la primera base. Desde la segunda, atravesar la tercera copia hasta el último «Arroz» archivado. Acreditar la base de sustitución, el catálogo y el segmento final juntos. Cada recuperación verifica la posición WAL, el estado de compra, las dos bajas y la cuenta de control mediante el [procedimiento de recuperación](issue-54-point-in-time-recovery.md).
3. Al vencer la primera generación, rechazar su restauración. Retirar temporalmente un segmento compartido en el segundo depósito. Exigir que se rechace la limpieza sin borrar en el primero. Reponer el segmento y comprobar los inventarios.
4. Sin productor activo y bajo bloqueo exclusivo, validar ambos depósitos y guardar el plan autenticado antes de borrar. Finalizar abruptamente el proceso tras sincronizar la primera carpeta. Verificar que la segunda conserva todo. Reanudar un segundo simulado después y repetir sin cambios otro segundo después. Solo el mismo plan permite ausencias de objetos cuya retirada ya estaba autorizada. Un hueco en los archivos vigentes siempre bloquea.
5. Comprobar la lista exacta de objetos y sus contenidos en ambos destinos. Simular la pérdida del primer depósito. Volver a restaurar «Pan» desde la segunda base y «Arroz» desde la tercera. Aplicar de nuevo ambas bajas en cada destino aislado, incluida la aceptada después del último corte.

Los [controles automáticos](../../server/recovery/test_wal_rotation.py) incluyen datos antiguos en copias recientes, relojes inválidos, ausencia de una base de sustitución verificada, archivos ajenos, enlaces, corrupción, divergencia entre depósitos, interrupción dentro de una carpeta y reanudación con una cadena incompleta. La [CI](../setup/ci.md) exige salida correcta, seis marcas en orden y un informe agregado `ROTATION` con los bytes de cada depósito, las bases restantes y los segmentos retirados y conservados.

## Resultados locales

En macOS arm64 con Swift 6.4.4 pasaron los 161 controles Python y los ensayos de pérdida total, recuperación a un instante y vigilancia WAL. La compilación mostró el [aviso conocido de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571). Se ejecutó el nuevo control de CI localmente con las dos versiones indicadas.

| PostgreSQL | Antes por depósito (bytes) | Después por depósito (bytes) | Bytes retirados por depósito | Restauraciones verificadas |
| --- | ---: | ---: | ---: | ---: |
| 18.6 | 182.309.381 | 110.354.863 | 71.954.518 | 4 de 4 |
| 18.7 | 182.387.055 | 110.407.344 | 71.979.711 | 4 de 4 |

En ambos casos se retiraron cuatro segmentos (64 MiB de WAL sin contar el cifrado), una base y su historial en cada depósito. Se conservaron seis segmentos, dos bases y dos historiales. Los bytes son tamaños de archivos cifrados. No miden bloques físicos liberados ni consumo diario. Si cada marca cada cuatro minutos fuerza un segmento completo, 14 días suponen 5.040 segmentos y 84,56 GB decimales por depósito antes de añadir bases y versiones. Medir con carga sostenida antes de aceptar los 100 GB previstos.

## Límites para el alojamiento

- Verificar por separado el programador de copias diarias, la rotación concurrente con el archivador, la continuidad entre líneas temporales tras una promoción, la rotación de claves y el almacenamiento independiente del catálogo y los comprobantes.
- La eliminación se acredita en los dos directorios del laboratorio. El ensayo no demuestra sobrescritura física ni eliminación en versiones ocultas, instantáneas, réplicas o proveedores. Exigir evidencias por destino, incluyendo el testigo y los registros, según [#54-H](issue-54-monitoring-retention.md).
- En infraestructura real, identificar el hecho más antiguo con evidencia independiente, anticipar la limpieza con margen para fallos, avisar si no puede completarse y mantener la cuarentena ante cualquier hueco. Los objetivos de recuperación y el presupuesto siguen sin validar en alojamiento real.
