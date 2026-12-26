# Smart List · Conciliación de una restauración aislada · #54-J

26 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#69](https://github.com/JFrancoG/SmartShoppingList/pull/69) en `c65f3c8`.

## Alcance

El [ensayo](../../server/recovery/reconcile.py) parte de una copia antigua del esquema actual y un corte final comprobado con el origen todavía disponible. El [purgador de #54-A](issue-54-backend-recovery.md) elimina las cuentas antes de conciliar. Sin embargo, la copia conserva una sesión que ya se cerró, una cesión pendiente que ya se aceptó y dos trabajos de borrado desactualizados. La prueba exige detectar esa situación y resolverla dentro de la cuarentena.

Ejecutar `./recovery/rehearse.sh --reconcile` desde `server/` con los [requisitos del laboratorio](../../server/recovery/README.md#repetir-el-ensayo). No recibe nombres de bases, credenciales ni destinos externos. La instancia de destino solo escucha en su socket Unix privado. El script comprueba la instancia, el nombre aleatorio de la base y el estado inicial. El servidor restaurado y sus trabajadores permanecen parados.

## Caso reproducible

1. Crear cuatro cuentas ficticias. En el grupo de control preparar una propuesta de cesión, tres productos y un derecho de Sandbox sintético. Dejar una baja aceptada y otra preparada. Tomar la copia cifrada.
2. Aceptar la cesión mediante la API. Comprobar que el administrador anterior pierde el acceso a las invitaciones. Cerrar la sesión del nuevo administrador y exigir HTTP 401 en la consulta de cuenta.
3. Completar la primera baja. Aceptar la segunda y purgar los datos con el trabajador real y un doble de Apple que rechaza las revocaciones. Esperar un solo trabajo pendiente con dos autorizaciones cifradas.
4. Sin escritores concurrentes, leer en una transacción de solo lectura y vista estable el identificador de origen, la posición de bajas, las filas necesarias para conciliar y una huella por tabla pública. Cifrar la evidencia junto con el nombre de la copia y el instante. Guardar una huella del corte por separado. La posición de bajas por sí sola puede coincidir antes y después de cerrar una sesión.
5. Detener el origen, retirar la clave activa, recuperar la copia con la clave de custodia y reaplicar las bajas. Verificar que ambas cuentas han desaparecido y que aún quedan las dos sesiones sin revocar y la cesión pendiente de la copia.
6. Comprobar el corte autenticado, su antigüedad inferior a 24 horas y la continuidad del historial. Bloquear las tablas y aplicar los cambios en una transacción. Comprobar restricciones, todas las huellas y los resultados de la tabla siguiente antes de confirmar. Repetir la conciliación sobre el mismo destino y exigir el mismo resultado.

| Área | Comprobación en el destino |
| --- | --- |
| Identidad | Sigue activa la sesión de control con su autorización. La sesión cerrada conserva la revocación. Solo se incorporan registros de reautenticación consumidos, sin nonce ni intercambio pendiente. |
| Administración | Se mantienen el creador y las dos pertenencias. La cesión aceptada da la administración al destinatario y se conserva el recibo de la operación. |
| Bajas | Los dos trabajos conservan identidad y comprobantes. Uno está completado con confirmación simulada. El otro permanece en `data_deleted` con su próximo intento y dos autorizaciones cifradas, sin bloqueo de ejecución heredado. Se conservan las dos señales de baja para los dispositivos. |
| Datos y derechos | Se comparan filas completas, incluidas las de productos, permisos, recibos, compras y recuperación de suscripciones. El derecho de control permanece intacto. Una discrepancia comercial impide confirmar la conciliación. |

## Pruebas de rechazo

- Retirar el archivo, alterar un byte y sustituirlo por otro archivo auténtico de la misma posición sin evidencia de cierre de sesión. Cada caso debe detenerse por su motivo previsto.
- Revocar además la sesión de control, alterar su derecho, retirar la pertenencia del destinatario y eliminar los productos, por separado. Comprobar que se modificó al menos una fila antes de cada prueba.
- Omitir por separado las autorizaciones pendientes, las sesiones y la cesión en la fase de aplicación. Se compara el estado completo anterior y posterior a cada rechazo para comprobar la reversión de la transacción.

La ejecución correcta termina con `PASS isolated reconciliation`. En macOS arm64, Swift 6.4.4 y PostgreSQL 18.7 pasaron este caso y los ensayos de restauración original, pérdida total y monitorización. La suite ordinaria informó de 213 pruebas en 14 suites con dos omisiones optativas. Pasaron también las 35 pruebas Python. La primera comparación detectó el registro técnico de reautenticación generado tras la copia. El ensayo conserva ese registro consumido y mantiene la comparación de la tabla completa.

## Límites operativos

- El resultado permite revisar la copia en aislamiento. No abre tráfico, ejecuta revocaciones externas ni decide si puede reanudarse el servicio. Las respuestas HTTP se verifican en el origen. En el destino se comprueba el estado persistido.
- El corte requiere un origen accesible y quieto. El [testigo de #54-G](issue-54-independent-recovery.md) cubre las bajas. Si se pierde el servidor sin este corte adicional, faltan pruebas de sesiones, cesiones y otros cambios. Mantener el aislamiento. Quedan pendientes el almacenamiento independiente de esa evidencia, la protección frente al retroceso y la exclusión del escritor anterior.
- El archivo y su huella comparten máquina con la custodia temporal. El archivo incluye material sensible sintético, se cifra en el laboratorio y se elimina junto con él. El inventario carga tablas pequeñas en memoria y presupone la misma versión de esquema. No usarlo para datos reales.
- Antes de reabrir hacen falta la comprobación de claves, la revisión de reintentos y resultados inciertos con Apple, el contraste de derechos con fuentes externas, la conciliación de cambios fuera del caso y la validación del cliente y del escritor único. Cualquier diferencia sin explicar mantiene el bloqueo. Seguir el [procedimiento de reapertura](issue-54-backend-recovery.md#procedimiento-pendiente-antes-de-habilitar-tráfico) y exigir autorización expresa.
