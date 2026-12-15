import Foundation
import Vapor
import Testing

// Test-only, small synthetic dumps. Keep the key and plaintext off the filesystem.
enum RecoveryArchive {
    enum Failure: Error { case subprocess, invalidArchive }

    static func transfer(source: String, target: String, afterSnapshot: () async throws -> Void) async throws {
        let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(
            at: directory,
            withIntermediateDirectories: false,
            attributes: [.posixPermissions: 0o700]
        )
        defer { try? FileManager.default.removeItem(at: directory) }
        let url = directory.appendingPathComponent("snapshot.enc")
        let key = SymmetricKey(size: .bits256)
        let context = Data("smart-list/local-rehearsal/v1".utf8)
        let dump = try docker(source, ["pg_dump", "-Fc", "-U", "vapor_test", "smartshoppinglist_testing"])
        guard dump.starts(with: Data("PGDMP".utf8)) else { throw Failure.invalidArchive }
        let sealed = try AES.GCM.seal(dump, using: key, authenticating: context)
        try #require(sealed.combined).write(to: url, options: .atomic)
        try await afterSnapshot()
        let stored = try Data(contentsOf: url)
        var damaged = stored
        damaged[damaged.count - 1] ^= 1
        #expect(throws: (any Error).self) {
            _ = try AES.GCM.open(AES.GCM.SealedBox(combined: damaged), using: key, authenticating: context)
        }
        let box = try AES.GCM.SealedBox(combined: stored)
        #expect(throws: (any Error).self) {
            _ = try AES.GCM.open(box, using: SymmetricKey(size: .bits256), authenticating: context)
        }
        let verified = try AES.GCM.open(box, using: key, authenticating: context)
        try #require(verified == dump)
        let restore = [
            "pg_restore", "--single-transaction", "--exit-on-error", "--no-owner",
            "--no-privileges", "-U", "vapor_test", "-d", "smartshoppinglist_testing"
        ]
        _ = try docker(target, restore, input: verified)
    }

    private static func docker(_ id: String, _ arguments: [String], input: Data? = nil) throws -> Data {
        guard id.count == 64, id.allSatisfy({ $0.isHexDigit }) else { throw Failure.subprocess }
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/env")
        process.arguments = ["docker", "exec", "-i", id] + arguments
        let pipe = Pipe()
        if input == nil {
            process.standardInput = FileHandle.nullDevice
            process.standardOutput = pipe
        } else {
            process.standardInput = pipe
        }
        try process.run()
        var result = Data()
        if let input {
            defer { try? pipe.fileHandleForWriting.close() }
            try pipe.fileHandleForWriting.write(contentsOf: input)
        } else {
            result = try pipe.fileHandleForReading.readToEnd() ?? Data()
        }
        process.waitUntilExit()
        guard process.terminationStatus == 0 else { throw Failure.subprocess }
        return result
    }
}
