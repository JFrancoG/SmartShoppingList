# Promoción de una réplica durante la rotación de copias y evidencias · #54-AT

28 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#105](https://github.com/JFrancoG/SmartShoppingList/pull/105) en `2cb677b`.

## Criterio de continuidad

El escritor puede desaparecer después de retirar la primera copia en A y antes de retirarla en B. Mientras B conserve esa copia, la restauración aún puede necesitar la evidencia de la baja 1. La promoción conserva la lista original de archivos caducados. El nuevo escritor debe acreditar la continuidad de las dos líneas temporales y de los dos registros de bajas antes de reanudar la limpieza.

El [ensayo](../../server/recovery/live_promotion.py) usa tres copias físicas, dos depósitos cifrados y dos suscriptores independientes. El servicio Swift de pruebas acepta dos bajas con Apple simulado. La primera ya se ha purgado en las dos copias sustitutas. La segunda queda confirmada y pendiente después del corte. Se cierran las conexiones Swift antes de provocar la pérdida del servidor.

## Secuencia y comprobaciones

| Momento | Acción | Condición para avanzar |
| --- | --- | --- |
| Preparación | Arrancar la réplica con la primera copia verificada por `pg_verifybackup`. Preparar los slots lógicos para el cambio de servidor. | Restaurar las tres copias en un destino privado con el origen en marcha. Solo la primera requiere ambas bajas. |
| Retirada en A | Archivar el cambio 1. Publicar el cambio 2 entre borrados de A. | La intención sellada identifica el catálogo y su prefijo caducado. B aún conserva todo ese prefijo. |
| Pérdida del origen | Confirmar el cambio 3 con `remote_apply` en la réplica física y los dos suscriptores. Detener de inmediato el origen y eliminar su directorio sin cerrar el segmento WAL. | La identidad de la réplica debe coincidir. La reproducción debe cubrir la confirmación, los dos slots y los orígenes duraderos de ambos suscriptores. |
| Promoción | Promover a la línea 2 y redirigir las dos suscripciones originales. Bloquear por separado cada suscriptor para comprobar que la confirmación espera su aplicación. | La historia de PostgreSQL debe coincidir con el punto de bifurcación registrado. Archivar el cambio 4 en la nueva línea. |
| Retirada en B | Rechazar al limpiador anterior. Revalidar el inventario, las dos bajas y la decisión original. Entre dos borrados de B crear un punto de restauración y forzar otro segmento. | El archivador debe completar la entrega en ambos depósitos. El último segmento conocido antes de esa publicación ya es insuficiente para retirar evidencias. |
| Evidencias | Sellar la decisión de liberar solo la baja 1. Interrumpir después de retirar su comprobante y antes de retirar su testigo. | Revalidar el WAL y la baja pendiente al reintentar. Repetir la limpieza debe producir el mismo resultado. |

El bloqueo de publicación protege la lectura del inventario y se suelta durante el borrado de archivos. Las huellas de los segmentos de la línea original se vinculan al catálogo. Las de la nueva línea se vinculan a la intención de retirada y a la bifurcación. El archivo `.partial` de la línea anterior nunca puede sustituir al primer segmento completo de la nueva.

## Fallos que deben bloquear la limpieza

- Intentar promover con el origen presente o continuar con el limpiador del servidor perdido.
- Ocultar por separado `00000002.history`, el último segmento completo del padre y el primero del hijo. Alterar también el punto de bifurcación declarado. B debe conservar el prefijo y ambos registros deben conservar la baja 1.
- Intentar liberar las evidencias con el prefijo todavía en B o con una posición de archivado anterior a la publicación más reciente.
- Alterar el último segmento en A tras retirar el comprobante. El testigo debe sobrevivir hasta recuperar el archivo auténtico y repetir la verificación.

## Segunda pérdida

Se destruyen el escritor promovido, la clave activa y A. Se recupera la clave desde custodia. Ocultar el comprobante de la baja 2 debe impedir la recuperación. Tras devolverlo, la copia intermedia se restaura a un instante de la línea original y aplica la baja 2 desde los registros independientes. La copia más reciente recorre ambas líneas hasta el nuevo punto de restauración. Deben aparecer los cambios 1 a 4 exactamente una vez, los tres artículos con el último valor y la confirmación de la baja pendiente antes de purgarla. Ambas verificaciones finales comprueban la cuenta de control y sus datos.

## Repetición

Seguir la [preparación local](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/`, con un usuario normal y PostgreSQL 18 en `PATH`, ejecutar

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py live-promotion
```

Para diagnóstico, ejecutar `bash recovery/rehearse.sh --live-promotion`. El [control de CI](../setup/ci.md#recovery-checks) exige salida cero, once marcas en orden y cinco ficheros de verificación. El recorrido de [#54-AQ](issue-54-live-rotation.md) por sí solo debe fallar como evidencia de este escenario.

## Validación local

En macOS arm64 con Swift 6.4.4 pasaron los once controles con PostgreSQL 18.6 y 18.7, con cinco restauraciones por versión. Pasaron 377 pruebas Python sin omisiones. La suite ordinaria de Swift informó de 229 pruebas en 14 suites, con 18 omisiones condicionales. El escenario dedicado se ejecutó por separado. Persiste el [aviso conocido de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571). Queda pendiente la CI remota.

Con PostgreSQL 18.6 también pasaron nueve regresiones. Se repitieron la retención coordinada, los tres ensayos de rotación con archivado activo de #54-AQ a #54-AS, la promoción con archivado, la rotación entre líneas temporales, la transferencia del testigo, la continuidad de comprobantes y la transferencia conjunta.

## Límites

Un equipo, datos sintéticos, sockets Unix privados, un cambio de línea y dos pérdidas sucesivas. Sobreviven los suscriptores, la custodia y el directorio de control. El ensayo destruye el origen y mantiene el servicio de bajas sin tráfico durante el cambio. Quedan fuera una partición con el origen aún operativo, una nueva baja durante la promoción, una captura de `pg_basebackup` a medio transferir, otro cambio de línea y la pérdida simultánea de un suscriptor. No se modifican Railway, Sandbox ni el servicio desplegado.
