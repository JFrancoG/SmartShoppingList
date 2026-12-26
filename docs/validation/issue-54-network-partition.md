# Smart List · Partición de red y aislamiento del origen · #54-O

26 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#74](https://github.com/JFrancoG/SmartShoppingList/pull/74) en `4a99480`.

## Decisión de promoción

Una pérdida de comunicación deja al destino en modo de solo lectura. El [coordinador](../../server/recovery/network_partition.py) exige dos pruebas antes de promoverlo. Una conexión nueva por el canal de administración debe verificar que el origen ya no admite escritores de la aplicación. La réplica debe haber aplicado los cambios hasta un punto de corte obtenido después de cerrar esos escritores. Si falta cualquiera de las pruebas, el ensayo se detiene.

El [cambio planificado](issue-54-single-writer.md) presupone acceso al origen. La [pérdida total del origen](issue-54-origin-loss.md) destruye su directorio. En este recorrido el proceso de origen sigue vivo durante la desconexión y vuelve a arrancar con sus propios datos después de la promoción.

## Reproducción local

Desde `server/`, como usuario normal, preparar los [requisitos del laboratorio](../../server/recovery/README.md#repetir-el-ensayo). Incluir `pg_basebackup`, `pg_verifybackup` y `pg_waldump` de PostgreSQL 18 en `PATH`. El ensayo usa datos sintéticos, dos clústeres temporales y sockets Unix privados. No modifica interfaces de red, DNS, rutas ni reglas del cortafuegos.

```bash
swift build --build-tests --force-resolved-versions --jobs 3
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py partition
```

Para ver la salida de Swift se puede ejecutar `./recovery/rehearse.sh --partition`. El [ejecutor de CI](../../server/recovery/ci_rehearsals.py) requiere salida cero y los tres marcadores en orden, una vez cada uno.

```text
PASS partition, live primary, lingering session and stale standby blocked
PASS partition, replay through fence and old primary rejected after restart
PASS partition, single writer after source return and target restart
```

## Qué ocurre durante la partición

1. [Vapor](../../server/Tests/SmartShoppingListServerTests/IntegratedRecovery.swift) y el laboratorio de #54-N preparan la réplica física síncrona desde tres migraciones. Se comprueba que la confirmación espera a la aplicación del WAL. El origen migra a doce, procesa el cambio de administrador, el cierre de sesión y dos bajas. El cliente conserva el HTTP 201 de «Arroz» y su identificador de operación. La instancia de Vapor del origen se cierra. PostgreSQL sigue activo.
2. Una sesión SQL de la aplicación permanece conectada. El laboratorio retira la ruta privada de replicación y corta solo el emisor WAL identificado. Verifica la desconexión del receptor. Para representar un escritor con garantías más débiles, únicamente la sesión de prueba usa `synchronous_commit=local` y confirma una fila de control. La réplica aún no la ve y debe rechazar una escritura real.
3. Por un segundo socket y la base de mantenimiento se verifica la identidad del origen. Una regla local persistente de `pg_hba.conf` rechaza nuevas conexiones de cualquier rol a la base de la aplicación. El ensayo exige el rechazo explícito de PostgreSQL. Un error de contraseña, un socket ausente o un tiempo de espera agotado no acreditan aislamiento. La sesión antigua todavía puede escribir y se prueba con una transacción que revierte.
4. Tras cerrar esa sesión se comprueba que no hay conexiones ni transacciones preparadas en la base. Una operación duradera en la base de mantenimiento fija una posición de WAL posterior al cierre. El destino sigue bloqueado mientras le falte ese WAL, aunque haya aplicado todo lo que llegó antes de la partición.
5. Se restablece la replicación hasta alcanzar el corte y se corta de nuevo. El laboratorio retira también el socket de control. Aunque una sesión administrativa anterior siga conectada, la decisión exige una consulta independiente nueva. Se comprueba de nuevo que la réplica rechaza escrituras.
6. Recuperado el canal de control, se vuelven a verificar identidades, aislamiento, ausencia de sesiones, posición aplicada, desconexión y fila pendiente. Se promueve el destino, se retira la configuración de replicación y se compara el inventario de datos.
7. Se reinicia el origen y se restituye su ruta. La base antigua debe rechazar clientes por ambas rutas de acceso a la aplicación. Con ambos servidores activos se confirma una nueva escritura de control en el destino. Deben conservarse exactamente las dos filas previstas. Vapor comprueba sesiones y permisos y repite el alta con la misma operación antes y después de reiniciar PostgreSQL en el destino. La respuesta debe ser idéntica y el inventario debe mantenerse sin duplicados. Se verifica de nuevo el rechazo del origen.

## Evidencia y límites

En macOS arm64 con Swift 6.4.4 y PostgreSQL 18.7 pasaron dos ejecuciones consecutivas del coordinador, las 55 pruebas Python y la suite ordinaria de Swift (215 pruebas registradas en 14 suites, cuatro omisiones previstas). También pasaron la pérdida del origen, el cambio planificado, la recuperación integral desde tres y ocho migraciones y el perfil pequeño de capacidad. La [ejecución en GitHub Actions](../setup/ci.md#recovery-checks) queda pendiente.

Los sockets simulan caminos distintos en una sola máquina. El control comparte sistema operativo, credenciales administrativas y proceso PostgreSQL con el origen. La regla protege la base de la aplicación bajo administración de confianza. No cubre cambios privilegiados, copias arrancadas fuera del laboratorio ni una pérdida simultánea de ambos servidores. El ensayo necesita recuperar el WAL pendiente y el acceso de control, y deja el destino aislado si no puede hacerlo.

Antes de un cambio real hay que verificar un mecanismo de aislamiento independiente del servidor en el proveedor elegido, cubrir todos los escritores y los reinicios automáticos, restablecer redundancia, conciliar resultados externos y autorizar explícitamente la reapertura. El origen antiguo queda excluido. Para reutilizarlo habría que reconstruirlo desde el nuevo escritor. El ensayo no dirige tráfico, contacta con Apple ni modifica Railway.
