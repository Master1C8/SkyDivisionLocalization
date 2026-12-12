import CryptoKit
import Darwin
import Foundation

struct PackageConfig: Decodable, Sendable {
    let archiveSHA256: String
    let baseFiles: [String: String]
    let files: [String: String]
    let removals: [String]
    let fontLinks: [String: String]
    let languages: [String: String]
}

enum InstallerError: LocalizedError {
    case unsupported(URL, String)
    case damaged(String)
    case occupied(URL)
    case command(String, Int32)

    var errorDescription: String? {
        switch self {
        case let .unsupported(url, detail):
            "\(url.lastPathComponent) does not match the original Sky Division 18 game. \(detail)"
        case let .damaged(detail):
            "Installation could not be verified. \(detail)"
        case let .occupied(url):
            "A different or incomplete installation is already at \(url.path)."
        case let .command(command, status):
            "\(command) exited with status \(status)."
        }
    }
}

// Adapted from Stardew's verified-payload, staged installation and ownership checks.
// A sibling app is published in one exclusive rename, so the original and older builds stay intact.
struct InstallerCore: Sendable {
    private let config: PackageConfig
    private let archive: URL
    private let outputDirectory: URL
    private var fileManager: FileManager { .default }

    init(resources: URL, outputDirectory: URL) throws {
        self.config = try JSONDecoder().decode(
            PackageConfig.self,
            from: Data(contentsOf: resources.appendingPathComponent("PackageConfig.json"))
        )
        self.archive = resources.appendingPathComponent("Languages.tar.gz")
        self.outputDirectory = outputDirectory
    }

    var languageCount: Int { config.languages.count }

    func detectInstallation() -> URL? {
        let home = fileManager.homeDirectoryForCurrentUser
        let roots = [home.appendingPathComponent("Downloads"),
                     URL(fileURLWithPath: "/Applications"), home.appendingPathComponent("Applications"),
                     outputDirectory]
        return roots.lazy.compactMap { root in
            ["skydivision.app", "Sky Division.app"].lazy.map { root.appendingPathComponent($0) }
                .first(where: self.isGameBundle)
        }.first
    }

    func isGameBundle(_ url: URL) -> Bool {
        fileManager.isExecutableFile(atPath: url.appendingPathComponent("Contents/MacOS/skydivision").path)
    }

    func install(from selected: URL) throws -> URL {
        let source = selected.resolvingSymlinksInPath()
        guard isGameBundle(source) else {
            throw InstallerError.unsupported(source, "Choose the original macOS app.")
        }

        let version = String(config.archiveSHA256.prefix(12))
        let output = outputDirectory.appendingPathComponent("Sky Division VN Revival \(version).app")
        guard try digest(archive) == config.archiveSHA256 else {
            throw InstallerError.damaged("The bundled language archive has changed.")
        }
        if exists(output) {
            guard output.resolvingSymlinksInPath() == output,
                  try isInstalled(output) else { throw InstallerError.occupied(output) }
            return output
        }
        try verifySource(source)

        let stage = outputDirectory.appendingPathComponent(".skydivision-install-\(UUID())")
        try fileManager.createDirectory(at: stage, withIntermediateDirectories: false,
                                        attributes: [.posixPermissions: 0o700])
        defer { try? fileManager.removeItem(at: stage) }
        let payload = stage.appendingPathComponent("payload")
        let game = stage.appendingPathComponent(output.lastPathComponent)
        try fileManager.createDirectory(at: payload, withIntermediateDirectories: false)
        try run("/usr/bin/tar", ["-xf", archive.path, "-C", payload.path])
        // This is a generated bundle with its own identity and signature.
        try run("/usr/bin/ditto", ["--noqtn", source.path, game.path])
        try verifySource(game)

        for path in config.removals {
            try fileManager.removeItem(at: checkedURL(path, below: game))
        }
        for (path, expected) in config.files.sorted(by: { $0.key < $1.key }) {
            let file = try checkedURL(path, below: payload)
            guard try digest(file) == expected else { throw InstallerError.damaged(path) }
            let destination = try checkedURL(path, below: game)
            try fileManager.createDirectory(at: destination.deletingLastPathComponent(),
                                            withIntermediateDirectories: true)
            if exists(destination) {
                try fileManager.removeItem(at: destination)
            }
            try fileManager.moveItem(at: file, to: destination)
        }
        for (path, target) in config.fontLinks {
            let link = try checkedURL(path, below: game)
            try fileManager.createSymbolicLink(atPath: link.path, withDestinationPath: target)
        }

        let receipt = try receiptURL(game)
        guard !exists(receipt) && isGameBundle(game) else {
            throw InstallerError.damaged("Unexpected install receipt or missing game executable.")
        }
        try Data(config.archiveSHA256.utf8).write(to: receipt, options: .withoutOverwriting)
        try run("/usr/bin/codesign", ["--force", "--deep", "--sign", "-", game.path])
        guard try isInstalled(game) else { throw InstallerError.damaged("Staged game files differ.") }

        guard renameatx_np(AT_FDCWD, game.path, AT_FDCWD, output.path, UInt32(RENAME_EXCL)) == 0 else {
            let failure = errno
            if failure == EEXIST {
                guard output.resolvingSymlinksInPath() == output,
                      try isInstalled(output) else { throw InstallerError.occupied(output) }
                return output
            }
            throw POSIXError(POSIXErrorCode(rawValue: failure) ?? .EIO)
        }
        return output
    }

