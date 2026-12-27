# Interrupción de la confirmación de una baja · #54-AH

27 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#93](https://github.com/JFrancoG/SmartShoppingList/pull/93) en `3b3fe30`.

## Resultado que cambia la decisión de apertura

En [#54-AG](issue-54-receipt-continuity.md) el escritor esperaba al testigo y al registro de comprobantes. Se descartaba la respuesta después de que ambos hubieran aplicado el cambio. Aquí se interrumpe la espera mientras el testigo ya contiene la baja y el registro todavía no puede escribir su comprobante.

**En el laboratorio, cancelar la espera permitió que el servicio devolviera `accepted` con el comprobante externo todavía pendiente.** El registro local y la segunda sesión ya indicaban una baja. La consulta privada de estado también entró en espera durante su propia confirmación. Al interrumpir esa segunda espera devolvió la operación aceptada. El resultado de la consulta local por sí solo resulta insuficiente para certificar la recuperación en otro servidor.

Antes de adoptar este diseño hay que decidir cómo comunicar un resultado incierto al cliente, cómo conciliarlo sin repetir el intercambio con Apple y cómo autorizar al trabajador después de un reinicio. El comportamiento observado corresponde al servicio de pruebas conectado a la topología experimental. No se ha comprobado en producción.

## Qué comprueba cada fallo

La [prueba Swift](../../server/Tests/SmartShoppingListServerTests/InterruptedDeletion.swift) prepara tres cuentas con dos sesiones por cuenta. Cada fallo usa una operación distinta en el mismo historial. El [coordinador](../../server/recovery/interrupted_deletion.py) bloquea la tabla del suscriptor de comprobantes y exige tres observaciones antes de intervenir. El testigo ha avanzado una posición, el suscriptor está esperando el bloqueo y exactamente una conexión local del servicio identificada como `deletion_lab` espera en `SyncRep` durante `COMMIT`.

| Interrupción | Evidencia observada | Criterio de continuidad |
| --- | --- | --- |
| Cancelar la espera de la primera baja | El servicio devuelve `accepted` aunque el registro externo sigue atrasado | Retener la respuesta y las señales de consulta, impedir la purga y conciliar la operación original |
| Terminar la conexión PostgreSQL de la segunda baja | El servicio recibe un error de conexión. La baja ha quedado registrada localmente | No deducir una reversión del error. La autorización anterior no habilita esta baja |
| Perder el escritor durante la tercera espera | El testigo conserva tres eventos y solo hay dos comprobantes aplicados al comprobar la recuperación | Rechazar el corte incompleto y mantener la cuarentena en otro proceso, incluso después de soltar el bloqueo |

En las dos primeras operaciones, el filtro experimental retiene tanto el estado privado como la señal positiva de la segunda sesión. Representa la incertidumbre mediante un valor ausente. La segunda sesión consulta con su propio token sin recibir el secreto de la operación. El trabajador real intenta adquirir el trabajo. Un disparador del laboratorio rechaza la adquisición con `P5403` y la prueba exige que la cuenta siga presente y que no haya revocaciones.

Al liberar el suscriptor se contrastan origen, posición, cuentas, fechas y huellas con el testigo y el escritor mediante el [verificador compartido](../../server/recovery/receipt_continuity.py). La autorización vincula una operación y su cuenta con las huellas de sus dos sesiones sintéticas. Se vuelve a consultar el estado y se reintenta la petición original. El ensayo exige un único intercambio por cuenta, dos revocaciones simuladas distintas, estado final `completed`, eliminación de la cuenta y ningún segundo trabajo.

En el tercer fallo se detiene inmediatamente el escritor y se elimina su clúster desechable. Se pierde también un depósito y la clave activa. El mismo control que permite restaurar en #54-AG rechaza la falta de comprobante. Se guarda la decisión fuera del escritor y se comprueba desde un proceso nuevo. No se inicia una restauración parcial ni se reabre el servicio. Una entrega tardía requiere una nueva conciliación explícita. El ensayo termina en cuarentena.

## Repetición y evidencia

Seguir la [preparación local](../../server/recovery/README.md#repetir-el-ensayo). Desde `server/`, como usuario normal, con PostgreSQL 18, Swift 6.4 y el entorno Python activo, sin archivos de entorno de la aplicación, ejecutar

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py interrupted-deletion
python3 recovery/ci_rehearsals.py receipt-continuity
```

El [ejecutor de CI](../../server/recovery/ci_rehearsals.py) requiere siete resultados ordenados y salida cero. Comprueba la preparación de ambos registros, el bloqueo y la conciliación de cada una de las dos primeras operaciones, el rechazo tras perder el escritor y la persistencia de la cuarentena. Las pruebas negativas rechazan posiciones antiguas o adelantadas, historiales divergentes, un escritor todavía presente y la repetición de una recuperación bloqueada.

## Validación local

En macOS arm64 con Swift 6.4.4 pasaron los siete controles del ensayo con PostgreSQL 18.6 y 18.7. Pasaron 234 pruebas Python y la suite ordinaria de Swift informó de 223 pruebas en 14 suites con 12 omisiones condicionales. La prueba Swift de interrupción se ejecutó por separado en ambas versiones. También pasaron la [continuidad de comprobantes](issue-54-receipt-continuity.md), la [recuperación del testigo](issue-54-witness-recovery.md) y la [conciliación de respuestas perdidas](issue-54-uncertain-outcomes.md). Se mantiene el [aviso conocido de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571). La [CI remota](../setup/ci.md#recovery-checks) queda pendiente.

## Alcance

- Solo el laboratorio instala la autorización, el filtro de respuestas y el control del trabajador. Las tablas auxiliares se crean después de la copia inicial y desaparecen al terminar. No cambian las migraciones, la API, los clientes instalados ni Railway.
- El corte de conexión afecta al enlace entre el servicio y PostgreSQL. Quedan fuera el transporte HTTP de un dispositivo físico, la comunicación real con Apple y la interrupción de varios servidores independientes.
- Los tres clústeres usan sockets Unix privados en un equipo. La decisión de cuarentena sobrevive a un proceso nuevo mientras se conserva el directorio de control. No acredita custodia externa, recuperación del propio registro de comprobantes, protección ante retroceso simultáneo de los dos historiales ni autorización automática para abrir tráfico.
