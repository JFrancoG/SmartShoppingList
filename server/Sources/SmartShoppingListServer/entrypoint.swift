import Logging
import Vapor

@main
enum Entrypoint {
    static func main() async throws {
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