    private func verifySource(_ source: URL) throws {
        for (path, expected) in config.baseFiles.sorted(by: { $0.key < $1.key }) {
            let file = try checkedURL(path, below: source)
            guard (try? digest(file)) == expected else {
                throw InstallerError.unsupported(source, path)
            }
        }
        for path in Set(config.files.keys).subtracting(config.baseFiles.keys).union(config.fontLinks.keys) {
            let file = try checkedURL(path, below: source)
            guard !exists(file) else { throw InstallerError.unsupported(source, path) }
        }
        for target in config.fontLinks.values where target.hasPrefix("/") {
            guard fileManager.isReadableFile(atPath: target) else {
                throw InstallerError.damaged("The required macOS font is missing at \(target).")
            }
        }
    }

    private func isInstalled(_ game: URL) throws -> Bool {
        let receipt = try receiptURL(game)
        guard (try? Data(contentsOf: receipt)) == Data(config.archiveSHA256.utf8),
              isGameBundle(game) else { return false }
        for (path, expected) in config.files {
            let file = try checkedURL(path, below: game)
            guard (try? digest(file)) == expected else { return false }
        }
        for path in config.removals {
            if try exists(checkedURL(path, below: game)) { return false }
        }
        for (path, target) in config.fontLinks {
            let link = try checkedURL(path, below: game, allowLeafLink: true)
            guard (try? fileManager.destinationOfSymbolicLink(atPath: link.path)) == target,
                  fileManager.isReadableFile(atPath: link.path) else { return false }
        }
        return true
    }

    private func receiptURL(_ game: URL) throws -> URL {
        try checkedURL("Contents/Resources/VNRevivalInstall.sha256", below: game)
    }

    private func checkedURL(_ path: String, below root: URL, allowLeafLink: Bool = false) throws -> URL {
        let parts = path.split(separator: "/", omittingEmptySubsequences: false)
        guard parts.allSatisfy({ !$0.isEmpty && $0 != "." && $0 != ".." }) else {
            throw InstallerError.damaged(path)
        }
        var url = root
        for (index, part) in parts.enumerated() {
            url.appendPathComponent(String(part))
            if (!allowLeafLink || index < parts.count - 1),
               (try? fileManager.destinationOfSymbolicLink(atPath: url.path)) != nil {
                throw InstallerError.damaged("Unexpected symbolic link at \(url.path).")
            }
        }
        return url
    }

    private func exists(_ path: URL) -> Bool {
        fileManager.fileExists(atPath: path.path)
            || (try? fileManager.destinationOfSymbolicLink(atPath: path.path)) != nil
    }

    private func digest(_ file: URL) throws -> String {
        let data = try Data(contentsOf: file, options: .mappedIfSafe)
        return SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
    }

    private func run(_ executable: String, _ arguments: [String]) throws {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: executable)
        process.arguments = arguments
        try process.run()
        process.waitUntilExit()
        guard process.terminationStatus == 0 else {
            throw InstallerError.command(executable, process.terminationStatus)
        }
    }
}
