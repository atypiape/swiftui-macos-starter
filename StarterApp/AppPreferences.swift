import AppKit
import Observation
import ServiceManagement

enum AppLanguage: String, CaseIterable, Identifiable {
    case system
    case english = "en"
    case simplifiedChinese = "zh-Hans"

    var id: Self { self }

    var locale: Locale {
        let code = self == .system ? Bundle.main.preferredLocalizations.first ?? "en" : rawValue
        return Locale(identifier: code)
    }

    func string(_ key: String, bundle: Bundle = .main) -> String {
        guard self != .system,
              let url = bundle.url(forResource: rawValue, withExtension: "lproj"),
              let selected = Bundle(url: url) else {
            return bundle.localizedString(forKey: key, value: nil, table: nil)
        }
        return selected.localizedString(forKey: key, value: nil, table: nil)
    }
}

enum AppAppearance: String, CaseIterable, Identifiable {
    case system, light, dark

    var id: Self { self }
    var name: NSAppearance.Name? {
        switch self {
        case .system: nil
        case .light: .aqua
        case .dark: .darkAqua
        }
    }
}

@MainActor
@Observable
final class AppPreferences {
    private let defaults: UserDefaults
    private let setAppearance: (NSAppearance.Name?) -> Void

    var language: AppLanguage {
        didSet { defaults.set(language.rawValue, forKey: "language") }
    }
    var appearance: AppAppearance {
        didSet {
            defaults.set(appearance.rawValue, forKey: "appearance")
            setAppearance(appearance.name)
        }
    }
    var showsMenuBar: Bool {
        didSet { defaults.set(showsMenuBar, forKey: "showsMenuBar") }
    }

    init(defaults: UserDefaults = .standard, languageOverride: AppLanguage? = nil,
         appearanceOverride: AppAppearance? = nil,
         setAppearance: @escaping (NSAppearance.Name?) -> Void = { name in
             NSApplication.shared.appearance = name.flatMap { NSAppearance(named: $0) }
         }) {
        self.defaults = defaults
        self.setAppearance = setAppearance
        language = languageOverride ?? defaults.string(forKey: "language")
            .flatMap(AppLanguage.init(rawValue:)) ?? .system
        appearance = appearanceOverride ?? defaults.string(forKey: "appearance")
            .flatMap(AppAppearance.init(rawValue:)) ?? .system
        showsMenuBar = defaults.object(forKey: "showsMenuBar") as? Bool ?? true
        setAppearance(appearance.name)
    }
}

@MainActor
@Observable
final class LoginItem {
    private let read: () -> SMAppService.Status
    private let register: () throws -> Void
    private let unregister: () throws -> Void
    private(set) var status: SMAppService.Status
    private(set) var failed = false

    convenience init() {
        let service = SMAppService.mainApp
        self.init(read: { service.status }, register: { try service.register() },
                  unregister: { try service.unregister() })
    }

    init(read: @escaping () -> SMAppService.Status, register: @escaping () throws -> Void,
         unregister: @escaping () throws -> Void) {
        self.read = read
        self.register = register
        self.unregister = unregister
        status = read()
    }

    var isRequested: Bool { status == .enabled || status == .requiresApproval }
    var canChange: Bool {
        switch status {
        case .enabled, .requiresApproval, .notRegistered, .notFound: true
        @unknown default: false
        }
    }

    func refresh() {
        status = read()
    }

    func setRequested(_ requested: Bool) {
        refresh()
        guard canChange, requested != isRequested else { return }
        do {
            if requested { try register() } else { try unregister() }
            failed = false
        } catch {
            failed = true
        }
        refresh()
    }
}
