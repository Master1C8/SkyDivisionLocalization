// Read-only OCR triage for source assets. It does not establish visual QA.
import CryptoKit
import Foundation
import Vision

struct Observation: Encodable {
    let text: String
    let confidence: Float
}

struct Result: Encodable {
    let path: String
    let sha256: String?
    let observations: [Observation]
    let error: String?
}

let args = CommandLine.arguments
guard args.count == 2 || args.count == 3 else {
    fputs("Usage: swift tools/scan-images.swift GAME_DIRECTORY [CANDIDATE_LIST]\n", stderr)
    exit(2)
}
let root = URL(fileURLWithPath: args[1], isDirectory: true).standardizedFileURL
guard let files = FileManager.default.enumerator(at: root, includingPropertiesForKeys: nil) else {
    fputs("Cannot enumerate source assets\n", stderr)
    exit(2)
}
let requested: Set<String>?
if args.count == 3 {
    requested = Set(try String(contentsOfFile: args[2], encoding: .utf8).split(separator: "\n").map(String.init))
} else {
    requested = nil
}
let extensions: Set<String> = ["png", "jpg", "jpeg", "webp", "bmp"]
let paths = files.compactMap { $0 as? URL }.filter {
    extensions.contains($0.pathExtension.lowercased())
        && !$0.path.hasPrefix(root.path + "/tl/")
        && (requested?.contains(String($0.path.dropFirst(root.path.count + 1))) ?? true)
}.sorted { $0.path < $1.path }
if let requested = requested, requested.count != paths.count {
    fputs("Candidate list does not match the source image set\n", stderr)
    exit(2)
}
let encoder = JSONEncoder()
encoder.outputFormatting = [.sortedKeys, .withoutEscapingSlashes]
var successes = 0
for file in paths {
    let path = String(file.path.dropFirst(root.path.count + 1))
    let result: Result
    do {
        let bytes = try Data(contentsOf: file, options: .mappedIfSafe)
        let hash = SHA256.hash(data: bytes).map { String(format: "%02x", $0) }.joined()
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = requested == nil ? .fast : .accurate
        request.recognitionLanguages = ["es-ES", "en-US"]
        request.usesLanguageCorrection = false
        try VNImageRequestHandler(data: bytes).perform([request])
        let observations = (request.results ?? []).compactMap { item -> Observation? in
            guard let value = item.topCandidates(1).first else { return nil }
            return Observation(text: value.string, confidence: value.confidence)
        }
        result = Result(path: path, sha256: hash, observations: observations, error: nil)
        successes += 1
    } catch {
        result = Result(path: path, sha256: nil, observations: [], error: error.localizedDescription)
    }
    FileHandle.standardOutput.write(try encoder.encode(result))
    FileHandle.standardOutput.write(Data([10]))
}
fputs("OCR completed for \(successes)/\(paths.count) source images\n", stderr)
exit(successes == paths.count ? 0 : 1)
