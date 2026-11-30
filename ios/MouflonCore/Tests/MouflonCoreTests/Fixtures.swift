import Foundation
import XCTest
@testable import MouflonCore

/// Finds the repository root (the folder holding `shared/confirmation/`) so the
/// tests read the SAME fixtures as the Pi's `tests/mouflon/test_shared_spec.py`.
enum Fixtures {
    static let root: URL = {
        if let env = ProcessInfo.processInfo.environment["MOUFLON_REPO_ROOT"] {
            return URL(fileURLWithPath: env)
        }
        var url = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
        while url.path != "/" {
            let marker = url.appendingPathComponent("shared/confirmation/thresholds.json")
            if FileManager.default.fileExists(atPath: marker.path) { return url }
            url.deleteLastPathComponent()
        }
        fatalError("shared/confirmation not found above \(#filePath)")
    }()

    static let spec = root.appendingPathComponent("shared/confirmation")

    static func url(_ name: String) -> URL {
        spec.appendingPathComponent("fixtures/\(name).json")
    }

    static func load<T: Decodable>(_ type: T.Type, _ name: String) throws -> T {
        try JSONDecoder().decode(T.self, from: Data(contentsOf: url(name)))
    }

    static let thresholdsURL = spec.appendingPathComponent("thresholds.json")

    static func thresholds(_ model: String = AcousticModel.companion.rawValue) throws -> Thresholds {
        try Thresholds.load(from: thresholdsURL, modelName: model)
    }

    /// Each case once per model in the fixture's `models`, unless it names its own.
    static func perModel<C>(_ cases: [C], models: [String], model: (C) -> String?) -> [(String, C)] {
        cases.flatMap { c in (model(c).map { [$0] } ?? models).map { ($0, c) } }
    }
}
