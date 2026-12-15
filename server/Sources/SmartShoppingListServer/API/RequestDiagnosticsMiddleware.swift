import Vapor

/// Only server-defined route templates may reach application access logs.
/// Railway's separate HTTP logs are produced before this middleware runs.
struct RequestDiagnosticsMiddleware: AsyncMiddleware {
    func respond(to request: Request, chainingTo next: any AsyncResponder) async throws -> Response {
        // Vapor's request logger inherits the untrusted X-Request-Id header.
        let logger = request.application.logger
        request.logger = logger
        let route = request.route?.description ?? "unmatched"
        let clock = ContinuousClock()
        let start = clock.now
        let response: Response
        do {
            response = try await next.respond(to: request)
        } catch {
            // APIErrorMiddleware normally maps failures. Even a failed error encoder
            // must not fall through to Vapor's URL, user-agent and error reporter.
            response = Response(status: .internalServerError)
        }
        let elapsed = start.duration(to: clock.now)
        let duration = elapsed < .milliseconds(100) ? "fast" : (elapsed < .seconds(1) ? "medium" : "slow")
        logger.log(level: response.status.code >= 500 ? .error : .info, "HTTP request", metadata: [
            "route": .string(route),
            "status": .stringConvertible(response.status.code),
            "duration": .string(duration)
        ])
        return response
    }
}
