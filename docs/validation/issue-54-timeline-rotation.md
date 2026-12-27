# Rotación de copias físicas y WAL tras una promoción · #54-AD

27 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#89](https://github.com/JFrancoG/SmartShoppingList/pull/89) en `8702ce7`.

## Cuándo se permite la limpieza

Promover una réplica abre una nueva línea temporal de PostgreSQL. Mientras siga vigente la copia anterior, una recuperación que cruce la promoción necesita segmentos de ambas líneas y el archivo `00000002.history`. El número del último segmento archivado por sí solo no permite decidir qué retirar.

El [plan de rotación](../../server/recovery/timeline_rotation.py) admite una bifurcación de la línea 1 a la 2 y dos nuevas bases físicas en la línea 2. El modo de [#54-AA](issue-54-wal-rotation.md) mantiene el bloqueo por defecto. El nuevo modo solo trabaja sobre un archivo detenido, con ambos escritores destruidos, sin restauración en curso y con el catálogo autenticado del laboratorio. El ensayo conserva la evidencia de promoción de [#54-AB](issue-54-wal-promotion.md).

| Conjunto | Hasta que vence la primera copia | Después de verificar las sustitutas y llegar al vencimiento |
| --- | --- | --- |
| Base de la línea 1 e historiales de esa copia y de la réplica inicial | Conservar | Retirar |
| Segmentos completos de la línea 1 y su último `.partial`, si existe | Conservar | Retirar. El parcial nunca sustituye al primer segmento completo de la línea 2 |
| Historial de la bifurcación `00000002.history` | Conservar | Conservar |
| Segmentos de la línea 2 anteriores a la primera base nueva | Conservar para poder cruzar la promoción | Retirar |
| Dos bases de la línea 2, sus historiales y todos los segmentos desde el inicio de la primera hasta el último cambio archivado | Conservar | Conservar, incluido el WAL compartido |

Se aplica el primer vencimiento entre 14 días desde la copia y 30 desde el hecho original. Se simulan las edades de [#54-AA](issue-54-wal-rotation.md) sin modificar los relojes de PostgreSQL. Un segundo antes del corte se necesitan las tres bases. En el corte vence la primera y queda un minuto hasta su plazo máximo. Si caduca una dependencia de una base vigente, falta una sustituta válida o aparece otra rama, se bloquea la operación. Una retirada que termine después del máximo se registra como fallo aunque ambos depósitos ya estén limpios.

## Cómo repetirlo

Seguir la [preparación local](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/`, con PostgreSQL 18, Swift 6.4, el entorno virtual activo y una cuenta sin privilegios de administrador, ejecutar lo siguiente.

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py timeline-rotation
```

Para diagnóstico se puede usar `bash recovery/rehearse.sh --timeline-rotation`. El lanzador inicia clústeres temporales sobre sockets Unix privados y usa datos sintéticos. No acepta una ubicación externa de copias ni una lista de rutas para borrar.

## Siete restauraciones y prueba de interrupción

El [ensayo](../../server/recovery/rehearse_timeline_rotation.py) parte de tres migraciones, actualiza a doce y reutiliza el caso de promoción real de la réplica síncrona. Cada base se obtiene con `pg_basebackup` y se comprueba con `pg_verifybackup`. Después de la promoción se crean dos bases adicionales y se archivan cambios entre ellas. Se pierde el escritor promovido y se recupera la clave desde custodia.

| Momento | Base | Estado que debe recuperar |
| --- | --- | --- |
| Antes de limpiar | Original | Instante anterior a la promoción y último cambio de la línea 2, en dos arranques distintos |
| Antes de limpiar | Primera de la línea 2 | Primer instante de prueba que debe sobrevivir y último cambio archivado, en dos arranques distintos |
| Antes de limpiar | Segunda de la línea 2 | Último cambio archivado |
| Después de limpiar y perder un depósito | Primera de la línea 2 | El mismo instante anterior al último cambio |
| Después de limpiar y perder un depósito | Segunda de la línea 2 | Último cambio archivado |

En cada arranque se verifica la posición de reproducción, el contenido de los artículos y los comprobantes esperados para ese instante. La primera baja ya figura en las bases. La segunda se acepta después del último segmento y se recupera del testigo. Debe quedar solo la cuenta de control con sus datos.

Tras las cinco primeras restauraciones se guarda un comprobante ligado al catálogo, a las huellas de los objetos y a la baja pendiente. La [limpieza](../../server/recovery/wal_rotation.py) valida ambos inventarios antes de guardar la decisión de borrado. Se comprueba que un historial alterado, un segmento compartido dañado o un diario de bajas incompleto impiden empezar. El proceso termina abruptamente después de sincronizar el primer depósito. Si entonces falta un segmento vigente, la reanudación debe detenerse antes de tocar el segundo depósito. Tras devolver el segmento se reanuda la misma decisión, se comparan los inventarios y se repite la operación sin eliminar nada más.

## Evidencia local y límites

La CI exige ocho resultados en orden y un informe `TIMELINE` con dos bases restantes, recuentos por línea y tamaños coherentes en ambos depósitos. Los tamaños incluyen copias comprimidas, metadatos y cifrado. Los segmentos completos miden 16 MiB. Los cambios de segmento se fuerzan para la prueba y no representan crecimiento diario.

En macOS arm64 se completaron las siete restauraciones con cada versión. En ambas ejecuciones se retiraron siete segmentos completos de la línea original y dos de la nueva, 144 MiB de WAL completo por depósito. Permanecieron seis segmentos completos de la línea 2, las dos bases nuevas, sus historiales y el historial de la promoción. Se respetaron las dos bajas en todos los arranques de recuperación.

| PostgreSQL | Bytes iniciales por depósito | Bytes finales por depósito | Bytes retirados por depósito |
| --- | ---: | ---: | ---: |
| 18.6 | 282977810 | 110360006 | 172617804 |
| 18.7 | 283059226 | 110415514 | 172643712 |

Pasaron 191 pruebas Python y los ensayos locales de recuperación puntual, cobertura WAL, rotación de una línea, promoción y protección de escrituras. La suite ordinaria de Swift informó de 219 pruebas en 14 suites con ocho omisiones condicionales. La prueba de promoción se ejecutó por separado en el laboratorio.

El ensayo cubre una promoción dentro de un segmento y hasta 16 segmentos completos por línea. Los plazos y la antigüedad de los datos son sintéticos. Ambos depósitos, la custodia y el testigo comparten equipo. Quedan fuera las promociones encadenadas, la limpieza concurrente con el archivador o una restauración, el traslado de un testigo activo y la comprobación de borrado en versiones, instantáneas y réplicas del proveedor. La eliminación de archivos locales no acredita borrado físico del medio ni cumplimiento de retención en un alojamiento real.
