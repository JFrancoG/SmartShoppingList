import NIOSSL
import FluentKit
import FluentPostgresDriver
import Vapor

enum AppConfigurationError: Error, Equatable {
    case missingTestDatabaseConfiguration
    case invalidDatabaseCACertificatePEM
}

/// Configures the server; tests must provide their isolated database explicitly.
func configure(
    _ app: Application,
    databases suppliedDatabases: Databases? = nil,
    databaseConfiguration suppliedConfiguration: DatabaseConfigurationFactory? = nil,
    accountCapacity: AccountCapacityPolicy = .init(),
    appStoreGateway suppliedGateway: (any AppStoreGateway)? = nil
) async throws {
    // Vapor's low-level trace logs dump HTTP headers, including Authorization.
    // Preserve operational diagnostics while preventing credential dumps even with LOG_LEVEL=trace.
    app.logger.logLevel = max(app.logger.logLevel, .info)
    app.http.server.configuration.logger.logLevel = max(app.http.server.configuration.logger.logLevel, .info)

    let mode: AppStoreMode = app.environment == .testing ? .standard : try AppStoreMode.load()
    let appStoreGateway: any AppStoreGateway
    if let suppliedGateway {
        appStoreGateway = suppliedGateway
    } else if app.environment == .testing {
        appStoreGateway = UnconfiguredAppStoreGateway()
    } else if let configuration = try AppStoreConfiguration.load() {
        appStoreGateway = try LiveAppStoreGateway(configuration: configuration)
    } else {
        appStoreGateway = UnconfiguredAppStoreGateway()
    }
    let effectiveCapacity = try accountCapacity.forDeployment(
        app.environment, store: appStoreGateway.configuration?.environment
    )

    let databaseConfiguration: DatabaseConfigurationFactory
    if let suppliedConfiguration {
        databaseConfiguration = suppliedConfiguration
    } else {
        guard app.environment != .testing else { throw AppConfigurationError.missingTestDatabaseConfiguration }
        databaseConfiguration = .postgres(configuration: .init(
            hostname: Environment.get("DATABASE_HOST") ?? "localhost",
            port: Environment.get("DATABASE_PORT").flatMap(Int.init(_:)) ?? SQLPostgresConfiguration.ianaPortNumber,
            username: Environment.get("DATABASE_USERNAME") ?? "vapor_username",
            password: Environment.get("DATABASE_PASSWORD") ?? "vapor_password",
            database: Environment.get("DATABASE_NAME") ?? "vapor_database",
            tls: try DatabaseTLSConfiguration.make(caCertificatePEM: Environment.get("DATABASE_CA_CERTIFICATE_PEM"))
        ))
    }
    let databases = suppliedDatabases ?? Databases(threadPool: .singleton, on: .singletonMultiThreadedEventLoopGroup)
    databases.use(databaseConfiguration, as: .psql)

    // Run migrations before boot; the lifecycle handler also closes database connections.
    app.lifecycle.use(MigrateLifecycleHandler(
        databases: databases,
        migrations: CreateTodo(),
        CreateSharedShopping(),
        CreateAppleAuthentication(),
        AddGroupAdministration(),
        AddGroupMemberships(),
        AddStoreArchiving(),
        AddAccountPremiumAccess(),
        AddAppStoreSubscriptions(),
        AddContentProvenance(),
        AddAccountDeletion(),
        AddAccountDeletionJobs(),
        AddSubscriptionRecovery()
    ))

    app.routes.defaultMaxBodySize = "128kb"
    // Replace both default loggers before the responder caches its middleware chain.
    app.middleware = Middlewares()
    app.middleware.use(RequestDiagnosticsMiddleware())
    app.middleware.use(APIErrorMiddleware(), at: .end)
    if app.environment != .testing {
        app.middleware.use(ClientContractMiddleware(), at: .end)
    }

    // register routes
    try routes(
        app,
        databases: databases,
        accountCapacity: effectiveCapacity,
        appStoreGateway: appStoreGateway,
        appStoreMode: mode
    )
}

enum DatabaseTLSConfiguration {
    static func make(caCertificatePEM: String?) throws -> PostgresConnection.Configuration.TLS {
        guard let caCertificatePEM else { return .prefer(try .init(configuration: .clientDefault)) }
        guard !caCertificatePEM.isEmpty else { throw AppConfigurationError.invalidDatabaseCACertificatePEM }
        do {
            let certificates = try NIOSSLCertificate.fromPEMBytes(Array(caCertificatePEM.utf8))
            guard !certificates.isEmpty else { throw AppConfigurationError.invalidDatabaseCACertificatePEM }
            var configuration = TLSConfiguration.makeClientConfiguration()
            configuration.trustRoots = .certificates(certificates)
            configuration.certificateVerification = .fullVerification
            // A configured CA requires TLS; never fall back to an unencrypted connection.
            return .require(try .init(configuration: configuration))
        } catch {
            throw AppConfigurationError.invalidDatabaseCACertificatePEM
        }
    }
}

extension AccountCapacityPolicy {
    // Deployed services must select the correct ledger even when StoreKit is offline or unconfigured.
    func forDeployment(_ deployment: Environment, store: AppStoreEnvironment?) throws -> Self {
        let expected: AppStoreEnvironment
        switch deployment.name {
        case "sandbox": expected = .sandbox
        case Environment.production.name: expected = .production
        default: expected = store ?? verificationEnvironment
        }
        guard store == nil || store == expected else { throw AppStoreGatewayError.invalidConfiguration }
        var policy = self
        policy.verificationEnvironment = expected
        return policy
    }
}
