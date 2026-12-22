import XCTest

@MainActor
final class ShoppingHomeUITests: XCTestCase {
    func testStoreSelectionAndSheetsKeepPurchaseIntent() {
        let app = launchShopping()
        let milk = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Leche sin lactosa")).firstMatch
        XCTAssertTrue(milk.waitForExistence(timeout: 8))
        XCTAssertFalse(app.tabBars.firstMatch.exists)
        let input = app.descendants(matching: .any)["home.input"].firstMatch
        XCTAssertTrue(input.waitForExistence(timeout: 4))
        input.tap()
        input.typeText(" kiwi")
        let typed = input.value as? String
        XCTAssertTrue(typed?.contains("kiwi") == true)
        tap("home.store", in: app)
        tap("store.close", in: app)
        XCTAssertTrue(input.waitForExistence(timeout: 4))
        XCTAssertEqual(input.value as? String, typed)
        input.typeText("s")
        XCTAssertTrue((input.value as? String)?.contains("kiwis") == true)
        milk.tap()
        XCTAssertTrue(app.buttons["home.purchase"].waitForExistence(timeout: 4))
        tap("home.plus", in: app)
        tap("home.manual", in: app)
        tap("manual.close", in: app)
        tap("home.draft", in: app)
        tap("draft.close", in: app)
        tap("home.settings", in: app)
        tap("settings.close", in: app)
        XCTAssertTrue(app.buttons["home.purchase"].waitForExistence(timeout: 4))
        XCTAssertTrue(milk.isSelected)
    }

    func testEditAndDiscardPreservesSelection() {
        let app = launchShopping()
        let milk = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Leche sin lactosa")).firstMatch
        XCTAssertTrue(milk.waitForExistence(timeout: 5))
        milk.tap()
        milk.swipeLeft()
        tap("home.edit", in: app)
        let name = app.textFields["edit.name"]
        XCTAssertTrue(name.waitForExistence(timeout: 5))
        XCTAssertFalse(app.buttons["edit.save"].isEnabled)
        name.tap()
        name.typeText(" fresca")
        let proposed = name.value as? String
        XCTAssertTrue(app.buttons["edit.save"].isEnabled)
        tap("edit.menu", in: app)
        tap("Nueva tienda", in: app)
        let store = app.textFields["edit.store"]
        XCTAssertTrue(store.waitForExistence(timeout: 4))
        store.tap()
        store.typeText("Día Norte")
        XCTAssertTrue(app.staticTexts["Se usará Día Norte"].waitForExistence(timeout: 4))
        tap("Elegir tienda existente", in: app)
        tap("edit.close", in: app)
        tap("Seguir editando", in: app)
        XCTAssertEqual(name.value as? String, proposed)
        let handle = app.buttons["Tirador de la hoja"]
        XCTAssertTrue(handle.waitForExistence(timeout: 4))
        let start = handle.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        start.press(forDuration: 0.1, thenDragTo: start.withOffset(CGVector(dx: 0, dy: 235)))
        tap("Descartar cambios", in: app)
        XCTAssertTrue(milk.waitForExistence(timeout: 4))
        XCTAssertTrue(milk.isSelected)
        tap("home.settings", in: app)
        tap("Tiendas", in: app)
        tap("stores.info", in: app)
        XCTAssertTrue(app.staticTexts["Capacidad de tiendas"].waitForExistence(timeout: 4))
    }

    func testReviewKeepsPreviousInputAndCanUndoDiscard() {
        let app = launchShopping(fixture: "-shopping-ai-validation")
        tap("home.mic", in: app)
        tap("home.stop", in: app)
        tap("draft.close", in: app)
        XCTAssertTrue(app.buttons["home.draft"].waitForExistence(timeout: 5))
        let input = app.descendants(matching: .any)["home.input"].firstMatch
        input.tap()
        input.typeText("Más yogures")
        tap("home.send", in: app)
        tap("Solo nuevos", in: app)
        tap("draft.options", in: app)
        tap("Descartar último dictado", in: app)
        tap("Deshacer", in: app)
        tap("Todo el borrador", in: app)
        tap("draft.submit", in: app)
        XCTAssertTrue(app.buttons["Ver"].waitForExistence(timeout: 5))
        XCTAssertFalse(app.buttons["home.draft"].exists)
    }

