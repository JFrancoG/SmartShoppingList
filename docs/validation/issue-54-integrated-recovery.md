# Smart List · Recuperación y migración integral · #54-K

26 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#70](https://github.com/JFrancoG/SmartShoppingList/pull/70) en `a0f735f`.

## Qué comprueba

En cada recorrido se usa **una misma copia cifrada** desde el esquema anterior hasta la comprobación de clientes sobre el destino conciliado. La prueba combina las migraciones reales, la reaplicación de bajas del [laboratorio de recuperación](issue-54-backend-recovery.md) y la [conciliación de #54-J](issue-54-restore-reconciliation.md). El origen y el destino son clústeres PostgreSQL desechables distintos. Solo aceptan sockets Unix privados. Vapor se usa en modo de pruebas sin escuchar conexiones ni iniciar el trabajador automático.

El [historial documentado en #54-F](https://github.com/JFrancoG/SmartShoppingList/blob/29f4218468ca0247999d85bd6302a283448ccf95/docs/validation/issue-54-migration-rehearsal.md) sirve de referencia. Se reconstruyen las versiones con las migraciones de la rama y datos ficticios. El escenario de ocho migraciones reproduce el estado previo al borrado. Sandbox ya tenía doce en la consulta del 25 de diciembre.

| Copia inicial | Fallo inducido en el primer destino | Recuperación en otra base vacía |
| --- | --- | --- |
| 3 migraciones, referencia de producción | Colisión en la 7. Quedan 6 y falta la columna parcial de grupo gratuito. | 3 → 12. Se forman las pertenencias y la administración original. Se exige que no aparezcan derechos de pago. |
| 8 migraciones, anterior al borrado | Colisión en la 11. Quedan 10 y falta la columna parcial de validación. | 8 → 12. Se mantienen las pertenencias originales y el derecho sintético de Sandbox. |

## Procedimiento

1. Crear cuatro cuentas y un grupo con dos miembros y tres productos. Conservar los tokens de los clientes en memoria. Comprobar el orden y los lotes de Fluent. Tomar el volcado y el inventario de las tablas públicas en la misma vista de lectura. Cifrar la copia y comprobar su lectura.
2. Actualizar el origen a doce migraciones. Verificar que no hay trabajos de baja e instalar el historial en la posición cero **antes de la primera aceptación**. Esto solo es válido porque el ensayo controla todas las escrituras y las versiones iniciales carecen de la tabla de bajas.
3. Guardar la referencia recién migrada. Cifrar aparte las dos preparaciones de baja, sus desafíos y la propuesta de cesión pendientes. Registrar las preparaciones antes de que la purga desvincule usuarios y trabajos. Vincular la evidencia con la copia y guardar su huella en custodia.
4. Aceptar la cesión, cerrar la sesión del nuevo administrador y aceptar las dos bajas en el origen. Ejecutar el trabajador con el doble de Apple. Una revocación se completa y la otra queda pendiente con dos autorizaciones cifradas. Exigir dos posiciones de bajas y un corte final con el origen en reposo.
5. Detener PostgreSQL en el origen y retirar la clave activa. Recuperarla de la custodia temporal. Rechazar un corte que solo cubra la primera baja. Restaurar la copia en el destino y verificar el inventario original antes de provocar la colisión. Exigir el error de tabla duplicada, comprobar el límite de la migración parcial y conservar esa base sin repararla.
6. Volver a restaurar la misma copia en otra base del destino. Verificar de nuevo el inventario antiguo, migrar a doce y contrastar el resultado con la referencia del origen. En la segunda tanda de Fluent se comparan nombres, orden y lote, salvo identificadores y fechas locales de ejecución. Para 3 → 12, la migración 5 genera fechas de alta nuevas. Solo se recuperan las fechas originales tras comprobar la coincidencia exacta de cada par grupo y usuario.
7. Vincular las preparaciones con ambas bajas. Exigir la reversión de la transacción si falta una cuenta del historial. Aplicar las bajas mediante el purgador real. La eliminación deliberada de los productos debe bloquear la conciliación y revertir sus cambios. Restaurar el control y conciliar dos veces sin duplicar operaciones. Cada fase se ejecuta en cuarentena. Ante un fallo, descartar el destino de ensayo.
8. Arrancar dos veces la aplicación de prueba sobre **la misma base conciliada**. Comprobar las peticiones en memoria y volver a comparar el inventario después de cada arranque. Solo entonces se escribe la marca de éxito de esa versión.

| Petición tras la conciliación y tras el reinicio | Resultado esperado |
| --- | --- |
| Consulta de cuenta sin contrato | 426 |
| Consulta con contrato 0.6 y sesión de control | 200 |
| Invitaciones solicitadas por el administrador anterior | 403 |
| Consulta con la sesión cerrada o cualquiera de las dos cuentas eliminadas | 401 |

## Reproducción

Desde `server/`, con los [requisitos del laboratorio](../../server/recovery/README.md#repetir-el-ensayo), ejecutar los siguientes comandos.

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py integrated
```

Para ver los pasos del coordinador directamente, usar `./recovery/rehearse.sh --integrated`. La CI exige las marcas `PASS integrated 3 -> 12` y `PASS integrated 8 -> 12` en orden, una vez cada una, y salida cero. Un filtro Swift vacío o una sola versión no bastan.

## Resultado local · 26 de diciembre de 2026

En macOS arm64 con Swift 6.4.4 y PostgreSQL 18.7 pasaron ambos recorridos y las 36 pruebas Python. La suite ordinaria informó de 214 pruebas en 14 suites con tres omisiones optativas. La prueba integral se ejecutó por separado en cada versión. También pasaron la restauración original, la conciliación de #54-J, la pérdida total y la monitorización.

Se repitieron ambos recorridos con el directorio temporal que prepara la CI, incorporando las pruebas fijadas de [#65](https://github.com/JFrancoG/SmartShoppingList/pull/65) y [#66](https://github.com/JFrancoG/SmartShoppingList/pull/66). Pasaron también los ensayos independientes de migración y fallos de borrado. La verificación en Linux corresponde a la CI de la revisión publicada.

## Límites

El procedimiento depende de un origen disponible para obtener el corte y las preparaciones. La pérdida del servidor antes del corte sigue requiriendo evidencia independiente de los cambios posteriores a la copia. El [testigo de #54-G](issue-54-independent-recovery.md) solo cubre las bajas. En este laboratorio, las claves, las bases y los archivos comparten máquina. No se han medido tiempos a escala real.

Los códigos HTTP corresponden a peticiones en memoria. No prueban clientes distribuidos, servicios reales de Apple, compras ni el aislamiento físico entre proveedores. Para una recuperación alojada siguen pendientes la equivalencia del esquema real, las claves, los derechos y resultados externos, el control de un único escritor y la autorización explícita de reapertura. El ensayo no habilita tráfico ni modifica Railway.
