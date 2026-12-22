#if targetEnvironment(simulator)
import XCTest

/// ShoppingWeb runs against the local Pages rehearsal on port 8795.
@MainActor
final class ShoppingWebUITests: XCTestCase {
    func testSpanishDocuments() throws { try checkDocuments(spanish: true) }
    func testEnglishDocuments() throws { try checkDocuments(spanish: false) }

    private func checkDocuments(spanish: Bool) throws {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchArguments = ["-shopping-web-validation", "-AppleLanguages", spanish ? "(es)" : "(en)"]
        app.launch()
        let settings = app.buttons["home.settings"]
        XCTAssertTrue(settings.waitForExistence(timeout: 10))
        let retry = app.buttons["signin.retry"]
        XCTAssertTrue(retry.waitForExistence(timeout: 5))
        XCTAssertGreaterThanOrEqual(retry.frame.width, 44)
        XCTAssertGreaterThanOrEqual(retry.frame.height, 44)
        settings.tap()
        let info = app.buttons["settings.information"]
        XCTAssertTrue(info.waitForExistence(timeout: 6))
        info.tap()
        let links = app.descendants(matching: .any)
        for id in ["privacy", "terms", "support"] {
            let link = links["document.\(id)"].firstMatch
            XCTAssertTrue(link.waitForExistence(timeout: 6))
            XCTAssertTrue(link.wait(for: \.isHittable, toEqual: true, timeout: 5))
            link.tap()
            let web = app.webViews.firstMatch
            XCTAssertTrue(web.waitForExistence(timeout: 10))
            let title = id == "support"
                ? (spanish ? "¿Cómo salgo de un grupo?" : "How do I leave a group?")
                : (spanish ? "Contenido" : "Contents")
            let toggle = web.descendants(matching: .any).matching(NSPredicate(format: "label == %@", title)).firstMatch
            XCTAssertTrue(toggle.waitForExistence(timeout: 8), "Missing \(title) in \(id)")
            toggle.tap()
            if id == "support" {
                XCTAssertTrue(web.links[spanish ? "Contactar con soporte" : "Contact support"].exists)
            } else {
                XCTAssertTrue(web.links.count > 2)
            }
            let close = app.buttons.matching(
                NSPredicate(format: "label IN %@", ["Done", "OK", "Cerrar", "Close", "Listo"])
            ).firstMatch
            XCTAssertTrue(close.waitForExistence(timeout: 4))
            close.tap()
            XCTAssertTrue(web.waitForNonExistence(timeout: 6))
            XCTAssertTrue(link.wait(for: \.isHittable, toEqual: true, timeout: 5))
        }
    }
}
#endif
