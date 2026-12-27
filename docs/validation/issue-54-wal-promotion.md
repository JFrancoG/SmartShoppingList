# Smart List · Continuidad del archivado WAL tras una promoción · #54-AB

27 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#87](https://github.com/JFrancoG/SmartShoppingList/pull/87) en `f6c049a`.

El ensayo recupera dos estados de compra desde una misma copia física después de perder, por orden, el servidor original, la réplica promovida y uno de los depósitos. La comprobación decisiva es encontrar en la última restauración una escritura confirmada en el segmento todavía abierto del servidor original y otra realizada por el nuevo escritor. Las dos restauraciones deben respetar las dos bajas aceptadas.

## Repetición

Seguir la [preparación del laboratorio](../../server/recovery/README.md#repetir-el-ensayo) con PostgreSQL 18, Swift 6.4 y Python 3.11.4 o posterior. Desde `server/` con el entorno virtual activo, las dependencias instaladas y sin ficheros de entorno de la aplicación, ejecutar como usuario normal.

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py wal-promotion
```

Para diagnóstico local, `bash recovery/rehearse.sh --wal-promotion` muestra la salida de Swift. Todos los clústeres usan sockets Unix privados y datos sintéticos. Se crean dentro de un directorio temporal que se retira al terminar. El ensayo no admite destinos, directorios de copias ni credenciales externos.

## Secuencia de fallos

1. La [prueba Swift](../../server/Tests/SmartShoppingListServerTests/IntegratedRecovery.swift) arranca con tres migraciones, actualiza a doce y prepara tres cuentas. Acepta la primera baja antes de crear la copia. La cuenta de control conserva tres artículos.
2. El [coordinador](../../server/recovery/rehearse_promotion.py) prepara una base física verificada y dos archivos cifrados siguiendo [#54-Y](issue-54-point-in-time-recovery.md). Guarda el instante de «Pan» y después confirma «Arroz». La réplica física se crea por separado y su directorio se destruye antes de restaurar.
3. Exigir replicación síncrona con `remote_apply`. Rechazar la promoción mientras exista el origen. Tras cerrar un segmento, confirmar la primera escritura de control en el siguiente y leerla desde la réplica. Detener de inmediato el origen identificado y eliminarlo sin cerrar ese último segmento.
4. Comprobar la identidad y el avance de la réplica, registrar su última posición reproducida y promoverla. Verificar la línea 2 y retirar las credenciales de replicación del origen. Confirmar la segunda escritura de control. Activar el testigo de bajas en el nuevo escritor, guardar «Avena» y verificar el archivo en ambos depósitos.
5. Aceptar mediante el servicio Swift una segunda baja, después del corte archivado. Perder el escritor promovido y la clave activa. Recuperar la clave bajo custodia separada y leer el testigo. Exigir que la limpieza de [#54-AA](issue-54-wal-rotation.md) se niegue a retirar archivos de una cadena con bifurcación. Perder el primer depósito.
6. Comprobar los rechazos descritos abajo y restaurar dos veces en cuarentena desde el segundo depósito. Cada arranque extrae la base original en un directorio vacío, ejecuta `pg_verifybackup`, comprueba la posición alcanzada y verifica el historial de migraciones. Reaplicar las bajas y comprobar que solo quedan la cuenta de control, sus relaciones y sus tres artículos.

| Corte solicitado | Compra esperada | Escrituras de control | Bajas aplicadas |
| --- | --- | --- | --- |
| Instante anterior a la promoción en la línea 1 | Pan | La tabla de control aún no existe | Ambas |
| Último cambio archivado en la línea 2 | Avena | 1 y 2, una vez cada una | Ambas |

## Qué protege la cadena

El [historial de líneas temporales de PostgreSQL 18](https://www.postgresql.org/docs/18/continuous-archiving.html#BACKUP-TIMELINES) permite identificar el origen de la bifurcación. El [archivador del ensayo](../../server/recovery/promotion_archive.py) coteja `00000002.history` con la posición observada antes de promover y con el comprobante autenticado del corte. La primera parte del segmento en que se bifurca la línea se recupera mediante el segmento completo de la línea hija. El archivo `.partial` de la línea anterior nunca lo sustituye.

El nuevo escritor puede volver a presentar un segmento completo de su predecesor. Solo se reconoce el reintento si los mismos bytes ya existen y se autentican en ambos depósitos. No se crea una copia ausente ni se sobrescribe una versión diferente.

Se retiran y alteran temporalmente el historial, el último segmento completo del padre y los extremos de la cadena hija. Cada anomalía debe impedir la publicación del directorio de recuperación. También se ensayan un punto de bifurcación incompatible y un hueco en el registro de bajas. Los [controles Python](../../server/recovery/test_promotion_archive.py) cubren, entre otros casos, ramas inesperadas, posiciones imposibles, divergencia entre depósitos, reintentos y mediciones incoherentes.

## Evidencia local

En macOS arm64 con Swift 6.4.4 pasaron los 175 controles Python. La suite ordinaria de Swift registró 218 pruebas en 14 suites, con siete omisiones previstas por las condiciones de los laboratorios. El nuevo caso se ejecutó expresamente con ambas versiones de PostgreSQL. Pasaron también las regresiones de recuperación a un instante, vigilancia WAL, rotación, pérdida del origen y reconstrucción de la redundancia. La compilación inicial mostró el [aviso conocido de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571).

| PostgreSQL | Base cifrada (bytes) | Promoción y archivo en dos depósitos | Segunda pérdida hasta verificar «Avena» | Preparar WAL y restaurar «Avena» | Restaurar «Pan» con WAL preparado |
| --- | ---: | ---: | ---: | ---: | ---: |
| 18.6 | 4.845.244 | 0,799 s | 1,174 s | 0,720 s | 0,670 s |
| 18.7 | 4.870.177 | 0,814 s | 1,180 s | 0,732 s | 0,660 s |

En ambos recorridos se necesitaron seis segmentos de la línea 1 y dos de la línea 2, **128 MiB de WAL** antes del cifrado. El historial cifrado ocupó 69 bytes por depósito. La medida excluye segmentos auxiliares, archivos parciales y duplicación. Se forzaron cierres de segmento y no se puede extrapolar una tasa diaria.

La [CI](../setup/ci.md) exige salida correcta, siete resultados ordenados y un informe `PROMOTION`. El primer tiempo empieza una vez retirado el origen y termina al verificar los dos depósitos. El segundo incluye la pérdida del nuevo escritor, la custodia, los controles negativos y la comprobación de la restauración más reciente. La ejecución remota depende de publicar la rama.

## Límites

- Se ensaya un salto de la línea 1 a la 2, con un máximo de 16 segmentos por línea y una bifurcación dentro de un segmento. Las copias, el catálogo, los comprobantes, la clave bajo custodia y el testigo comparten equipo. No se demuestra resistencia a la pérdida de ese equipo.
- La primera baja ya está en la base. El testigo se conecta al escritor promovido antes de la segunda. No se ensaya la transferencia de una suscripción activa ni se admiten bajas durante el intervalo sin testigo.
- La limpieza de una cadena con varias líneas queda bloqueada. Antes de habilitarla hay que demostrar qué bases y ramas vigentes dependen de cada archivo y verificar su eliminación dentro de plazo en cada destino.
- El origen se elimina. El aislamiento de un origen que pueda regresar se ensaya por separado en [#54-O](issue-54-network-partition.md). La reposición de la réplica corresponde a [#54-P](issue-54-redundancy.md).
- Siguen pendientes la protección de todas las rutas de escritura, los efectos externos, el tráfico público y la prueba en máquinas independientes. Los tiempos locales no acreditan el plazo de reapertura ni el objetivo de pérdida de datos del alojamiento.
