# Smart List · Continuidad de dominios, HTTPS e invitaciones · #54-V

26 de diciembre de 2026 · [#54](https://github.com/JFrancoG/SmartShoppingList/issues/54) · Base [#81](https://github.com/JFrancoG/SmartShoppingList/pull/81) en `0d73dd0`.

## Decisión pendiente antes de cambiar de alojamiento

**Conservar ambos orígenes HTTPS es la vía de menor impacto para clientes instalados.** La [app actual](../../ios/SmartShoppingList/SmartShoppingList/App/AppEnvironment.swift) lleva incorporadas las URL de Railway. Antes de retirar el servicio hay que demostrar que se puede mantener cada dirección anterior o distribuir y verificar una transición explícita. El ensayo no presupone que los subdominios del proveedor se puedan trasladar.

| Cambio en una actualización | Enlace anterior entregado al parser | Sesión, operaciones pendientes y borrador |
|---|---|---|
| Mismos orígenes, servidor o certificado distinto | Aceptado si sigue siendo válido | Se conserva el acceso al mismo almacenamiento |
| Solo cambia la API | Se reconoce, pero falta demostrar que sigue apuntando a la misma cuenta y base | Se abre un espacio separado |
| Solo cambia el origen de invitaciones | Rechazado | Se abre un espacio separado |
| Cambian ambos | Rechazado | Se abre un espacio separado |
| Se recupera la configuración inicial | Se reconoce de nuevo | Se recupera el estado original si se conservó |

El [almacenamiento](../../ios/SmartShoppingList/SmartShoppingList/App/SharedAppStorage.swift) usa la pareja de orígenes normalizados. La producción histórica conserva su ubicación original. El [parser](../../ios/SmartShoppingList/SmartShoppingList/Services/SharedAPI/SharedAPIConfiguration.swift) exige HTTPS, host y puerto del entorno resuelto. Una redirección HTTP no cambia estas decisiones. Que el parser reconozca el enlace tampoco garantiza la entrega por iOS ni la autorización del servidor.

## Reproducción local

Desde `server/`, seguir los [requisitos del laboratorio](../../server/recovery/README.md#repetir-el-ensayo). Ejecutar como usuario normal sin archivos de entorno ni otra sesión de SwiftPM en el mismo árbol.

```bash
swift build --build-tests --force-resolved-versions --jobs 4
python3 recovery/check_archive_tests.py
python3 recovery/ci_rehearsals.py domains
```

Para diagnóstico, ejecutar `./recovery/rehearse.sh --domains`. La [prueba Swift](../../server/Tests/SmartShoppingListServerTests/IntegratedRecovery.swift) arranca sobre un esquema vacío de tres migraciones, aplica las actuales y crea dos cuentas sintéticas. Dos instancias de Vapor en un proceso usan sockets Unix distintos y el mismo PostgreSQL desechable. Cada respuesta identifica el nodo mediante una cabecera exclusiva de prueba.

El [cliente y el intermediario](../../server/recovery/domains.py) usan TLS real sobre pares de sockets Unix. La confianza se limita al contexto SSL de la prueba. Se crean certificados efímeros y se elimina el archivo temporal de la clave tras cargarlo. No se modifica la confianza del sistema. `links.test` es el origen que emite Vapor en pruebas. `next.test` solo expone la asociación y la página anónima. El laboratorio no consulta DNS ni conecta con Railway o Apple.

### Seis comprobaciones obligatorias en orden

1. Rechazar autoridad desconocida, nombre de certificado incorrecto y cabecera Host discordante. Exigir en ambos dominios un AASA JSON con una única app y ruta `/invite/*`, sin redirección ni cookie. Rechazar el acceso a la API por el dominio candidato.
2. Exigir 426 sin el contrato. Con el contrato 0.6, crear un grupo y tres invitaciones en origen. Caducar una en la base temporal y revocar otra por API. El secreto permanece en el fragmento del enlace, fuera del GET público.
3. Renovar el certificado y comprobar que el cliente observa otra hoja válida. Probar destino, volver al origen y pasar otra vez a destino. Verificar la misma cuenta y página pasiva en cada paso. Rechazar altas en destino durante la prueba de lectura y comprobar que ninguna invitación se consumió.
4. Admitir escrituras y repetir la operación original de grupo con su identificador. Exigir la misma respuesta y un único grupo. Bloquear la vuelta al origen tras el primer envío. Exigir 410 y el motivo correcto para cada enlace inválido sin crear pertenencias.
5. Previsualizar y aceptar en destino la invitación válida del origen. Repetir la aceptación con la misma cuenta. Verificar en PostgreSQL qué invitación aceptó y quién lo hizo.
6. Tras detener ambos servidores HTTP, comprobar una sola pertenencia del invitado. El proceso Swift debe terminar correctamente y dejar la marca final. La [CI](../setup/ci.md#recovery-checks) rechaza pasos ausentes, repetidos o desordenados.

El bloqueo de vuelta de este intermediario es local y en memoria. La prueba de coordinación persistente y de pérdida de respuesta corresponde a [#54-S](issue-54-traffic-cutover.md).

### Cliente iOS

En un simulador aislado con el esquema `SmartShoppingList`, ejecutar estos conjuntos en los planes indicados.

- **Fast** · [SharedAPIConfigurationTests](../../ios/SmartShoppingList/SmartShoppingListTests/SharedAPIConfigurationTests.swift) y [AppBootstrapTests](../../ios/SmartShoppingList/SmartShoppingListTests/AppBootstrapTests.swift). Comprobar enlaces históricos de producción y Sandbox, rechazo cruzado, origen candidato y entrega durante el arranque.
- **Integration** · [SharedAppStorageTests](../../ios/SmartShoppingList/SmartShoppingListTests/SharedAppStorageTests.swift) y `AppBootstrapTests`. Verificar los tres cambios de origen en Keychain y archivos temporales. Reabrir el origen con mayúsculas y puerto 443 explícito. Recuperar sesión, invitaciones, operación, verificación de compra y borrador tras usar el otro espacio.

Las pruebas de iOS ejercitan los componentes reales por separado del cliente HTTPS del laboratorio. No instalan una versión de distribución encima de otra ni modifican la configuración de la app.

## Antes de retirar un origen

1. Inventariar por entorno versiones instaladas, API, enlaces, [dominios asociados](../../ios/SmartShoppingList/SmartShoppingList/Resources/Configuration/SmartShoppingList.entitlements), AASA, certificados y URL de notificaciones de App Store. Mantener separación entre producción y Sandbox y una sola réplica activa del MVP.
2. Si cambia un dominio, preparar una versión de transición y acordar cuánto tiempo se mantendrá el servicio anterior. Verificar en la app firmada y en dispositivo los enlaces antiguos y nuevos con instalación limpia, actualización, arranque en frío y app abierta. Comprobar también permisos, caducidad y revocación en servidor. No reenviar credenciales ni secretos a otro host.
3. Bloquear el cambio si hay trabajo inaccesible. Conciliar operaciones, verificaciones y bajas pendientes contra su origen y cuenta. Probar la recuperación del borrador y la reautenticación cuando corresponda. Cualquier traslado de datos locales requiere un procedimiento explícito y reversible.
4. Validar DNS, cadena TLS pública, renovación, cachés, conexiones persistentes, registros sin secretos y asociación efectiva de Apple en el proveedor elegido. Ensayar el retorno antes de abrir escrituras. Tras un envío incierto, detener el tráfico, conciliar y recuperar hacia delante sin reactivar el escritor anterior.

Ni el cambio de proveedor ni la retirada de un dominio quedan autorizados por este ensayo.

## Evidencia local del 26 de diciembre

En macOS, con Swift 6.4.4 y PostgreSQL 18.7, pasaron los seis pasos dos veces mediante el ejecutor de CI y una vez más tras compilar en una carpeta aislada con los archivos fijados de #65 y #66. Pasaron los 104 controles Python en ambas carpetas y los ensayos de disponibilidad y cambio de tráfico que comparten el lanzador. La suite ordinaria de servidor registró 217 pruebas en 14 suites con seis omisiones previstas para laboratorios específicos. Persiste el [aviso externo de JWTKit](../dependency-exceptions.md#exc-001--manifiesto-swift-64-de-jwtkit-571).

Con Xcode 27.3 e iPhone 18 Pro simulado en iOS 27.3 pasaron las 10 pruebas seleccionadas de Fast y las 3 de Integration. Quedan pendientes la CI remota en Linux, el alojamiento y la validación en dispositivo físico.
