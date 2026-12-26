import Foundation
import Testing
@testable import SmartShoppingList

@Suite(.tags(.fast))
struct SharedAPIConfigurationTests {
    @Test(arguments: [AppEnvironment.production, .sandbox])
    func `Installed and candidate clients only accept invitations for their own origin`(
        environment: AppEnvironment
    ) throws {
        let installed = try environment.configuration
        let alternate = try environment.other.configuration
        let origin = "https://next.test"
        let candidate = try SharedAPIConfiguration(baseURL: origin, invitationOrigin: origin)
        let path = "/invite/abcdef01-0000-4000-8000-000000000001#token=\(String(repeating: "A", count: 43))"
        // Links already distributed cannot follow a future change in AppEnvironment.
        let original = switch environment {
        case .production: "https://smartshoppinglist-production.up.railway.app"
        case .sandbox: "https://smartshoppinglistsandbox-sandbox.up.railway.app"
        }
        let oldLink = try #require(URL(string: original + path))
        let newLink = try #require(URL(string: origin + path))
        let pending = try installed.invitation(from: oldLink)
        #expect(try candidate.invitation(from: newLink) == pending)
        #expect(throws: SharedAPIError.invalidInvitation) { try candidate.invitation(from: oldLink) }
        #expect(throws: SharedAPIError.invalidInvitation) { try installed.invitation(from: newLink) }
        #expect(throws: SharedAPIError.invalidInvitation) { try alternate.invitation(from: oldLink) }
    }

    @Test
    func `A canonical invitation is retained for authentication`() throws {
        let config = try configuration()
        let url = try #require(URL(string: "https://links.test/invite/abcdef01-0000-4000-8000-000000000001#token=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"))

        let invitation = try config.invitation(from: url)

        #expect(invitation.id.uuidString.lowercased() == "abcdef01-0000-4000-8000-000000000001")
        #expect(invitation.token == "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA")
    }

    @Test(arguments: [
        "http://links.test/invite/abcdef01-0000-4000-8000-000000000001#token=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
        "https://evil.test/invite/abcdef01-0000-4000-8000-000000000001#token=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
        "https://links.test.evil.test/invite/abcdef01-0000-4000-8000-000000000001#token=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
        "https://person@links.test/invite/abcdef01-0000-4000-8000-000000000001#token=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
        "https://links.test/invite/ABCDEF01-0000-4000-8000-000000000001#token=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
        "https://links.test/invite/abcdef01-0000-4000-8000-000000000001/?token=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
        "https://links.test/invite/abcdef01-0000-4000-8000-000000000001#token=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA&token=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
        "https://links.test/invite/abcdef01-0000-4000-8000-000000000001#token=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB",
        "https://links.test/invite/abcdef01-0000-4000-8000-000000000001#token=%41AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
        "https://links.test/invite/abcdef01-0000-4000-8000-000000000001?tracking=1#token=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    ])
    func `Untrusted or noncanonical invitations cannot enter saved authentication state`(_ rawURL: String) throws {
        let config = try configuration()
        let url = try #require(URL(string: rawURL))
        #expect(throws: SharedAPIError.invalidInvitation) {
            try config.invitation(from: url)
        }
    }

    @Test(arguments: [
        "",
        "http://127.0.0.1:8080",
        "https://api.smartshoppinglist.example",
        "https://api.test/v1",
        "https://u:p@api.test",
        "https://api.test?x=1",
        "$(SHARED_API_BASE_URL)"
    ])
    func `Missing insecure placeholder or path configurations cannot become a server`(_ origin: String) throws {
        #expect(throws: SharedAPIError.configuration) {
            try SharedAPIConfiguration(baseURL: origin, invitationOrigin: "https://links.test")
        }
    }

    private func configuration() throws -> SharedAPIConfiguration {
        try SharedAPIConfiguration(baseURL: "https://api.test", invitationOrigin: "https://links.test")
    }
}
