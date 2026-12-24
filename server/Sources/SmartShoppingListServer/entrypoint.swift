import Foundation
import Logging
import Vapor

@main
enum Entrypoint {
    static func main() async throws {
        #if DEBUG
        if CommandLine.arguments.dropFirst().first == "local-recovery-replay" {
            do {
                try await LocalRecoveryReplay.run()
            } catch {
                // Never include a database error, account or credential in terminal diagnostics.
                exit(EXIT_FAILURE)
            }
            return
        }
        #endif
        var environment = try Environment.detect()
        // Pool and driver loggers are created independently of app.logger.
        try LoggingSystem.bootstrap(from: &environment) { requested in
            let console = Terminal()
            return { label in
                ConsoleLogger(label: label, console: console, level: max(requested, .info))
            }
        }
        let app = try await Application.make(environment)
        do {
            try await configure(app)
            try await app.execute()
        } catch {
            try? await app.asyncShutdown()
            throw error
        }
        try await app.asyncShutdown()
    }
}
