import AppKit
import ServiceManagement
import SwiftUI

struct HomeView: View {
    var body: some View {
        ContentUnavailableView {
            Label("Ready to start", systemImage: "macwindow")
        } description: {
            Text("Choose a language, an appearance, and whether to show the menu bar item.")
        } actions: {
            SettingsLink { Text("Open Settings") }
                .buttonStyle(.borderedProminent)
                .accessibilityIdentifier("home.settings")
        }
        .frame(minWidth: 460, minHeight: 300)
    }
}

struct SettingsView: View {
    @Bindable var preferences: AppPreferences
    var loginItem: LoginItem
    @Environment(\.scenePhase) private var scenePhase

    var body: some View {
        Form {
            Section("General") {
                Picker("Language", selection: $preferences.language) {
                    Text("Follow System").tag(AppLanguage.system)
                    Text(verbatim: "English").tag(AppLanguage.english)
                    Text(verbatim: "简体中文").tag(AppLanguage.simplifiedChinese)
                }
                .accessibilityIdentifier("settings.language")
                Picker("Appearance", selection: $preferences.appearance) {
                    Text("Follow System").tag(AppAppearance.system)
                    Text("Light").tag(AppAppearance.light)
                    Text("Dark").tag(AppAppearance.dark)
                }
                .accessibilityIdentifier("settings.appearance")
                Toggle("Show menu bar item", isOn: $preferences.showsMenuBar)
                    .accessibilityIdentifier("settings.menuBar")
            }

            Section {
                Toggle("Open at login", isOn: Binding(
                    get: { loginItem.isRequested },
                    set: { loginItem.setRequested($0) }
                ))
                .disabled(!loginItem.canChange)

                if loginItem.status == .requiresApproval || loginItem.failed {
                    if loginItem.failed {
                        Label("Could not change the login item.", systemImage: "exclamationmark.circle")
                    } else {
                        Text("Approve this app in System Settings to open it at login.")
                    }
                    Button("Open Login Items Settings") {
                        SMAppService.openSystemSettingsLoginItems()
                    }
                }
            } header: {
                Text("Startup")
            }
        }
        .formStyle(.grouped)
        .frame(width: 520, height: 330)
        .onAppear { loginItem.refresh() }
        .onChange(of: scenePhase) { _, phase in
            if phase == .active { loginItem.refresh() }
        }
    }
}

struct AboutView: View {
    private var version: String {
        Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "0"
    }

    private var build: String {
        Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "0"
    }

    var body: some View {
        VStack(spacing: 10) {
            Image(systemName: "macwindow")
                .font(.system(size: 46, weight: .regular))
                .foregroundStyle(.tint)
                .accessibilityHidden(true)
            Text("app.title")
                .font(.title2.weight(.semibold))
            Text("Version \(version) (Build \(build))")
                .font(.subheadline)
                .foregroundStyle(.secondary)
        }
        .frame(width: 340, height: 200)
    }
}

struct MenuPanel: View {
    @Environment(\.openWindow) private var openWindow
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("app.title")
                .font(.headline)
                .padding(.bottom, 3)
            Button {
                openWindow(id: AppWindow.main)
                NSApplication.shared.activate(ignoringOtherApps: true)
            } label: {
                action("Show Main Window", icon: "macwindow")
            }
            SettingsLink {
                action("Open Settings", icon: "gearshape")
            }
            Divider()
            Button {
                dismiss()
            } label: {
                action("Close Panel", icon: "xmark")
            }
        }
        .buttonStyle(.borderless)
        .padding(16)
        .frame(width: 245, alignment: .leading)
    }

    private func action(_ name: LocalizedStringKey, icon: String) -> some View {
        Label(name, systemImage: icon)
            .frame(maxWidth: .infinity, minHeight: 24, alignment: .leading)
            .contentShape(Rectangle())
    }
}


// The system Settings scene keeps its native window and controls.
struct SettingsWindowTitle: NSViewRepresentable {
    let title: String

    func makeNSView(context: Context) -> TitleView { TitleView(frame: .zero) }

    func updateNSView(_ view: TitleView, context: Context) {
        view.title = title
        view.refreshTitle()
    }

    final class TitleView: NSView {
        var title = ""

        override func viewDidMoveToWindow() {
            super.viewDidMoveToWindow()
            refreshTitle()
        }

        func refreshTitle() {
            guard !title.isEmpty, let window else { return }
            if window.title != title {
                window.title = title
            }
            Task { @MainActor [weak self, weak window] in
                guard let self, let window, self.window === window, window.title != self.title else { return }
                window.title = self.title
            }
        }
    }
}
