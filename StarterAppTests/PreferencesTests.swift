import AppKit
import ServiceManagement
import XCTest
@testable import StarterApp

final class PreferencesTests: XCTestCase {
    @MainActor
    func testDefaultsFollowSystemAndEnableTheMenuBar() throws {
        try withDefaults { defaults in
            var applied: [NSAppearance.Name?] = []
            let preferences = AppPreferences(defaults: defaults) { applied.append($0) }
            XCTAssertEqual(preferences.language, .system)
            XCTAssertEqual(preferences.appearance, .system)
            XCTAssertTrue(preferences.showsMenuBar)
            XCTAssertEqual(applied, [nil])
            XCTAssertEqual(preferences.language.locale.identifier, Bundle.main.preferredLocalizations.first ?? "en")
        }
    }

    @MainActor
    func testOverridesApplyAndPersistAcrossInstances() throws {
        try withNamedDefaults { defaults, suite in
            var modes: [NSAppearance.Name?] = []
            let preferences = AppPreferences(defaults: defaults) { modes.append($0) }
            preferences.language = .simplifiedChinese
            preferences.appearance = .dark
            preferences.showsMenuBar = false

            let reloaded = try XCTUnwrap(UserDefaults(suiteName: suite))
            let recreated = AppPreferences(defaults: reloaded) { modes.append($0) }
            XCTAssertEqual(recreated.language, .simplifiedChinese)
            XCTAssertEqual(recreated.appearance, .dark)
            XCTAssertFalse(recreated.showsMenuBar)
            recreated.appearance = .light
            recreated.appearance = .system
            XCTAssertEqual(modes, [nil, .darkAqua, .darkAqua, .aqua, nil])
        }
    }

    @MainActor
    func testMalformedPreferencesAndCaptureOverridesStayIsolated() throws {
        try withDefaults { defaults in
            defaults.set("unknown", forKey: "appearance")
            defaults.set("unknown", forKey: "language")
            let initial = AppPreferences(defaults: defaults, setAppearance: { _ in })
            XCTAssertEqual(initial.appearance, .system)
            XCTAssertEqual(initial.language, .system)

            let temporary = AppPreferences(defaults: defaults, languageOverride: .english,
                                           appearanceOverride: .dark, setAppearance: { _ in })
            XCTAssertEqual(temporary.appearance, .dark)
            XCTAssertEqual(temporary.language, .english)
            XCTAssertEqual(defaults.string(forKey: "appearance"), "unknown")
            XCTAssertEqual(defaults.string(forKey: "language"), "unknown")
        }
    }

    func testHostBundlesBothLanguages() {
        XCTAssertTrue(Bundle.main.localizations.contains("en"))
        XCTAssertTrue(Bundle.main.localizations.contains("zh-Hans"))
        XCTAssertEqual(AppLanguage.english.string("app.about"), "About \(AppLanguage.english.string("app.title"))")
        XCTAssertEqual(AppLanguage.simplifiedChinese.string("app.about"), "关于\(AppLanguage.simplifiedChinese.string("app.title"))")
        XCTAssertEqual(AppLanguage.simplifiedChinese.string("Show Main Window"), "显示主窗口")
    }

    @MainActor
    func testLoginItemOnlyRegistersOnRequestAndReportsApproval() {
        var status: SMAppService.Status = .notRegistered
        var registers = 0
        let item = LoginItem(read: { status }, register: {
            registers += 1
            status = .requiresApproval
        }, unregister: { status = .notRegistered })

        XCTAssertFalse(item.isRequested)
        XCTAssertEqual(registers, 0)
        item.setRequested(true)
        XCTAssertEqual(registers, 1)
        XCTAssertTrue(item.isRequested)
        XCTAssertEqual(item.status, .requiresApproval)
        item.setRequested(true)
        XCTAssertEqual(registers, 1)
        item.setRequested(false)
        XCTAssertFalse(item.isRequested)
    }

    @MainActor
    func testLoginItemFailureLeavesSystemStatusIntact() {
        let item = LoginItem(read: { .notRegistered }, register: {
            throw CocoaError(.fileWriteNoPermission)
        }, unregister: {})

        item.setRequested(true)
        XCTAssertTrue(item.failed)
        XCTAssertFalse(item.isRequested)
    }

    @MainActor
    private func withDefaults(_ body: (UserDefaults) -> Void) throws {
        try withNamedDefaults { defaults, _ in body(defaults) }
    }

    @MainActor
    private func withNamedDefaults(_ body: (UserDefaults, String) throws -> Void) throws {
        let suite = "com.example.StarterApp.Tests.\(UUID().uuidString)"
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }
        try body(defaults, suite)
    }
}
