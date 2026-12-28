# Nuevas bajas durante la rotación con el archivador WAL activo · #54-AR

28 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#103](https://github.com/JFrancoG/SmartShoppingList/pull/103) en `068ab4d`.

## Qué debe sobrevivir

El [ensayo de rotación con el archivador activo](issue-54-live-rotation.md) mantiene fijo el conjunto de bajas. Aquí el servicio Swift acepta otras dos mientras el proceso de limpieza está en marcha. El catálogo inicial sigue determinando qué archivos pueden retirarse. Cada nueva confirmación amplía el historial que se debe comprobar antes de continuar o restaurar.

| Posición | Momento | Resultado exigido |
| --- | --- | --- |
| 1 | Antes de las dos copias sustitutas | Purga ya completada. Conservar su evidencia hasta verificar ambas copias y retirar de ambos depósitos los archivos que aún la necesitan |
| 2 | Después de las tres copias físicas y antes de sellar el catálogo | Conservar la baja original pendiente, su fecha y su comprobante |
| 3 | Tras eliminar el primer archivo caducado del depósito A | Confirmar la nueva baja y archivar el segundo cambio antes de terminar A |
| 4 | Tras retirar el comprobante 1 y antes de retirar su testigo | Detectar que la decisión basada en la posición 3 ha quedado desactualizada. Detener la retirada del testigo y revalidar hasta la posición 4 |

La [prueba Swift](../../server/Tests/SmartShoppingListServerTests/InterruptedDeletion.swift) crea las cuentas antes de tomar las copias. Un proceso independiente señala los dos puntos de intervención y espera a que el servicio acepte cada petición. La prueba consulta el estado de la operación y la señal de una segunda sesión revocada antes y después de la confirmación independiente. Apple es simulado. La regla de visibilidad pertenece al laboratorio.

## Fallos y reanudación

1. Restaurar en aislamiento la copia original y las dos sustitutas mientras el escritor sigue activo. Exigir que las cuentas 3 y 4 conserven sus sesiones, permisos y grupos en esas tres restauraciones previas.
2. En cada nueva solicitud de baja, ocultar su comprobante en una transacción de prueba. El [coordinador](../../server/recovery/live_deletions.py) debe rechazar la confirmación sin autorizar el trabajo de purga. Deshacer el fallo, comprobar los dos suscriptores síncronos y comparar el historial completo con el escritor. Vincular cada huella cifrada al catálogo, al origen, a las posiciones, a las cuentas y a sus fechas originales.
3. Interrumpir la limpieza tras sincronizar A. Eliminar temporalmente el comprobante 3 y después sustituirlo por uno divergente. Ambos intentos deben dejar intactos los archivos caducados de B y la evidencia 1. Reponer el comprobante y completar B.
4. Aceptar la baja 4 entre las dos transacciones de retirada de la evidencia 1. Comprobar el bloqueo por cambio de historial. Archivar el tercer cambio y repetir ambos fallos sobre el comprobante 3. La presencia del comprobante 4 por sí sola no autoriza a eliminar el testigo 1.
5. Con el historial completo, reanudar dos veces la misma retirada y comprobar que desaparece solo la evidencia caducada. Archivar el cuarto cambio de artículos y verificar los inventarios de ambos depósitos.

## Recuperación en cuarentena

Destruir el origen, la clave activa y el depósito A. Recuperar la clave desde custodia. Retirar temporalmente el último comprobante y exigir el bloqueo antes de restaurar. Tras reponerlo, verificar las huellas de ambas ampliaciones del historial.

- **Copia intermedia, instante temprano.** Las cuentas 2, 3 y 4 deben existir sin baja en ese instante. Reproducir sus tres bajas desde los registros independientes y comprobar el resultado de la purga local.
- **Última copia, extremo del WAL.** Comprobar la posición de recuperación, las tres bajas y sus trabajos confirmados, los cuatro cambios ordenados y el valor final de los tres artículos. Conciliar las bajas con ambos suscriptores antes de purgar.

En ambos destinos solo deben quedar la cuenta de control, su sesión, concesión de Apple, grupo, pertenencia y tres artículos. Retirar también la tabla auxiliar de las cuentas de prueba.

## Repetición

Seguir la [preparación local](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/`, como usuario normal y con PostgreSQL 18 en `PATH`, ejecutar

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py live-deletions
```

Para diagnóstico se puede usar `bash recovery/rehearse.sh --live-deletions`. El [control de CI](../setup/ci.md#recovery-checks) exige las doce marcas una sola vez y en orden, salida cero y los cinco ficheros de verificación. Ejecutar solo #54-AQ no satisface este control.

## Validación local

En macOS arm64 con Swift 6.4.4 pasaron los doce controles en PostgreSQL 18.6 y 18.7, con cinco restauraciones por versión. Pasaron 345 pruebas Python sin omisiones. La suite ordinaria de Swift informó de 229 pruebas en 14 suites con 18 omisiones condicionales. El ensayo dedicado se ejecutó por separado. Persiste el [aviso conocido de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571). Queda pendiente la CI remota.

En PostgreSQL 18.6 también pasaron once regresiones. Se repitieron la rotación con historial fijo, la retención coordinada, la retención de evidencias, la confirmación interrumpida de una baja, la recuperación puntual, la rotación sin origen, la promoción, la rotación entre líneas temporales, la vigilancia y la capacidad del archivo y la protección de escrituras.

## Alcance

Datos sintéticos, PostgreSQL 18 en un solo equipo, una línea temporal, tres copias conocidas y cuatro segmentos posteriores al corte. Las intervenciones se coordinan en puntos reproducibles. La interrupción entre depósitos se inyecta en el proceso de limpieza. La interrupción entre comprobante y testigo se produce al detectar la nueva baja. Las dos réplicas lógicas y el directorio de control sobreviven al origen.

No se ensayan aquí nuevas copias físicas durante la retirada, otra promoción, la pérdida simultánea de un suscriptor ni todas las posibles intercalaciones de escrituras. La comprobación de filas y archivos locales no acredita borrado físico en el proveedor, disponibilidad bajo carga o tiempos de recuperación del alojamiento. Sin cambios en Railway, Sandbox ni el servicio desplegado.
