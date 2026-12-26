# Smart List · Identidad y renovación entre procesos · #54-U

26 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#80](https://github.com/JFrancoG/SmartShoppingList/pull/80) en `2e39447`.

## Qué ocurre durante el relevo

Dos procesos de Vapor atienden a la misma cuenta a través de sockets Unix distintos. Cada proceso tiene su propio coordinador de identidad y sus propias conexiones a un único PostgreSQL local. **Mientras siga vigente la reserva de renovación, el segundo proceso responde HTTP 503 y evita una segunda llamada a Apple.**

Cuando el origen cae, el destino espera a que caduque la reserva. Una renovación posterior satisfactoria permite volver a consultar la cuenta. La marca de incertidumbre se conserva porque se desconoce el resultado externo del intento interrumpido. Si el primer proceso sigue vivo y entrega una rotación válida fuera de plazo, el servidor invalida la concesión afectada. El cliente que la usaba necesita autenticarse de nuevo. Una segunda concesión de la misma cuenta sigue operativa.

Estos resultados corresponden al [servicio de identidad](../../server/Sources/SmartShoppingListServer/Identity/AppleAuthenticationService.swift) con un proveedor simulado. Se mantiene la [restricción de una réplica de aplicación](../setup/shared-shopping.md#https-y-alojamiento).

## Cómo reproducirlo

Desde `server/`, usar los [requisitos locales](../../server/recovery/README.md#repetir-el-ensayo). El ensayo se ejecuta como usuario normal, sin archivos de entorno en ese directorio.

```bash
swift build --build-tests --force-resolved-versions --jobs 3
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py identity
```

Para diagnóstico, ejecutar `./recovery/rehearse.sh --identity`. El [coordinador](../../server/recovery/identity.py) arranca el [servidor de prueba](../../server/Tests/SmartShoppingListServerTests/Identity/IdentityHandoffServer.swift) con `swift test --skip-build` y el filtro `identityHandoffServer`. La primera ejecución conserva el bloqueo de SwiftPM. Las demás usan `--ignore-lock` sobre el mismo paquete ya compilado. No compilar ni resolver dependencias en paralelo en el mismo árbol.

El coordinador crea cuentas ficticias mediante las rutas habituales de desafío e inicio de sesión. El cliente usa el contrato 0.6. Se adelantan en la base de prueba la antigüedad de validación de 24 horas y, cuando corresponde, el vencimiento de la reserva de un minuto. El vencimiento absoluto de la sesión permanece intacto. Los registros del doble identifican tipos de operación y procedencia de la credencial. Los comprobantes y las sesiones de los clientes se mantienen en memoria.

## Ocho condiciones exigidas por CI

| Caso | Evidencia necesaria |
|---|---|
| 1. Renovación concurrente | El destino obtiene 503 sin llamar al proveedor ni cambiar la reserva. Tras la primera respuesta correcta, lee la cuenta y en la siguiente renovación utiliza la credencial rotada por el origen. La versión de clave activa cambia de `v1` a `v2`. |
| 2. Respuesta tardía | El destino sustituye la reserva vencida. La respuesta tardía del origen recibe 401, se solicita revocar la credencial recibida y la concesión queda invalidada en ambos procesos. La segunda sesión independiente funciona. |
| 3. Cierre de sesión | El destino confirma el cierre con 204 mientras el origen espera. La petición en curso termina con 401 y la sesión permanece cerrada. |
| 4. Indisponibilidad temporal | El doble falla y la consulta recibe 503. El reintento conserva la sesión y recupera el acceso sin borrar la incertidumbre. |
| 5. Rechazo de Apple | Un `invalid_grant` simulado revoca la concesión y su sesión. Otra concesión del mismo titular sigue funcionando. |
| 6. Baja concurrente | Otra sesión acepta la baja. El trabajador espera a la renovación, el origen responde 401 y las cuatro credenciales previstas pasan por revocación. Se comprueban la purga, el recibo original y la ausencia de material pendiente. |
| 7. Pérdida del proceso | El origen confirma la orden de interrupción y se termina a sí mismo durante la llamada simulada. El cliente pierde la conexión sin respuesta. El destino rechaza el reintento prematuro, recupera el trabajo tras el vencimiento y conserva la incertidumbre. |
| 8. Reinicio | Un tercer identificador de proceso acredita el reinicio. Se comprueban los accesos vigentes, los rechazos, el recibo de baja y el uso de las credenciales rotadas en ambos sentidos. |

El [ejecutor de CI](../../server/recovery/ci_rehearsals.py) exige las ocho marcas en orden y sin duplicados. Solo acepta el fallo deliberado del origen con confirmación previa y desconexión del cliente. El destino y el nuevo proceso deben salir correctamente antes de la última marca.

## Verificación local

En macOS arm64 con Swift 6.4.4 y PostgreSQL 18.7 pasaron dos ejecuciones consecutivas con las ocho marcas. También pasaron los ensayos de [relevo de trabajadores](issue-54-worker-handoff.md), [cambio de tráfico](issue-54-traffic-cutover.md) y [respuestas perdidas](issue-54-uncertain-outcomes.md).

La suite ordinaria de Swift registró 216 pruebas en 14 suites con cinco omisiones previstas, entre ellas el servidor del ensayo. Pasaron 98 pruebas Python sin omisiones tanto en el árbol de trabajo como en la carpeta preparada con los archivos fijados de #65 y #66. La compilación solo emitió el aviso conocido de [JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571). La [ejecución remota en Linux](../setup/ci.md#recovery-checks) queda pendiente.

## Límites

Los procesos comparten máquina, reloj, escritor y versiones de claves ficticias. La caída interrumpe una petición pendiente. El doble no acredita qué habría hecho Apple con una credencial ya rotada en sus sistemas. Las comprobaciones de revocación verifican las llamadas simuladas y el estado local.

Antes de ampliar réplicas hay que probar el aislamiento entre máquinas, el reparto real de tráfico, la distribución de claves, el [relevo de trabajadores](issue-54-worker-handoff.md) y la integración autorizada con Apple. El ensayo no usa Railway, Sandbox, producción ni cuentas reales.