    func testRetryPurchasePreservesSelectionAndCompletes() {
        let app = launchShopping(fixture: "-shopping-recovery-validation")
        let milk = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Leche sin lactosa")).firstMatch
        let bread = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Pan integral")).firstMatch
        XCTAssertTrue(milk.waitForExistence(timeout: 5))
        milk.tap()
        tap("home.purchase", in: app)
        let retry = app.buttons["Reintentar"].firstMatch
        XCTAssertTrue(retry.waitForExistence(timeout: 6))
        XCTAssertTrue(milk.isSelected)
        retry.tap()
        XCTAssertTrue(retry.wait(for: \.isEnabled, toEqual: false, timeout: 1))
        XCTAssertTrue(milk.waitForNonExistence(timeout: 6))
        XCTAssertTrue(bread.waitForExistence(timeout: 4))
        XCTAssertFalse(bread.isSelected)
        XCTAssertFalse(retry.exists)
        bread.tap()
        tap("home.purchase", in: app)
        XCTAssertTrue(bread.waitForNonExistence(timeout: 6))
        XCTAssertTrue(app.staticTexts["Compra completada"].waitForExistence(timeout: 4))
    }

    func testRevisingDoesNotPurchaseUntilConfirmedAgain() {
        let app = launchShopping(fixture: "-shopping-conflict-validation")
        let milk = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Leche sin lactosa")).firstMatch
        XCTAssertTrue(milk.waitForExistence(timeout: 5))
        milk.tap()
        tap("home.purchase", in: app)
        XCTAssertTrue(app.buttons["home.purchase"].wait(
            for: \.label, toEqual: "Revisar cambios · 1", timeout: 5
        ))
        tap("home.purchase", in: app)
        tap("changes.apply", in: app)
        XCTAssertTrue(milk.waitForExistence(timeout: 5))
        XCTAssertTrue(milk.isSelected)
        XCTAssertTrue(milk.label.contains("4 briks"))
        tap("home.purchase", in: app)
        XCTAssertTrue(milk.waitForNonExistence(timeout: 5))
        XCTAssertTrue(app.descendants(matching: .any)["home.input"].waitForExistence(timeout: 5))
    }

