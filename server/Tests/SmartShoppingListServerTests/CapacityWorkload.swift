@testable import SmartShoppingListServer
#if canImport(Darwin)
import Darwin
#else
import Glibc
#endif
import Dispatch
import Foundation
import Testing
import Vapor
import VaporTesting

// Run only on a disposable clone. Each task has a separate account, group and store.
struct CapacityWorkload: Sendable {
    private let user: ShoppingFixture.User
    private let group: String

    private struct Samples: Encodable, Sendable {
        var write = [UInt64]()
        var replay = [UInt64]()
        var read = [UInt64]()
    }

    private struct Round: Encodable {
        let elapsed: UInt64
        let clients: [Samples]
        let cpuMicroseconds: Int64
        let peakRSSBytes: Int64
    }

    static func run(root: URL) async throws {
        var rounds = [Round]()
        for count in [1, 4] {
            var clients = [Self]()
            for _ in 0..<count {
                let user = try await ShoppingFixture.user()
                let group = try await ShoppingFixture.group(user)
                _ = try await StoreQuotaFixture.add(
                    user,
                    group: group,
                    store: "Casa",
                    count: 25
                )
                let client = Self(user: user, group: group)
                try await client.checkStore(count: 25)
                clients.append(client)
            }
            let before = try resources()
            let start = DispatchTime.now()
            let samples = try await withThrowingTaskGroup(of: Samples.self) { tasks in
                for client in clients {
                    tasks.addTask { try await client.exercise() }
                }
                var results = [Samples]()
                for try await sample in tasks {
                    results.append(sample)
                }
                return results
            }
            let duration = elapsed(since: start)
            let after = try resources()
            rounds.append(Round(
                elapsed: duration,
                clients: samples,
                cpuMicroseconds: after.cpu - before.cpu,
                peakRSSBytes: after.peak
            ))
            for client in clients {
                let denied = try await client.submit(ShoppingFixture.batch(names: ["Extra"], stores: ["Casa"]))
                try #require(try StoreQuotaFixture.code(denied) == "pending_item_limit_reached")
                try await client.checkStore(count: 50)
            }
        }
        let file = root.appendingPathComponent("requests.json")
        try JSONEncoder().encode(rounds).write(to: file, options: .withoutOverwriting)
    }

    // Process-wide high water mark and CPU, including the in-memory test client but excluding PostgreSQL.
    private static func resources() throws -> (cpu: Int64, peak: Int64) {
        var usage = rusage()
        #if canImport(Darwin)
        let result = getrusage(RUSAGE_SELF, &usage)
        let peak = Int64(usage.ru_maxrss)
        #else
        let result = getrusage(Int32(RUSAGE_SELF.rawValue), &usage)
        let peak = Int64(usage.ru_maxrss) * 1024
        #endif
        try #require(result == 0)
        let seconds = Int64(usage.ru_utime.tv_sec + usage.ru_stime.tv_sec)
        let micros = Int64(usage.ru_utime.tv_usec + usage.ru_stime.tv_usec)
        return (seconds * 1_000_000 + micros, peak)
    }

    private static func elapsed(since start: DispatchTime) -> UInt64 {
        DispatchTime.now().uptimeNanoseconds - start.uptimeNanoseconds
    }

    private func submit(_ batch: APIJSON) async throws -> TestingHTTPResponse {
        try await ShoppingFixture.request(
            .POST,
            "/v1/groups/\(group)/item-batches",
            user,
            batch
        )
    }

    private func checkStore(count: Int) async throws {
        let stores = try await StoreQuotaFixture.stores(user, group: group)
        try #require(stores.count == 1)
        try #require(stores.first?["pendingItemCount"] == .integer(Int64(count)))
    }

    private func exercise() async throws -> Samples {
        var samples = Samples()
        for index in 1...25 {
            let batch = ShoppingFixture.batch(names: ["Item \(index)"], stores: ["Casa"])
            let start = DispatchTime.now()
            let created = try await submit(batch)
            samples.write.append(Self.elapsed(since: start))
            try #require(created.status == .created)
            let retry = DispatchTime.now()
            let replay = try await submit(batch)
            samples.replay.append(Self.elapsed(since: retry))
            try #require(replay.status == .created)
            try #require(replay.body == created.body)
            let read = DispatchTime.now()
            try await checkStore(count: 25 + index)
            samples.read.append(Self.elapsed(since: read))
        }
        return samples
    }
}
