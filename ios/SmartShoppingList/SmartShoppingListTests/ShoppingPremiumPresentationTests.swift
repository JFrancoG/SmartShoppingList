import Foundation
import Testing
@testable import SmartShoppingList

@Suite(.tags(.fast))
@MainActor
struct ShoppingPremiumPresentationTests {
    @Test func annualSavingsRequireComparablePrices() {
        let monthly = SharedSubscriptionProduct(
            id: "m", displayName: "Monthly", displayPrice: "6,99 €", period: .monthly,
            subscriptionGroupID: "one", price: 6.99, currencyCode: "EUR", storefrontID: "ES"
        )
        var annual = SharedSubscriptionProduct(
            id: "y", displayName: "Annual", displayPrice: "49,99 €", period: .annual,
            subscriptionGroupID: "one", price: 49.99, currencyCode: "EUR", storefrontID: "ES"
        )
        #expect(annual.annualSavings(comparedTo: monthly) == 40)
        #expect(annual.annualSavings(comparedTo: annual) == nil)
        annual.storefrontID = "FR"
        #expect(annual.annualSavings(comparedTo: monthly) == nil)
        annual.storefrontID = "ES"
        annual.currencyCode = "USD"
        #expect(annual.annualSavings(comparedTo: monthly) == nil)
        annual.currencyCode = "EUR"
        annual.price = 83.04
        #expect(annual.annualSavings(comparedTo: monthly) == 1)
        for price: Decimal? in [nil, 0, 83.05, 83.88, 85] {
            annual.price = price
            #expect(annual.annualSavings(comparedTo: monthly) == nil)
        }
    }

    @Test(arguments: [SharedPreviewState.premiumFree, .premiumActive, .premiumRenewalOff, .premiumGrace, .premiumVerification])
    func presentation(_ state: SharedPreviewState) async throws {
        let fixture = try SharedPreviewFixture.sample()
        let model = SharedPreviewSupport.viewModel(fixture: fixture, state: state)
        await SharedPreviewSupport.prepare(model, fixture: fixture, state: state)
        #expect(model.showsPremiumOffer == (state == .premiumFree))
        #expect(model.showsPremiumRestore == (state == .premiumFree))
        if state == .premiumFree {
            let monthly = try #require(model.premium.products.first { $0.period == .monthly })
            let annual = try #require(model.premium.products.first { $0.period == .annual })
            #expect(annual.annualSavings(comparedTo: monthly) == 40)
        }
        #expect(model.verifyingCurrentPurchase == (state == .premiumVerification))
        let expected: [ShoppingSettingsIssue] = switch state {
        case .premiumGrace: [.payment]
        case .premiumVerification: [.verification]
        default: []
        }
        #expect(model.premiumIssues == expected)
    }

    @Test func settingsSignalPreservesAllIssues() {
        #expect(ShoppingSettingsIssue.ordered(payment: true, verification: true, transfer: true)
                == [.payment, .verification, .transfer])
        #expect(ShoppingSettingsIssue.ordered(payment: false, verification: true, transfer: true)
                == [.verification, .transfer])
        #expect(ShoppingSettingsIssue.ordered(payment: false, verification: false, transfer: true) == [.transfer])
    }

    @Test func documentDestinations() {
        for (locale, paths) in [("es_ES", ["privacidad", "terminos", "soporte"]),
                                ("en_US", ["en/privacy", "en/terms", "en/support"])] {
            let urls = ShoppingDocument.allCases.map { $0.url(locale: Locale(identifier: locale)).absoluteString }
            #expect(urls == paths.map { "https://jesusfranco.dev/smart-list/\($0)/" })
        }
    }
}