    func testDraftUndoAndDiscardChanges() {
        let app = launchShopping()
        tap("home.draft", in: app)
        tap("Quitar Leche sin lactosa", in: app)
        tap("Deshacer", in: app)
        tap("Editar Leche sin lactosa", in: app)
        let quantity = app.textFields["manual.quantity"]
        XCTAssertTrue(quantity.waitForExistence(timeout: 4))
        XCTAssertFalse(app.buttons["manual.save"].isEnabled)
        quantity.tap()
        quantity.typeText(" extra")
        tap("manual.close", in: app)
        tap("Seguir editando", in: app)
        XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout: 3))
        quantity.typeText("s")
        XCTAssertTrue((quantity.value as? String)?.contains("extras") == true)
        tap("manual.close", in: app)
        tap("Descartar cambios", in: app)
        tap("Editar Leche sin lactosa", in: app)
        XCTAssertTrue(quantity.waitForExistence(timeout: 4))
        XCTAssertEqual(quantity.value as? String, "2 briks")
    }

    func testConfirmEmptyDraftReturnsHome() {
        let app = launchShopping()
        tap("home.draft", in: app)
        tap("draft.empty", in: app)
        let confirm = app.alerts.buttons["Vaciar borrador"]
        XCTAssertTrue(confirm.waitForExistence(timeout: 5))
        confirm.tap()
        XCTAssertTrue(app.buttons["home.settings"].waitForExistence(timeout: 5))
        XCTAssertFalse(app.buttons["draft.empty"].exists)
    }

    func testDraftEmptyCancellationAndStoreSelection() {
        let app = launchShopping()
        tap("home.draft", in: app)
        tap("draft.empty", in: app)
        XCTAssertTrue(app.alerts.buttons["Cancelar"].waitForExistence(timeout: 4))
        XCTAssertTrue(app.alerts.staticTexts["¿Vaciar el borrador?"].exists)
        XCTAssertTrue(app.alerts.staticTexts["Se eliminarán el texto y todos los productos."].exists)
        captureLayout("EmptyDraft")
        tap("Cancelar", in: app)
        tap("Editar Pan integral de semillas", in: app)
        tap("manual.storeMenu", in: app)
        tap("Día Norte", in: app)
        tap("manual.save", in: app)
        tap("Editar Pan integral de semillas", in: app)
        XCTAssertTrue(app.buttons["manual.storeMenu"].waitForExistence(timeout: 4))
        XCTAssertEqual(app.buttons["manual.storeMenu"].value as? String, "Día Norte")
    }

    private func captureLayout(_ name: String) {
        let image = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
        image.name = name
        image.lifetime = .keepAlways
        add(image)
    }

    func testStoreActionsRecoverOnActivation() {
        let app = launchShopping()
        tap("home.settings", in: app)
        let invitations = app.buttons["Invitaciones"].firstMatch
        XCTAssertTrue(invitations.waitForExistence(timeout: 5))
        XCTAssertEqual(invitations.frame.height, app.buttons["settings.members"].firstMatch.frame.height, accuracy: 1)
        captureLayout("Settings")
        tap("Tiendas", in: app)
        let store = app.descendants(matching: .any)["stores.actionable.Día Norte"].firstMatch
        XCTAssertTrue(store.waitForExistence(timeout: 5))
        XCUIDevice.shared.press(.home)
        app.activate()
        XCTAssertTrue(store.waitForExistence(timeout: 8))
        let origin = store.frame.minX
        store.swipeLeft()
        XCTAssertTrue(app.buttons["stores.change"].waitForExistence(timeout: 4))
        let accessory = app.buttons["stores.change"]
        let originalFrame = accessory.frame
        XCUIDevice.shared.press(.home)
        app.activate()
        XCTAssertTrue(accessory.wait(for: \.isHittable, toEqual: true, timeout: 8))
        XCTAssertEqual(accessory.frame, originalFrame)
        captureLayout("Revealed")
        XCTAssertGreaterThanOrEqual(store.frame.minX, origin - 1)
        XCTAssertTrue(store.label.contains("Día Norte"))
        XCTAssertTrue(app.buttons["stores.change"].isHittable)
        tap("stores.change", in: app)
        XCTAssertTrue(app.alerts.buttons["Archivar"].waitForExistence(timeout: 4))
        XCTAssertTrue(app.alerts.staticTexts["¿Archivar Día Norte?"].exists)
        XCTAssertTrue(app.alerts.staticTexts["Dejará de aparecer en las listas de compra y conservará su historial."].exists)
        XCUIDevice.shared.press(.home)
        app.activate()
        let archive = app.alerts.buttons["Archivar"]
        XCTAssertTrue(archive.wait(for: \.isEnabled, toEqual: true, timeout: 8))
        XCTAssertTrue(app.alerts.staticTexts["¿Archivar Día Norte?"].exists)
        captureLayout("Confirmation")
        archive.tap()
        XCTAssertTrue(app.staticTexts["1 de 3"].waitForExistence(timeout: 5))
        XCTAssertTrue(app.buttons["Archivadas · 2"].exists)
    }

    func testRevalidationDismissesRevokedArchive() {
        let app = launchShopping(revokeArchive: true)
        tap("home.settings", in: app)
        tap("Tiendas", in: app)
        let store = app.descendants(matching: .any)["stores.actionable.Día Norte"].firstMatch
        XCTAssertTrue(store.waitForExistence(timeout: 5))
        store.swipeLeft()
        tap("stores.change", in: app)
        XCTAssertTrue(app.alerts.buttons["Archivar"].waitForExistence(timeout: 4))
        XCUIDevice.shared.press(.home)
        app.activate()
        let archive = app.alerts.buttons["Archivar"]
        XCTAssertTrue(archive.wait(for: \.isEnabled, toEqual: false, timeout: 3))
        XCTAssertTrue(app.alerts.buttons["Cancelar"].isHittable)
        XCTAssertTrue(app.alerts.firstMatch.waitForNonExistence(timeout: 8))
        XCTAssertTrue(app.descendants(matching: .any)["stores.readOnly.Día Norte"].firstMatch.exists)
        XCTAssertTrue(app.staticTexts["2 de 3"].exists)
    }

    func testOccupiedStoreExplainsArchiveBlock() throws {
        let app = launchShopping()
        tap("home.settings", in: app)
        tap("Tiendas", in: app)
        let store = app.descendants(matching: .any)["stores.actionable.Mercadona Centro"].firstMatch
        XCTAssertTrue(store.waitForExistence(timeout: 5))
        store.swipeLeft()
        tap("stores.explain", in: app)
        XCTAssertTrue(app.alerts.staticTexts["Mercadona Centro"].waitForExistence(timeout: 4))
        XCTAssertTrue(app.alerts.staticTexts["Compra o cancela los productos pendientes antes de archivar esta tienda."].exists)
        captureLayout("Explanation")
        XCTAssertFalse(app.alerts.buttons["Archivar"].exists)
        try app.performAccessibilityAudit(for: .contrast)
        tap("Aceptar", in: app)
    }

    func testPendingSubmissionCloseAndInvitationExplanation() {
        let app = launchShopping(fixture: "-shopping-recovery-validation")
        tap("home.draft", in: app)
        tap("draft.submit", in: app)
        tap("Ver", in: app)
        let close = app.buttons["Cerrar"].firstMatch
        XCTAssertTrue(close.waitForExistence(timeout: 5))
        XCTAssertGreaterThanOrEqual(close.frame.width, 44)
        XCTAssertLessThanOrEqual(close.frame.width, 46)
        XCTAssertEqual(close.frame.height, close.frame.width, accuracy: 1)
        close.tap()
        tap("home.settings", in: app)
        let invitations = app.buttons["Invitaciones"].firstMatch
        XCTAssertTrue(invitations.waitForExistence(timeout: 5))
        XCTAssertFalse(invitations.isEnabled)
        let position = invitations.frame
        XCUIDevice.shared.press(.home)
        app.activate()
        XCTAssertTrue(invitations.waitForExistence(timeout: 5))
        XCTAssertFalse(invitations.isEnabled)
        XCTAssertEqual(invitations.frame.minY, position.minY, accuracy: 1)
        captureLayout("Pending")
        XCTAssertTrue(app.staticTexts["Resuelve el envío pendiente en la pantalla principal antes de invitar a alguien."].exists)
    }

    func testArchivedStoreRevealKeepsLongName() {
        let app = launchShopping()
        tap("home.settings", in: app)
        tap("Tiendas", in: app)
        tap("Archivadas · 1", in: app)
        let store = app.descendants(matching: .any)["stores.actionable.Tienda del barrio anterior"].firstMatch
        XCTAssertTrue(store.waitForExistence(timeout: 5))
        let origin = store.frame.minX
        store.swipeLeft()
        XCTAssertTrue(app.buttons["stores.change"].waitForExistence(timeout: 4))
        XCTAssertGreaterThanOrEqual(store.frame.minX, origin - 1)
        captureLayout("Archived")
        tap("stores.change", in: app)
        XCTAssertTrue(app.alerts.buttons["Restaurar"].waitForExistence(timeout: 4))
        XCUIDevice.shared.press(.home)
        app.activate()
        XCTAssertTrue(app.alerts.buttons["Restaurar"].wait(for: \.isEnabled, toEqual: true, timeout: 8))
        captureLayout("Restore")
        tap("Cancelar", in: app)
    }

    func testAccountDetailsWithPendingSubmission() {
        let app = launchShopping(fixture: "-shopping-recovery-validation")
        tap("home.plus", in: app)
        let name = app.textFields.matching(NSPredicate(format: "placeholderValue == %@", "Producto")).firstMatch
        XCTAssertTrue(name.waitForExistence(timeout: 5))
        name.tap()
        XCTAssertFalse(app.buttons["manual.save"].isEnabled)
        name.typeText("Huevos camperos")
        tap("manual.save", in: app)
        tap("home.draft", in: app)
        XCTAssertTrue(app.staticTexts["Envío pendiente"].waitForExistence(timeout: 5))
        XCTAssertFalse(app.buttons["draft.submit"].exists)
        tap("Reintentar envío", in: app)
        XCTAssertTrue(app.staticTexts["No se ha podido confirmar el envío."].waitForExistence(timeout: 6))
        tap("Cerrar", in: app)
        tap("home.settings", in: app)
        tap("settings.account", in: app)
        checkDeletionNavigation(in: app)
        app.navigationBars.buttons.firstMatch.tap()
        XCTAssertTrue(app.buttons["settings.account"].waitForExistence(timeout: 5))
        XCTAssertFalse(app.buttons["Reintentar envío"].exists)
    }

    private func checkDeletionNavigation(in app: XCUIApplication) {
        tap("Eliminar cuenta", in: app)
        XCTAssertTrue(app.navigationBars["Eliminar cuenta"].waitForExistence(timeout: 5))
        XCTAssertFalse(app.buttons["account.logout"].exists)
        app.navigationBars.buttons.firstMatch.tap()
        XCTAssertTrue(app.buttons["account.logout"].waitForExistence(timeout: 5))
    }

    func testAccountAndMembersUseSeparateSettingsDestinations() {
        let app = launchShopping()
        tap("home.settings", in: app)
        tap("settings.account", in: app)
        XCTAssertTrue(app.buttons["account.logout"].waitForExistence(timeout: 5))
        XCTAssertTrue(app.staticTexts["Cuenta de Apple"].exists || app.staticTexts.matching(
            NSPredicate(format: "label CONTAINS %@", "Cuenta de Apple")
        ).firstMatch.exists)
        checkDeletionNavigation(in: app)
        app.navigationBars.buttons.firstMatch.tap()
        tap("settings.members", in: app)
        XCTAssertTrue(app.navigationBars["Miembros"].waitForExistence(timeout: 5))
        XCTAssertFalse(app.buttons["account.logout"].exists)
    }

    func testSubscriptionRequiresExplicitSelection() {
        let app = launchShopping(fixture: "-shopping-premium-validation")
        tap("home.settings", in: app)
        tap("settings.premium", in: app)
        let subscribe = app.buttons["premium.subscribe"]
        XCTAssertTrue(subscribe.waitForExistence(timeout: 8))
        XCTAssertFalse(subscribe.isEnabled)
        tap("premium.annual", in: app)
        XCTAssertTrue(subscribe.wait(for: \.isEnabled, toEqual: true, timeout: 5))
        XCTAssertTrue(app.buttons["premium.annual"].isSelected)
        tap("premium.monthly", in: app)
        XCTAssertTrue(app.buttons["premium.monthly"].isSelected)
        XCTAssertFalse(app.buttons["premium.annual"].isSelected)
    }

    func testLargestTextKeepsSelectionAndActionsAccessible() throws {
        let app = launchShopping(largeText: true)
        let milk = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Leche sin lactosa")).firstMatch
        XCTAssertTrue(milk.waitForExistence(timeout: 8))
        milk.tap()
        let purchase = app.buttons["home.purchase"]
        XCTAssertTrue(purchase.waitForExistence(timeout: 5))
        XCTAssertTrue(purchase.label.contains("1"))
        for id in ["home.plus", "home.mic", "home.purchase", "home.settings", "home.refresh"] {
            let button = app.buttons[id].firstMatch
            XCTAssertTrue(button.isHittable, id)
            XCTAssertGreaterThanOrEqual(button.frame.height, 44, id)
            XCTAssertGreaterThanOrEqual(button.frame.width, 44, id)
            XCTAssertFalse(button.label.isEmpty, id)
        }
        try app.performAccessibilityAudit(for: [.sufficientElementDescription, .textClipped])
        milk.tap()
        XCTAssertTrue(purchase.waitForNonExistence(timeout: 5))
        XCTAssertTrue(app.descendants(matching: .any)["home.input"].firstMatch.isHittable)
    }

    private func launchShopping(fixture: String = "-shopping-ui-validation", largeText: Bool = false, revokeArchive: Bool = false) -> XCUIApplication {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchArguments = [fixture, "-AppleLanguages", "(es)"]
        if revokeArchive { app.launchArguments.append("-revoke-archive-on-refresh") }
        if largeText {
            app.launchArguments += ["-UIPreferredContentSizeCategoryName", "UICTContentSizeCategoryAccessibilityXXXL"]
        }
        app.launch()

        #if targetEnvironment(simulator)
        let verification = XCUIApplication(bundleIdentifier: "com.apple.springboard")
            .alerts["Verificación de la cuenta de Apple"]
        if verification.waitForExistence(timeout: 3) {
            verification.buttons["Ahora no"].tap()
        }
        #endif
        tap("home.store", in: app)
        tap("Mercadona Centro", in: app)
        return app
    }

    private func tap(_ id: String, in app: XCUIApplication) {
        let button = app.buttons[id].firstMatch
        XCTAssertTrue(button.waitForExistence(timeout: 8), "Missing \(id)")
        XCTAssertTrue(button.wait(for: \.isHittable, toEqual: true, timeout: 5))
        button.tap()
    }
}
