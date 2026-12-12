import AppKit
import Foundation
import UniformTypeIdentifiers

enum InstallerPhase: Equatable {
    case preparing
    case installing
    case ready
    case failed
}

@MainActor
final class AppState: ObservableObject {
    @Published private(set) var phase: InstallerPhase = .preparing
    @Published private(set) var message = "Preparing installation…"

    let copy = InstallerCopy()
    private var source: URL?
    private var installed: URL?
    private var hasStarted = false

    var phaseTitle: String {
        switch phase {
        case .preparing: copy.windowTitle
        case .installing: "Installing languages"
        case .ready: "Ready to play"
        case .failed: "Installation failed"
        }
    }

    func start() async {
        guard !hasStarted else { return }
        hasStarted = true
        phase = .preparing
        message = "Finding Sky Division…"
        do {
            guard let resources = Bundle.main.resourceURL else {
                throw InstallerError.damaged("Missing installer resources.")
            }
            let directory = Bundle.main.bundleURL.deletingLastPathComponent().resolvingSymlinksInPath()
            let core = try InstallerCore(resources: resources, outputDirectory: directory)
            if source == nil {
                source = core.detectInstallation()
            }
            guard let source else {
                return fail("Choose your original Sky Division 18 app to install the language packs.")
            }
            phase = .installing
            message = "Installing \(core.languageCount) languages…"
            installed = try await Task.detached(priority: .userInitiated) {
                try core.install(from: source)
            }.value
            phase = .ready
            message = "\(core.languageCount) languages installed. Choose your language in the game menu."
        } catch {
            fail(error.localizedDescription)
        }
    }

    func retry() async {
        hasStarted = false
        await start()
    }

    func chooseGameFolder() async {
        let panel = NSOpenPanel()
        panel.title = "Choose Sky Division"
        panel.allowedContentTypes = [.applicationBundle]
        panel.canChooseDirectories = false
        panel.canChooseFiles = true
        panel.allowsMultipleSelection = false
        guard panel.runModal() == .OK, let selected = panel.url else { return }
        source = selected
        await retry()
    }

    func launchGame() async {
        guard phase == .ready, let installed else { return }
        message = "Launching Sky Division…"
        do {
            _ = try await NSWorkspace.shared.openApplication(at: installed, configuration: .init())
            NSApplication.shared.terminate(nil)
        } catch {
            message = error.localizedDescription
        }
    }

    private func fail(_ text: String) {
        phase = .failed
        message = text
    }
}

struct InstallerCopy {
    let windowTitle = "Sky Division Language Installer"
    let launchButton = "Launch game"
    let chooseGameButton = "Choose game…"
    let retryButton = "Retry"
    let waitHint = "The game and its language packs are being prepared."
}
