# SmartShoppingList

[Español](#es) · [English](#en) · [Documentación / Documentation](#docs)

<a id="es"></a>

## Español

Lista de compra compartida para iPhone y iPad, desarrollada para **ACoding Hackathon 2026 · 27 de septiembre**. Dicta o escribe los productos y la tienda para añadirlos a la lista de tu grupo. Durante la compra, marca los productos y confirma solo los seleccionados; los demás siguen pendientes.

**Demo:** [Ver el vídeo en YouTube](https://www.youtube.com/shorts/zHynGpQbE8U).

### Qué puedes hacer

- **Compartir la compra:** iniciar sesión con Apple, crear un grupo e invitar a otra persona mediante un enlace. Cuenta, grupo e invitaciones se gestionan desde **Ajustes**.
- **Gestionar el grupo:** consultar miembros, proponer y aceptar el traspaso de administración y salir desde **Ajustes → Miembros y administración**. El último miembro confirma expresamente el cierre. Requiere servidor con el contrato 0.2.0.
- **Cambiar de grupo:** elegir explícitamente entre tus pertenencias desde Añadir, Comprar o Ajustes; la selección se recuerda por cuenta en este dispositivo. Requiere el contrato 0.3.0. La admisión conserva un grupo gratuito; el contrato 0.5 incorpora la ampliación por compras verificadas y distingue grupo de consulta local de grupo gratuito elegido por cuenta. El selector no concede pertenencias ni cambia permisos.
- **Gestionar tiendas y capacidad:** desde **Ajustes → Tiendas y capacidad**, consultar el uso del grupo y sus tiendas activas/archivadas. El administrador puede archivar una tienda sin pendientes para liberar plaza y restaurarla expresamente cuando haya capacidad. Conserva identidad e historial. Requiere el servidor y cliente con contrato 0.4.0.
- **Añadir por voz o texto:** Speech transcribe y Foundation Models identifica productos, cantidades y tiendas. Si los datos están completos, **Confirmar** en el aviso los añade directamente a la lista. El borrador se abre para corregir errores de identificación, completar datos o cuando eliges **Editar**.
- **Añadir a mano:** introducir producto, cantidad opcional y tienda sin Apple Intelligence. Con un grupo activo, **Añadir producto** guarda esa entrada directamente; sin grupo, **Guardar producto** la conserva en el borrador local. Los controles manuales se muestran cuando el modelo no está disponible o al recuperar y editar una propuesta; no dependen de haber iniciado sesión ni de tener grupo.
- **Consultar y comprar:** elegir una tienda o buscarla por voz, actualizar sus pendientes, editar o cancelar productos y confirmar una compra parcial. Los checks son locales hasta pulsar **Confirmar compra**.
- **Usar Siri y Atajos:** añadir al borrador o a una tienda existente de la lista mediante dos acciones independientes. La acción de lista pregunta por producto, cantidad y tienda; si la tienda es desconocida o ambigua, abre el borrador para revisarlo.
- **Trabajar en español o inglés:** interfaz, permisos, avisos y acciones de Siri localizados. Los nombres introducidos por las personas conservan su idioma.

El servidor conserva las entradas compradas y canceladas, sus datos originales y, cuando hay compra, quién la confirmó y cuándo. Este es el historial mínimo; no hay una pantalla de historial. Los reintentos de una misma operación conservan su identidad para evitar duplicados. Dos altas voluntarias del mismo producto son operaciones distintas.

### Requisitos y tecnología

| Componente | Requisitos |
|---|---|
| App | **Smart List** en el dispositivo; iPhone/iPad con iOS/iPadOS **27.0 o posterior**. Mac y Mac Catalyst no son destinos de la app. |
| Compilación iOS | **Xcode 27.1 o posterior**, con SDK 27.1 o posterior. La adaptación a iPhone Duo usa APIs protegidas por disponibilidad. |
| Voz e IA | Permiso de micrófono y soporte de transcripción para el dispositivo y el idioma. La interpretación requiere un dispositivo y un modelo compatibles, Apple Intelligence activada y soporte del idioma elegido. La consulta de tiendas por voz y Siri tradicional no requieren Foundation Models. |
| Servidor nativo | **Swift 6.4**, macOS **26.2 o posterior** y Docker Desktop para PostgreSQL local. También se proporciona un contenedor Linux. |
| Acceso compartido | Conexión de red, firma con Sign in with Apple y Associated Domains, backend HTTPS y PostgreSQL configurados. |

La app utiliza **Swift 6, SwiftUI, concurrencia estricta, Speech, Foundation Models, App Intents y StoreKit**, sin dependencias de terceros. Conserva el borrador en almacenamiento local y las credenciales en Keychain. El servidor usa **Vapor 4.122.2, Fluent/PostgreSQL y JWTKit**; `Package.resolved` fija las dependencias. Los tests de lógica de ambos componentes usan **Swift Testing** y los targets propios tratan warnings como errores, con [excepciones externas documentadas](docs/dependency-exceptions.md).

### Ejecutar la app

Desde la raíz del repositorio:

```bash
open ios/SmartShoppingList/SmartShoppingList.xcodeproj
```

1. Selecciona el esquema **SmartShoppingList** y un iPhone, iPad o simulador compatible.
2. En **Signing & Capabilities**, configura la firma para el App ID autorizado. El proyecto usa `com.plusprojects.SmartShoppingList`, Sign in with Apple y Associated Domains.
3. Debug usa el contexto Sandbox. Release verifica el entorno de la transacción de la app firmada por Apple antes de cargar sesión y datos: Sandbox en TestFlight y producción para evidencia Production. Si no puede verificarlo, ofrece reintentar sin elegir un servidor por defecto. Consulta el [diseño de entornos](docs/architecture/distribution-environments.md).
4. Ejecuta la app. Abre **Ajustes**, inicia sesión con el botón nativo de Apple y crea un grupo o acepta una invitación. El acceso se prepara automáticamente; el botón se habilita cuando termina la conexión. Si falla, aparece **Reintentar**. La entrada manual y el borrador local permiten explorar la app sin un grupo.

El acceso al servicio existente requiere firma y capacidades compatibles con su App ID registrado. Para desplegar una instancia propia, configura conjuntamente la identidad Apple del servidor, los identificadores de la app, ambos orígenes HTTPS, Associated Domains y el archivo AASA; cambiar solo el equipo de firma no configura la colaboración. La [guía del recorrido compartido](docs/setup/shared-shopping.md) detalla las variables y los secretos necesarios. Ninguna clave privada pertenece al cliente ni al repositorio.

### Ejecutar el servidor y sus pruebas

Con Docker Desktop iniciado, desde la raíz:

```bash
cd server
docker compose --profile testing up -d --wait db db-test
swift build --build-tests --force-resolved-versions
swift test --skip-build
swift run --skip-build SmartShoppingListServer serve --hostname 127.0.0.1 --port 8081
```

En otra terminal:

```bash
curl --fail http://127.0.0.1:8081/hello
```

`db` utiliza el puerto 5432 y conserva los datos de desarrollo en el volumen `db_data`. `db-test` utiliza el puerto 5433 y una base temporal aislada. Las credenciales de Compose son ejemplos locales. El servidor aplica sus migraciones al arrancar; `/hello` comprueba respuesta HTTP, no un inicio de sesión ni una consulta a PostgreSQL.

El arranque local y las pruebas automáticas no necesitan credenciales Apple. Para autenticar usuarios reales, completa la configuración de `server/.env.example` en un `.env` local o en el gestor de secretos del alojamiento. El [README del servidor](server/README.md) amplía los comandos, variables y ejecución Linux. Una app física necesita un backend HTTPS accesible; `127.0.0.1` del Mac no es una URL de servidor válida para el iPhone.

Para detener el entorno, desde `server/`, usa `docker compose --profile testing stop`. Conserva el volumen de desarrollo y descarta los datos temporales de pruebas. No uses `down -v` si necesitas conservar la base. Una recuperación del servicio alojado requiere tanto la copia de PostgreSQL como las claves de cifrado de concesiones Apple, según la [guía de configuración](docs/setup/shared-shopping.md).

### Demostración con dos personas

Prepara dos clientes instalados, dos Apple IDs diferentes, conexión al mismo backend y una de las cuentas sin grupo para aceptar la invitación. Para este ejemplo, usa la app y Siri en español. Para la parte de IA, utiliza un entorno con Foundation Models disponible; comprueba por separado la captura de voz.

1. En el primer cliente, abre **Ajustes**, inicia sesión con Apple y crea un grupo. Desde **Invitaciones → Crear invitación → Compartir invitación**, envía un enlace al segundo usuario.
2. Abre el enlace en el segundo cliente, inicia sesión si es necesario y pulsa **Aceptar invitación** en **Ajustes**.
3. En **Añadir**, dicta «Comprar jabón, cerveza y yogures en Mercadona» y pulsa **Terminar dictado**; si usas el campo de texto, escribe los productos y la tienda y pulsa **Interpretar texto**. Cuando la identificación es correcta, **Confirmar** en el aviso añade los productos directamente a la lista. Si faltan datos o hay errores, corrígelos en el borrador; **Editar** también permite abrirlo voluntariamente. Sin IA, introduce cada producto mediante **Añadir a mano → Añadir producto**.
4. En el segundo cliente, abre **Comprar**, selecciona Mercadona y pulsa **Actualizar**. Deben aparecer los productos compartidos; la sincronización se solicita expresamente.
5. Añade dos productos más para tener cinco pendientes. Marca tres y pulsa **Confirmar compra**. Actualiza el otro cliente: deben quedar los dos no seleccionados.
6. Desliza una fila a la izquierda para editar un pendiente y guarda los cambios. En otra fila, **Quitar → Ya no lo necesitamos** cancela el producto sin registrarlo como comprado. Cierra y vuelve a abrir la app para comprobar los datos conservados.
7. Como extra, di «**Añade a mi lista de la compra en Smart List**». Responde producto, cantidad y una tienda existente. Tras confirmar el servidor, **Ver lista** abre esa tienda. La acción **Añadir producto al borrador** conserva la revisión local.

El recorrido manual no acredita voz o IA. Siri usa frases publicadas y preguntas explícitas; la comprensión conversacional de Siri AI queda fuera de esta versión.

### Pruebas y alcance de la validación

- **iOS:** selecciona **Fast** o **Integration** en el esquema y ejecuta **Product → Test**. Ambos planes usan Swift Testing; Fast cubre reglas y coordinación, e Integration persistencia local y Keychain. No necesitan micrófono, modelos ni una sesión Apple real.
- **Interfaz iOS**. El plan **ShoppingUI** ejecuta los recorridos de Comprar y Ajustes con datos locales de Debug en un simulador. **ShoppingWeb** comprueba Safari integrado en ES y EN con el [ensayo local de Pages](web/README.md#ensayo-local-de-cloudflare-pages) en ejecución. Vuelve a **Fast** al terminar.
- **Servidor:** los comandos anteriores compilan y ejecutan pruebas HTTP con PostgreSQL aislado, autorización, concurrencia, compras, cancelaciones e idempotencia. `swift build --build-tests` por sí solo no ejecuta pruebas. La [validación Release del 27 de septiembre](docs/validation/server-release-2026-09-27.md) acredita 82 pruebas en 8 suites y el arranque del ejecutable nativo.
- **CI.** GitHub Actions valida el contrato y el diseño, ejecuta las pruebas del servidor en Linux arm64 y comprueba el arranque de la imagen Release en Linux amd64. La guía distingue esas comprobaciones de las pruebas iOS en Xcode. [Workflow](https://github.com/JFrancoG/SmartShoppingList/actions/workflows/ci.yml) · [Guía de CI](docs/setup/ci.md)
- **Evidencia real:** los [informes de validación](docs/validation/) distinguen pruebas automatizadas, simulador y dispositivos. [La issue de Siri](https://github.com/JFrancoG/SmartShoppingList/issues/10) recoge la confirmación física final en español e inglés del 27 de septiembre.

La [compilación Release del 27 de septiembre](docs/validation/release-2026-09-27.md) se ha verificado de nuevo sobre el commit publicado `99efa02`, incluidos los últimos textos e icono de cierre, para iOS físico con Xcode 27.2 beta: 0 errores y 0 warnings, con firma de desarrollo. El ajuste posterior de acceso automático con Apple también supera Release y 287 casos Fast. El usuario confirma después el arranque y los últimos cambios, incluido el botón manual, en iPhone 17 Simulator con iOS 27.0; no especifica la configuración de ese ensayo. El usuario confirmó el arranque Release anterior en iPhone 11 y después la compilación para iPhone 11 y 14 tras esos ajustes, sin especificar la configuración de estas últimas. Queda por consolidar la cobertura completa de accesibilidad de la UI final; el arranque reciente en el mínimo iOS 27.0 queda confirmado en simulador. Las pruebas focalizadas de VoiceOver, texto grande, colores y posturas Duo no equivalen a una validación global. El dictado en simulador tiene limitaciones documentadas; usa un entorno comprobado para la demo. El mínimo configurado de iOS 27.0 no debe confundirse con el SDK 27.1 requerido para compilar.

El MVP contempla un grupo por cuenta y refresco explícito. No incluye sincronización en tiempo real, uso sin conexión completo, precios, recetas, sugerencias ni órdenes de compra/cancelación por voz. El [alcance aprobado](docs/mvp-spec.md) y [GitHub Issues](https://github.com/JFrancoG/SmartShoppingList/issues) mantienen las decisiones y el seguimiento de la entrega.

La evolución posterior incorpora [pertenencias múltiples y selección local (#35)](docs/contracts/group-memberships.md) y [cupos con archivo/restauración de tiendas (#37)](docs/contracts/store-quotas.md). Conserva datos y borradores al cambiar de grupo y mantiene los reintentos en su destino original. Con varias pertenencias, el atajo de lista guarda en el borrador para revisar el destino. El servidor nuevo aplica gratis **1 grupo, 3 tiendas activas por grupo y 50 pendientes por tienda**; los productos comprados/cancelados y las cantidades literales no consumen plazas adicionales. Una invitación a otro grupo puede revisarse, pero aceptarla exige cupo personal y un rechazo no consume el enlace. El plan premium aprobado **5/10/100** reúne las ampliaciones en una única suscripción personal. Tiendas/productos comparten los límites del administrador actual; cada miembro conserva su propio acceso de pertenencias. La unidad [#39, contrato 0.5](docs/contracts/premium-subscriptions.md), añade compra/restauración con StoreKit, verificación del servidor, transición de siete días desde el fin ordinario y elección gratuita por cuenta cada treinta días. Los grupos adicionales conservan consulta y resolución de responsabilidades; los cupos de tiendas/productos vuelven a gratuitos al terminar premium efectivo. La [guía de suscripciones](docs/setup/premium-subscriptions.md) separa configuración, ensayo en sandbox y activación comercial. Precio y regalos siguen pendientes; no se han activado productos/cobros ni desplegado estas unidades en Railway.

<a id="en"></a>

## English

A shared shopping list for iPhone and iPad, built for **ACoding Hackathon 2026 · September 27**. Say or type the products and store to add them to your group's list. While shopping, select products and confirm only those selected; the rest remain pending.

**Demo:** [Watch the video on YouTube](https://www.youtube.com/shorts/zHynGpQbE8U).

### What you can do

- **Share your shopping:** sign in with Apple, create a group and invite someone through a link. Account, group and invitations are managed in **Settings**.
- **Manage the group:** view members, propose and accept an administration transfer, and leave from **Settings → Members and administration**. The last member explicitly confirms closure. Requires a server supporting contract 0.2.0.
- **Switch groups:** explicitly choose among your memberships from Add, Shop or Settings; selection is remembered for this account on this device. Requires contract 0.3.0. Admission keeps one free group; contract 0.5 adds verified-purchase expansion and separates the local viewing selection from the account's free-group choice. The selector does not grant membership or change permissions.
- **Manage stores and capacity:** from **Settings → Stores and capacity**, inspect group usage and active/archived stores. The administrator can archive a store with no pending products to free a slot, and explicitly restore it when capacity is available. Store identity and history are preserved. Requires server and client support for contract 0.4.0.
- **Add through speech or text:** Speech transcribes and Foundation Models identifies products, quantities and stores. When the details are complete, **Confirm** in the alert adds them directly to the list. The draft opens to correct identification errors, complete missing details or when you choose **Edit**.
- **Add manually:** enter a product, optional quantity and store without Apple Intelligence. With an active group, **Add product** saves that entry directly; without a group, **Save product** keeps it in the local draft. Manual controls appear when the model is unavailable or when recovering and editing a proposal; they do not depend on being signed in or belonging to a group.
- **Browse and shop:** select a store or find it by voice, refresh pending products, edit or cancel them, and confirm a partial purchase. Checkmarks stay local until you tap **Confirm purchase**.
- **Use Siri and Shortcuts:** add to the draft or to an existing store in the shared list through two separate actions. The list action asks for product, quantity and store; an unknown or ambiguous store opens the draft for review.
- **Work in English or Spanish:** localized UI, permission prompts, notices and Siri actions. User-entered names keep their original language.

The server retains purchased and cancelled entries, their original data and, for purchases, who confirmed them and when. This is the minimal history; there is no history screen. Retries preserve an operation's identity to prevent duplicates. Two intentional additions of the same product are separate operations.

### Requirements and technology

| Component | Requirements |
|---|---|
| App | **Smart List** on the device; iPhone/iPad running iOS/iPadOS **27.0 or later**. Mac and Mac Catalyst are not app destinations. |
| iOS build | **Xcode 27.1 or later**, with SDK 27.1 or later. iPhone Duo adaptations use availability-guarded APIs. |
| Speech and AI | Microphone permission and transcription support for the device and language. Interpretation requires compatible hardware and models, enabled Apple Intelligence and support for the selected language. Store voice queries and traditional Siri do not require Foundation Models. |
| Native server | **Swift 6.4**, macOS **26.2 or later**, and Docker Desktop for local PostgreSQL. A Linux container is also provided. |
| Shared access | Network access, signing with Sign in with Apple and Associated Domains, and a configured HTTPS backend and PostgreSQL database. |

The app uses **Swift 6, SwiftUI, strict concurrency, Speech, Foundation Models, App Intents and StoreKit**, with no third-party dependencies. It keeps drafts in local storage and credentials in Keychain. The server uses **Vapor 4.122.2, Fluent/PostgreSQL and JWTKit**; `Package.resolved` pins dependencies. Logic tests in both components use **Swift Testing**, and first-party targets treat warnings as errors, with [documented external exceptions](docs/dependency-exceptions.md).

### Run the app

From the repository root:

```bash
open ios/SmartShoppingList/SmartShoppingList.xcodeproj
```

1. Select the **SmartShoppingList** scheme and a compatible iPhone, iPad or simulator.
2. In **Signing & Capabilities**, configure signing for the authorized App ID. The project uses `com.plusprojects.SmartShoppingList`, Sign in with Apple and Associated Domains.
3. Debug uses the Sandbox context. Release verifies the environment of Apple’s signed app transaction before loading sessions or data: Sandbox in TestFlight and production for Production evidence. If verification is unavailable, it offers a retry without selecting a default server. See the [environment design](docs/architecture/distribution-environments.md).
4. Run the app. Open **Settings**, sign in with the native Apple button, then create a group or accept an invitation. Sign-in prepares automatically; the button becomes available when the connection is ready. If preparation fails, **Retry** appears. Manual entry and the local draft let you explore the app without a group.

Access to the existing service requires signing and capabilities compatible with its registered App ID. For your own deployment, configure the server's Apple identity, app identifiers, both HTTPS origins, Associated Domains and AASA together; changing only the signing team does not configure collaboration. The [shared-flow setup guide](docs/setup/shared-shopping.md) details the required variables and secrets. Private keys never belong in the client or repository.

### Run the server and its tests

With Docker Desktop running, from the repository root:

```bash
cd server
docker compose --profile testing up -d --wait db db-test
swift build --build-tests --force-resolved-versions
swift test --skip-build
swift run --skip-build SmartShoppingListServer serve --hostname 127.0.0.1 --port 8081
```

In another terminal:

```bash
curl --fail http://127.0.0.1:8081/hello
```

`db` uses port 5432 and persists development data in the `db_data` volume. `db-test` uses port 5433 and an isolated temporary database. Compose credentials are local examples. The server applies migrations at startup; `/hello` checks the HTTP response, not sign-in or a PostgreSQL query.

Local startup and automated tests do not need Apple credentials. To authenticate real users, complete the settings from `server/.env.example` in a local `.env` or your hosting secret manager. The [server README](server/README.md) covers additional commands, variables and Linux execution. A physical app needs a reachable HTTPS backend; the Mac's `127.0.0.1` is not a valid server URL for the iPhone.

To stop the environment, run `docker compose --profile testing stop` from `server/`. This preserves the development volume and discards temporary test data. Do not use `down -v` if you need to retain the database. Restoring the hosted service requires both the PostgreSQL backup and the Apple grant encryption keys, as described in the [setup guide](docs/setup/shared-shopping.md).

### Two-person demonstration

Prepare two installed clients, two different Apple IDs, access to the same backend and one account without a group to accept the invitation. For this example, use English in the app and Siri. For the AI portion, use an environment with available Foundation Models; check speech capture separately.

1. On the first client, open **Settings**, sign in with Apple and create a group. Use **Invitations → Create invitation → Share invitation** to send a link to the second user.
2. Open the link on the second client, sign in if needed and tap **Accept invitation** in **Settings**.
3. In **Add**, dictate “Buy soap, beer and yogurts at Mercadona,” then tap **Finish dictation**; if using the text field, type the products and store and tap **Interpret text**. When identification succeeds, **Confirm** in the alert adds the products directly to the list. Correct missing or misidentified details in the draft; **Edit** also lets you open it voluntarily. Without AI, enter each product through **Add manually → Add product**.
4. On the second client, open **Shop**, select Mercadona and tap **Refresh**. The shared products should appear; synchronization is requested explicitly.
5. Add two more products to reach five pending entries. Select three and tap **Confirm purchase**. Refresh the other client: the two unselected products should remain pending.
6. Swipe a row left to edit a pending product and save the changes. On another row, **Remove → No longer needed** cancels the product without recording a purchase. Close and reopen the app to check retained data.
7. As an extra, say “**Add to my shopping list in Smart List**.” Answer with a product, quantity and existing store. After the server confirms the addition, **Open list** opens that store. The **Add product to draft** action retains local review.

The manual path does not establish speech or AI behavior. Siri uses published phrases and explicit prompts; conversational Siri AI understanding is outside this version.

### Tests and validation scope

- **iOS:** select **Fast** or **Integration** in the scheme and run **Product → Test**. Both use Swift Testing; Fast covers rules and coordination, while Integration covers local persistence and Keychain. They do not require a microphone, models or a real Apple session.
- **iOS UI**. The **ShoppingUI** plan covers shopping and settings with local Debug fixtures on a simulator. **ShoppingWeb** checks embedded Safari in English and Spanish while the [local Pages rehearsal](web/README.md#ensayo-local-de-cloudflare-pages) is running. Switch back to **Fast** when finished.
- **Server:** the commands above build and run HTTP tests with isolated PostgreSQL, authorization, concurrency, purchases, cancellations and idempotency. `swift build --build-tests` alone does not execute tests. The [September 27 Release validation](docs/validation/server-release-2026-09-27.md) records 82 tests in 8 suites and a native executable startup check.
- **CI.** GitHub Actions validates the contract and design system, runs the server tests on Linux arm64 and checks startup of the Release image on Linux amd64. The guide distinguishes these checks from the iOS test plans in Xcode. [Workflow](https://github.com/JFrancoG/SmartShoppingList/actions/workflows/ci.yml) · [CI guide](docs/setup/ci.md)
- **Runtime evidence:** [validation reports](docs/validation/) distinguish automated tests, simulators and physical devices. [The Siri issue](https://github.com/JFrancoG/SmartShoppingList/issues/10) records the final physical English and Spanish confirmation on September 27.

The [September 27 Release build](docs/validation/release-2026-09-27.md) was repeated on published commit `99efa02`, including the latest labels and close icon, for physical iOS devices with Xcode 27.2 beta: 0 errors and 0 warnings, with development signing. The subsequent automatic Apple sign-in change also passes Release and 287 Fast cases. The user subsequently confirms startup and the latest changes, including the manual-entry button, on iPhone 17 Simulator with iOS 27.0, without specifying the build configuration. The user confirmed the earlier Release launch on iPhone 11 and subsequently reported builds for iPhone 11 and 14 after those adjustments, without specifying their configuration. Complete accessibility coverage of the final UI still needs consolidation; a fresh launch on the minimum iOS 27.0 runtime is confirmed in Simulator. Focused VoiceOver, large-text, color and Duo-posture checks do not establish full compliance. Simulator dictation has documented limitations; use a verified environment for the demo. The configured iOS 27.0 runtime minimum is distinct from the SDK 27.1 build requirement.

The MVP supports one group per account and explicit refresh. It does not include real-time synchronization, full offline operation, prices, recipes, suggestions or voice commands to purchase/cancel products. The [approved scope](docs/mvp-spec.md) and [GitHub Issues](https://github.com/JFrancoG/SmartShoppingList/issues) retain decisions and delivery tracking.

The post-MVP evolution includes [multiple memberships and local selection (#35)](docs/contracts/group-memberships.md) and [quotas with store archiving/restoration (#37)](docs/contracts/store-quotas.md). Switching preserves data and drafts and keeps retries bound to their original destination. With multiple memberships, the shopping-list shortcut saves to the draft for destination review. The new server applies free allowances of **1 group, 3 active stores per group and 50 pending entries per store**; purchased/cancelled entries and literal quantities do not consume additional slots. An invitation to another group can be reviewed, but acceptance requires the invitee's personal capacity and a quota rejection does not consume the link. The approved premium **5/10/100** allowances belong to one personal subscription. Stores/products share the current administrator's limits; each member keeps their own membership access. [Unit #39, contract 0.5](docs/contracts/premium-subscriptions.md), adds StoreKit purchase/restoration, server verification, a seven-day transition after ordinary expiry and an account-wide free-group choice with thirty days between changes. Additional groups retain reading and actions to resolve responsibilities; store/product limits return to free as effective premium ends. The [subscription setup guide](docs/setup/premium-subscriptions.md) separates configuration, sandbox validation and commercial activation. Price and gifts remain undecided; products/payments and deployment of these units on Railway have not been activated.

## Estructura / Repository layout

```text
ios/SmartShoppingList/  App SwiftUI, proyecto Xcode y tests / SwiftUI app, Xcode project and tests
server/                API Vapor, PostgreSQL y tests / Vapor API, PostgreSQL and tests
docs/                  Especificación, configuración y evidencia / Specification, setup and evidence
scripts/               Validadores de contrato y diseño / Contract and design validators
design/                Originales gráficos / Original artwork
```

Dentro de la app / Inside the app: `App/` arranque y composición / startup and composition; `Features/` recorridos / features; `Services/` API y Keychain; `Shared/` componentes comunes / shared components; `Resources/` colores, iconos, textos y configuración / colors, icons, strings and configuration. Las carpetas están sincronizadas con Xcode / Folders are synchronized with Xcode.

<a id="docs"></a>

## Documentación / Documentation

La documentación técnica enlazada conserva su idioma original, principalmente español; este README ofrece el recorrido de inicio y demostración en ambos idiomas. / Linked technical documentation retains its original language, mainly Spanish; this README provides getting-started and demonstration instructions in both languages.

| Documento / Document | Contenido / Contents |
|---|---|
| [Especificación / MVP specification](docs/mvp-spec.md) | Reglas, aceptación y exclusiones / Rules, acceptance and exclusions |
| [Plan / Implementation plan](docs/implementation-plan.md) | Fases, decisiones y condiciones de entrega / Phases, decisions and delivery conditions |
| [Servidor / Server](server/README.md) · [Configuración / Shared setup](docs/setup/shared-shopping.md) | PostgreSQL, Apple, HTTPS, firma y enlaces / PostgreSQL, Apple, HTTPS, signing and links |
| [Contrato / API contract](docs/contracts/mvp-api.md) · [Aceptación / Acceptance](docs/contracts/acceptance.md) | Operaciones, errores y casos verificables / Operations, errors and verifiable cases |
| [Borrador / Draft architecture](docs/architecture/ios-draft.md) · [Colaboración / Shared architecture](docs/architecture/shared-shopping.md) | Persistencia, coordinación y reintentos / Persistence, coordination and retries |
| [Administración y salida / Administration and departure](docs/contracts/group-administration.md) | Contrato 0.2.0 de traspaso y salida / Contract 0.2.0 for transfer and departure |
| [Pertenencias y selección / Memberships and selection](docs/contracts/group-memberships.md) | Contrato 0.3.0 y unidad #35 / Contract 0.3.0 and unit #35 |
| [Cupos y archivo / Quotas and archiving](docs/contracts/store-quotas.md) | Contrato 0.4.0 y unidad #37 / Contract 0.4.0 and unit #37 |
| [Suscripción y vuelta a gratuito / Subscription and downgrade](docs/contracts/premium-subscriptions.md) | Contrato 0.5 y unidad #39 / Contract 0.5 and unit #39 |
| [Privacidad, Términos y eliminación / Privacy, Terms and deletion](docs/legal/README.md) | Borradores sin publicar e implementación local de #54 / Unpublished drafts and local implementation for #54 |
| [Configurar suscripciones / Subscription setup](docs/setup/premium-subscriptions.md) | Credenciales, productos, gracia y validación externa / Credentials, products, grace and external validation |
| [Acceso y límites / Access and limits](docs/architecture/group-access-and-limits.md) | Plan aprobado: grupos adicionales premium y capacidad compartida / Approved plan: premium additional groups and shared capacity |
| [Varios grupos / Multiple groups](docs/architecture/multiple-groups.md) | Decisión inicial y seguimiento posterior / Initial decision and subsequent tracking |
| [Diseño / Design system](docs/design-system.md) · [Accesibilidad / Accessibility](docs/accessibility.md) · [Contraste / Contrast](docs/validation/design-system-contrast.md) | Cuatro apariencias, criterios y cobertura / Four appearances, criteria and coverage |
| [UI](docs/validation/issue-28-shopping-ui.md) · [Duo](docs/validation/issue-30-duo-controls.md) · [Siri](docs/validation/issue-10-app-intents.md) · [ES/EN](docs/validation/issue-13-localization.md) | Evidencia por entorno y limitaciones / Environment-specific evidence and limitations |
| Release 2026-09-27: [iOS](docs/validation/release-2026-09-27.md) · [Servidor / Server](docs/validation/server-release-2026-09-27.md) | Compilación, pruebas y arranque por entorno / Build, tests and startup per environment |
| [CI](docs/setup/ci.md) · [Excepciones / Dependency exceptions](docs/dependency-exceptions.md) | Validación automática y diagnósticos aceptados / Automated validation and accepted diagnostics |
| [GitHub Issues](https://github.com/JFrancoG/SmartShoppingList/issues) · [Hito / Milestone](https://github.com/JFrancoG/SmartShoppingList/milestone/1) · [Changelog](CHANGELOG.md) | Seguimiento operativo e historial / Operational tracking and change history |
