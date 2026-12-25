# #54-E · Recuperación de una baja interrumpida

25 de diciembre de 2026 · [Seguimiento en #54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base `fd4fed7`

El cliente pierde la respuesta después de que el servidor acepte la baja. Con el justificante guardado antes del envío puede consultar el resultado tras dos caídas del proceso. El ensayo comprueba que solo se completa una baja y que el administrador conserva el acceso a la lista y a su producto.

## Reproducción

Usar una copia de trabajo sin archivos `.env`, `.env.testing` ni `.env.development` en `server/`. Ejecutar como usuario sin privilegios con Swift 6.4, Python 3.8 o posterior y las herramientas de PostgreSQL 18.6 en `PATH` (`initdb`, `pg_ctl`, `createdb` y `psql`). Desde la raíz del repositorio ejecutar lo siguiente.

```sh
cd server
swift build --build-tests --force-resolved-versions
python3 rehearse-deletion.py
```

El [coordinador](../../server/rehearse-deletion.py) crea un directorio privado en `/tmp` y un clúster desechable sin escucha TCP. Lanza el [servidor de prueba](../../server/Tests/SmartShoppingListServerTests/Resilience/DeletionRehearsalServer.swift) tres veces sobre el mismo socket de PostgreSQL. Vapor escucha en un puerto dinámico de `127.0.0.1`. No hace falta Docker ni configurar `SL_DELETION_LAB` a mano. El coordinador proporciona esa variable al test, detiene el clúster y elimina los temporales al salir. Los registros de cada proceso permanecen dentro del directorio temporal.

El resultado correcto exige las cuatro líneas `PASS` y código de salida cero. Las dos primeras ejecuciones del test terminan de forma intencionada con `SIGKILL`. Un tiempo de espera agotado no cuenta como pérdida de respuesta.

## Comprobaciones

| Fase | Interrupción y resultado exigido |
|---|---|
| Aceptación | Durante el intercambio simulado con Apple, el duplicado recibe 401. Se retiene la respuesta 202 después del commit. Hay un único trabajo aceptado, la sesión saliente está deshabilitada y repetir el envío falla. Al finalizar el proceso, el cliente detecta la desconexión. |
| Purga | Un trigger detiene el borrado final del usuario dentro de la transacción. Tras finalizar el servidor y cancelar la sentencia en espera, permanecen ambos usuarios y los dos productos originales. No aparecen revocaciones parciales. El trabajo conserva su reserva temporal. |
| Reinicio | El justificante original indica `accepted` y un secreto diferente recibe 404. Al vencer la reserva, el proceso de baja retoma el trabajo. Las dos revocaciones fallan ante el proveedor simulado. El estado pasa a `data_deleted` con dos credenciales cifradas para el reintento. El administrador consulta Mercado por HTTP y solo ve Pan. |
| Reintento | Al recuperar el proveedor, se reintenta cada revocación una vez. El mismo justificante devuelve `completed` y `confirmed`. Sigue habiendo un único trabajo y no quedan credenciales de revocación pendientes. Pan conserva su fila original y la sesión del administrador sigue operativa. |

## Evidencia y límites

Validado en macOS con Swift 6.4.4, Python 3.14 y PostgreSQL 18.6. Compilación limpia con el [aviso conocido de JWTKit, EXC-001](../dependency-exceptions.md). El ensayo pasó las cuatro fases. En otro clúster local, `swift test --skip-build` informó de 213 pruebas en 14 suites sin fallos. La ejecución ordinaria omite dos ensayos opcionales. Se ejecutó el de baja por separado. La restauración cifrada queda fuera de esta comprobación.

Para reproducir el orden de los fallos, el primer proceso arranca sin el trabajador de bajas. Los dos siguientes usan el ciclo de vida habitual. Se adelantan en PostgreSQL el vencimiento de la reserva y la fecha del reintento. El ensayo verifica la reanudación, sin medir la espera real de dos y cinco minutos.

Los datos y el proveedor Apple son sintéticos. Siguen pendientes la pérdida de respuesta controlada con un cliente distribuido y su correlación con el servicio alojado. Esta ejecución no accede a Sandbox, producción ni cuentas Apple reales.
