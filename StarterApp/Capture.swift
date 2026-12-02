#if DEBUG
import AppKit
import SwiftUI

@MainActor
final class DebugCapture {
    enum Scene: String {
        case main, settings, about, menu, gallery, galleryPlain = "gallery-plain"
        var id: String { rawValue }
    }

    let scene: Scene
    let language: AppLanguage
    let appearance: AppAppearance
    let page: GalleryPage?
    let defaults: UserDefaults
    private let receipt: URL
    private var opened = false

    init?(arguments: [String] = ProcessInfo.processInfo.arguments) {
        func value(_ flag: String) -> String? {
            guard let index = arguments.firstIndex(of: flag), arguments.indices.contains(index + 1) else {
                return nil
            }
            return arguments[index + 1]
        }

        guard let target = value("--capture-scene").flatMap(Scene.init(rawValue:)),
              let locale = value("--capture-language").flatMap(AppLanguage.init(rawValue:)),
              let theme = value("--capture-appearance").flatMap(AppAppearance.init(rawValue:)),
              let destination = value("--capture-receipt"), destination.hasPrefix("/"),
              let defaults = UserDefaults(suiteName: "com.example.StarterApp.Capture.\(UUID().uuidString)")
        else { return nil }

        scene = target
        language = locale
        appearance = theme
        page = value("--capture-page").flatMap(GalleryPage.init(rawValue:))
        receipt = URL(fileURLWithPath: destination)
        self.defaults = defaults
    }

    func present(openWindow: OpenWindowAction, openSettings: OpenSettingsAction) {
        guard !opened else { return }
        opened = true
        NSApplication.shared.activate(ignoringOtherApps: true)
        switch scene {
        case .main, .menu: break
        case .settings: openSettings()
        case .about: openWindow(id: AppWindow.about)
        case .gallery, .galleryPlain: openWindow(id: scene.id)
        }
    }

    func ready(window: NSWindow) {
        guard window.windowNumber > 0, window.isVisible else { return }
        let best = window.effectiveAppearance.bestMatch(from: [.aqua, .darkAqua])
        let evidence = [
            "pid": String(ProcessInfo.processInfo.processIdentifier),
            "window": String(window.windowNumber),
            "scene": scene.rawValue,
            "language": language.locale.identifier,
            "appearance": best == .darkAqua ? "dark" : "light",
        ]
        do {
            try JSONSerialization.data(withJSONObject: evidence).write(to: receipt, options: [.atomic])
        } catch {
            NSLog("Could not record the screenshot window: %@", error.localizedDescription)
        }
    }
}

struct CaptureHost: ViewModifier {
    let capture: DebugCapture?
    @Environment(\.openWindow) private var openWindow
    @Environment(\.openSettings) private var openSettings

    func body(content: Content) -> some View {
        content.task {
            capture?.present(openWindow: openWindow, openSettings: openSettings)
        }
    }
}

extension View {
    @ViewBuilder
    func captureWindow(_ scene: DebugCapture.Scene, for capture: DebugCapture?) -> some View {
        if let capture, capture.scene == scene {
            background(CaptureProbe(capture: capture))
        } else {
            self
        }
    }
}

private struct CaptureProbe: NSViewRepresentable {
    let capture: DebugCapture

    func makeNSView(context: Context) -> ProbeView { ProbeView(capture: capture) }
    func updateNSView(_ view: ProbeView, context: Context) {}

    final class ProbeView: NSView {
        private let capture: DebugCapture

        init(capture: DebugCapture) {
            self.capture = capture
            super.init(frame: .zero)
        }

        required init?(coder: NSCoder) { nil }

        override func viewDidMoveToWindow() {
            super.viewDidMoveToWindow()
            guard let window else { return }
            Task { @MainActor [weak self, weak window] in
                try? await Task.sleep(for: .milliseconds(550))
                guard let self, let window, self.window === window else { return }
                self.capture.ready(window: window)
            }
        }
    }
}
#endif
