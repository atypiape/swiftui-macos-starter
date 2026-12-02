import SwiftUI

enum AppWindow {
    static let main = "home"
    static let about = "about"
}

@main
struct StarterApplication: App {
    @State private var preferences: AppPreferences
    @State private var loginItem: LoginItem
    @Environment(\.openWindow) private var openWindow

    #if DEBUG
    private let capture = DebugCapture()
    #endif

    init() {
        #if DEBUG
        if let capture {
            _preferences = State(initialValue: AppPreferences(defaults: capture.defaults,
                languageOverride: capture.language, appearanceOverride: capture.appearance))
            _loginItem = State(initialValue: LoginItem(read: { .notRegistered }, register: {}, unregister: {}))
            return
        }
        #endif
        _preferences = State(initialValue: AppPreferences())
        _loginItem = State(initialValue: LoginItem())
    }

    var body: some Scene {
        @Bindable var preferences = preferences

        Window(preferences.language.string("app.title"), id: AppWindow.main) {
            #if DEBUG
            HomeView()
                .modifier(CaptureHost(capture: capture))
                .captureWindow(.main, for: capture)
                .environment(\.locale, preferences.language.locale)
            #else
            HomeView()
                .environment(\.locale, preferences.language.locale)
            #endif
        }
        .defaultSize(width: 620, height: 420)
        .commands {
            CommandGroup(replacing: .appInfo) {
                Button(preferences.language.string("app.about")) {
                    openWindow(id: AppWindow.about)
                }
            }
            #if DEBUG
            CommandMenu(preferences.language.galleryTitle) {
                Button(preferences.language.galleryLabel("With Sidebar", "有侧栏")) { openWindow(id: DebugCapture.Scene.gallery.id) }
                Button(preferences.language.galleryLabel("Without Sidebar", "无侧栏")) { openWindow(id: DebugCapture.Scene.galleryPlain.id) }
            }
            #endif
        }

        Settings {
            #if DEBUG
            settings.captureWindow(.settings, for: capture)
            #else
            settings
            #endif
        }

        Window(preferences.language.string("app.about"), id: AppWindow.about) {
            #if DEBUG
            about.captureWindow(.about, for: capture)
            #else
            about
            #endif
        }
        .windowResizability(.contentSize)

        MenuBarExtra(isInserted: $preferences.showsMenuBar) {
            #if DEBUG
            panel.captureWindow(.menu, for: capture)
            #else
            panel
            #endif
        } label: {
            Image(systemName: "macwindow")
                .accessibilityLabel(Text(verbatim: preferences.language.string("app.menu")))
        }
        .menuBarExtraStyle(.window)

        #if DEBUG
        Window(preferences.language.galleryTitle, id: DebugCapture.Scene.gallery.id) {
            GalleryView(withSidebar: true, initialPage: capture?.page ?? .forms)
                .captureWindow(.gallery, for: capture)
                .environment(\.locale, preferences.language.locale)
        }
        .defaultSize(width: 820, height: 600)

        Window(preferences.language.galleryLabel("UI Gallery — No Sidebar", "界面示例（无侧栏）"),
               id: DebugCapture.Scene.galleryPlain.id) {
            GalleryView(withSidebar: false, initialPage: capture?.page ?? .controls)
                .captureWindow(.galleryPlain, for: capture)
                .environment(\.locale, preferences.language.locale)
        }
        .defaultSize(width: 600, height: 570)
        #endif
    }

    private var settings: some View {
        SettingsView(preferences: preferences, loginItem: loginItem)
            .background(SettingsWindowTitle(title: preferences.language.string("app.settings")))
            .environment(\.locale, preferences.language.locale)
    }

    private var about: some View {
        AboutView()
            .environment(\.locale, preferences.language.locale)
    }

    private var panel: some View {
        MenuPanel()
            .environment(\.locale, preferences.language.locale)
    }
}
