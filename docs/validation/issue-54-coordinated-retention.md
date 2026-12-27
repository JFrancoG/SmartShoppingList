# Retención coordinada de bajas, copias físicas y WAL · #54-AO

27 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#100](https://github.com/JFrancoG/SmartShoppingList/pull/100) en `1e731a8`.

## Cuándo se puede retirar una baja

**Mientras se pueda restaurar una copia anterior a la purga, se necesitan la baja y su comprobante.** El [ensayo](../../server/recovery/coordinated_retention.py) combina la [rotación de WAL](issue-54-wal-rotation.md) con la [retención de bajas](issue-54-evidence-retention.md). Exige dos copias sustitutas verificadas. Conserva todos los segmentos desde el inicio de la primera sustituta hasta el final del archivo, incluidos los que enlazan ambas copias.

| Copia física | Posición ya purgada | Restauración previa a la limpieza | Después de perder un depósito | Bajas que hay que reaplicar |
| --- | --- | --- | --- | --- |
| Original | 0 | Instante anterior al último cambio de artículos | Caducada y retirada | 1 y 2 |
| Intermedia | 1 | Hasta el final del WAL de la última copia | Instante intermedio de esta copia | 2 |
| Última | 1 | Instante intermedio de esta copia | Hasta el final del WAL | 2 |

Las edades son simuladas. El laboratorio aplica el primer límite que alcance cada copia entre 14 días desde su creación y 30 desde el dato original más antiguo del catálogo. La baja 1 cumple 14 días en el corte, con la purga confirmada. La baja 2 se aceptó después del último segmento archivado y sigue pendiente. Los reintentos avanzan uno y dos segundos en el reloj de prueba. Los objetivos de recuperación usan las transacciones y horas reales de PostgreSQL.

## Secuencia y condiciones de bloqueo

1. Migrar desde la versión 3 hasta la 12. Crear la copia original con dos cuentas de prueba y una de control. Activar la confirmación síncrona del testigo y del registro de comprobantes. Rechazar la retirada de una baja pendiente aunque alcance su plazo.
2. Completar la primera purga con el servicio y el trabajador Swift. Adelantar solo la caducidad del trabajo terminado para comprobar su limpieza a los siete días. La copia original aún necesita la baja. Conservar el evento fechado en el testigo y su comprobante en el otro suscriptor, fuera de la publicación, y sellar su huella. Comprobar ambos antes de retirar la posición 1 del historial operativo y avanzar su límite sin renumerar.
3. Crear las dos sustitutas con el límite y el cursor en 1. Confirmar la segunda baja en los dos registros. Sellar el catálogo con el origen, las generaciones, las huellas de los objetos y la prueba de la baja vigente. Destruir el escritor y la clave activa. Recuperar la clave desde la custodia.
4. Restaurar las tres copias en cuarentena según la tabla. Comprobar el manifiesto físico, el punto de reproducción, el cursor y los tres artículos de control (`Pan` o `Arroz`). Las sustitutas deben tener el historial operativo limpio. Reaplicar las bajas necesarias y comprobar en cada restauración que solo sobreviven la cuenta de control y sus datos. Vincular el resultado al catálogo.
5. Rechazar una copia caducada, un comprobante divergente o la pérdida de WAL compartido. Bloquear la rotación sin prueba de sustitución o con una restauración en curso. Bajo bloqueo exclusivo, validar ambos inventarios y registrar la decisión antes de retirar la copia original, su fichero de historial y el prefijo exclusivo de WAL.
6. Terminar abruptamente el proceso tras limpiar el primer depósito. La liberación de la baja 1 debe fallar mientras los inventarios difieran. Reanudar la misma rotación y exigir que ambos depósitos coincidan con el conjunto conservado.
7. Registrar la decisión de retirar la evidencia. Simular una interrupción tras borrar el comprobante, verificar que aún queda el testigo fechado y contrastarlo con la huella antes de retirarlo. Eliminar la huella temporal, repetir la operación y comprobar que la baja 2 sigue protegida.
8. Destruir el primer depósito. Completar las dos restauraciones finales desde el segundo usando únicamente la baja 2.

## Repetición y resultados locales

Seguir la [preparación local](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/`, como usuario normal y con los binarios de PostgreSQL 18 en `PATH`, ejecutar

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py coordinated-retention
```

El [control de CI](../setup/ci.md#recovery-checks) exige diez marcas ordenadas. En macOS arm64 con Swift 6.4.4 pasaron los diez controles y las cinco restauraciones tanto en PostgreSQL 18.6 como en 18.7. En 18.6 también pasaron las siete regresiones de recuperación puntual, rotación WAL, rotación entre líneas temporales, promoción, continuidad de comprobantes, caducidad de evidencias y reconstrucción tras la caducidad.

Pasaron 308 pruebas Python sin omisiones. La suite ordinaria de Swift informó de 229 pruebas en 14 suites con 18 omisiones condicionales. El ensayo coordinado se ejecutó por separado. Persiste el [aviso conocido de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571). Queda pendiente la ejecución remota.

## Límites

El archivo permanece cerrado durante la rotación, con una sola línea temporal, ambos suscriptores y el directorio de control disponibles. La [rotación tras promoción](issue-54-timeline-rotation.md) y la [reconstrucción de registros](issue-54-retained-recovery.md) se ensayan por separado. Quedan fuera una pérdida adicional durante la retirada y la coordinación con un archivador que siga escribiendo.

Los clústeres usan sockets privados en un equipo, con datos ficticios y Apple simulado. Las comprobaciones cubren filas visibles, inventarios y restauraciones. No acreditan la eliminación física de restos en páginas, WAL, instantáneas o versiones del proveedor, ni la separación entre alojamientos. Sin cambios en Railway, Sandbox o el servicio desplegado.
