# Smart List · Validación local de servidor y recuperación · #54

Actualizado el 25 de diciembre de 2026. Solo datos sintéticos. Ningún comando de esta guía requiere credenciales de Apple ni acceso al proveedor.

## Diagnósticos

El arranque limita el detalle de los registradores a info o superior. Las peticiones se resumen por plantilla de ruta, estado y rango de duración. Los tests requestDiagnostics cubren cabeceras, URL, cuerpo, ruta desconocida y errores. La prueba adicional en loopback con LOG_LEVEL=trace incluyó 200, 400, 401 y 404.

Los identificadores de invitación, grupo, tienda y producto siguen viajando en las rutas. No introducir secretos en URL. Al desplegar en Sandbox, enviar marcadores sintéticos distintos por campo, revisar por separado salida del proceso, HTTP del proveedor, proxy y PostgreSQL, y registrar dónde aparecen y durante cuánto tiempo. El filtro de Vapor solo cubre la aplicación.

## Recuperación con el origen apagado · #54-A

El [laboratorio de recuperación](../../server/recovery/README.md) permite conservar las copias cifradas y exportar el historial de bajas por separado. Incluye la preparación del entorno, los comandos de operación, una propuesta de programación y los criterios para detener la restauración.

En el ensayo local con PostgreSQL 18.6 se apagó el origen, se retiró la clave activa y se recuperó la clave de custodia. La segunda instancia eliminó una cuenta pendiente en la instantánea y otra aceptada después. Se conservaron la cuenta de control, su sesión, su autorización, su grupo y sus tres productos. Se comprobaron también los rechazos por manipulación, clave incorrecta, historial incompleto o anterior al corte y pérdida de cobertura al caducar los registros.

El alcance es local. La copia de custodia y el historial se ensayan en directorios separados de la misma máquina. El [ensayo de pérdida total de #54-G](issue-54-independent-recovery.md) cubre una baja antes de la siguiente exportación mediante un suscriptor síncrono. Siguen pendientes la separación física, la validación en el proveedor y la entrega real de alertas. La base restaurada permanece aislada.

## Ensayo inicial con Docker

Desde la raíz, con Swift y Docker local, ejecutar lo siguiente.

```bash
cd server
./rehearse-recovery.sh
```

El script usa la imagen fijada en Compose, dos PostgreSQL desechables en memoria y puertos aleatorios de loopback. Comprobar que se ejecuta y pasa exactamente una prueba. La suite ordinaria omite este ensayo. Al salir, el script retira solo los contenedores que creó.

1. Preparar las migraciones reales, dos cuentas, dos grupos y tres productos por grupo.
2. Generar pg_dump en formato personalizado y cifrar con AES-GCM y clave efímera. Solo el archivo cifrado se escribe en el directorio temporal privado.
3. Eliminar una cuenta en origen con el servicio y trabajador reales y un doble de Apple.
4. Rechazar una clave incorrecta y una copia alterada antes de entregar datos a pg_restore. Comprobar igualdad de bytes. Restaurar en una transacción en la segunda instancia sin arrancar el servicio.
5. Constatar que la instantánea antigua contiene la cuenta borrada. Aplicar dos veces el mismo identificador de baja mediante el purgador del servidor bajo bloqueo exclusivo. Verificar ausencia de la cuenta, sesión y concesión, y conservación del grupo, sesión y tres productos del control.

El identificador posterior a la copia se simula en memoria. Esta prueba acotada no recupera las operaciones de Apple, las bajas en curso ni los cambios legítimos posteriores. La clave desaparece al terminar. El ensayo no genera una copia reutilizable ni programa tareas.

## Procedimiento pendiente antes de habilitar tráfico

- Configurar por entorno copia diaria cifrada independiente, retención y eliminación verificables, claves recuperables separadas, alertas por fallo y ensayo periódico. Medir pérdida máxima y tiempo hasta recuperación con volumen representativo.
- Conservar fuera del dominio de fallo de la copia un registro protegido de eliminaciones aceptadas, con cobertura verificable hasta el corte. Definir su retención según la última copia restaurable. Si hay huecos, detener la recuperación.
- Aislar red y credenciales, detener escritores, tareas y notificaciones. Comprobar origen, entorno, integridad, versión y migraciones antes de restaurar en una base vacía. [Opciones y precauciones de pg_restore](https://www.postgresql.org/docs/18/app-pgrestore.html).
- Reconciliar bajas, sesiones revocadas, trabajos de Apple y compras con fuentes posteriores al corte. No inferir el estado actual a partir de la copia. Comprobar contenido compartido y controles intactos. Bloquear el acceso si falta evidencia.
- Registrar resultados sin datos personales. Reabrir solo tras decisión explícita. Si falla la validación, mantener la instancia aislada y conservar el origen intacto.

## Separación de entornos

Con PostgreSQL de pruebas disponible, ejecutar desde server la compilación con swift build --build-tests --force-resolved-versions y después swift test --skip-build. Los siguientes casos se pueden seleccionar con --filter.

- storeDeploymentBoundary comprueba los dos arranques con compras ausentes, coherentes o cruzadas. Sin proveedor de compras, el despliegue mantiene su propio entorno de verificación.
- sandboxEvidenceCannotExtendProduction comprueba una cadena activa, transacción y notificaciones incompatibles, y una consulta sin estado de producción utilizable. En este último caso el servicio devuelve 503 y conserva los derechos anteriores.
- sharedQuotaDeploymentBoundary comprueba en ambas direcciones el límite de cincuenta productos por tienda para un miembro cuyo administrador solo tiene Premium en el otro entorno. Con un permiso válido en el mismo entorno se admiten cincuenta y uno.

La configuración de base de datos se verifica aparte. Estas pruebas no identifican el destino real de DATABASE_HOST ni acreditan la sustitución física de TestFlight por App Store. Antes de activar un entorno, comprobar sus referencias de base, secretos, URL de notificaciones y evidencia de distribución. Preservar sesiones, borradores, invitaciones y operaciones pendientes de cada instalación al cambiar de distribución.
