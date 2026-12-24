#if !SMART_LIST_PREMIUM
import Foundation

/// Prevent even a stale retry from reaching a subscription-capable server.
/// Shopping purchases and account deletion have separate, always available paths.
struct FreeLaunchTransport: SharedHTTPTransport {
    let base: any SharedHTTPTransport

    func response(to request: URLRequest) async throws -> (Data, HTTPURLResponse) {
        guard let path = request.url?.path else { throw SharedAPIError.configuration }
        let subscriptions = "/v1/account/subscription"
        guard path != subscriptions, !path.hasPrefix(subscriptions + "/") else {
            throw SharedAPIError.configuration
        }
        return try await base.response(to: request)
    }
}
#endif
