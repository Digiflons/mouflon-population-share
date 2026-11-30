import Foundation

/// The BirdNET acoustic models the shared rule knows. The garden App on the Pi
/// uses 2.4; the companion uses 3.0 (Apache 2.0), whose limits start provisional.
public enum AcousticModel: String, CaseIterable, Sendable {
    case birdnet24 = "birdnet-2.4"
    case birdnet30 = "birdnet-3.0"

    /// The model the companion runs on the phone.
    public static let companion: AcousticModel = .birdnet30
}

public enum ThresholdsError: Error, Equatable {
    case unknownModel(String)
    case unsupportedVersion(Int)
}

/// Limits shared with the garden App on the Pi (`shared/confirmation/thresholds.json`),
/// resolved for one acoustic model: that model's score limits plus every shared limit.
/// The companion loads the bundled file at start-up; `builtIn(_:)` mirrors it so the
/// logic also works without the file, and a test keeps both equal.
public struct Thresholds: Equatable, Sendable {
    public var version: Int
    public var model: String
    /// True until the model's score limits are calibrated from data.
    public var provisional: Bool
    public var silentCheckMin: Double
    public var minConfidence: Double
    public var secondOpinionThreshold: Double
    public var rareMinConfidence: Double
    public var perchAgreement: Double
    public var perchLogitOffset: Double
    public var confirmWindowMinutes: Int
    public var requiredChecks: Int
    public var requiredChecksRescued: Int
    public var commonConfirmTwice: Bool
    public var localMinRecords: Int
    public var localMinShare: Double
    public var weeks: Int
    public var rareGardenDays: Int
    public var regionalThreshold: Double

    public static let supportedVersion = 2

    /// The companion's limits (BirdNET 3.0).
    public static let standard = builtIn(.companion)

    public static func builtIn(_ model: AcousticModel) -> Thresholds {
        Thresholds(
            version: 2,
            model: model.rawValue,
            provisional: model == .birdnet30,
            silentCheckMin: 0.20,
            minConfidence: 0.50,
            secondOpinionThreshold: 0.75,
            rareMinConfidence: 0.75,
            perchAgreement: 0.70,
            perchLogitOffset: 8.0,
            confirmWindowMinutes: 15,
            requiredChecks: 2,
            requiredChecksRescued: 3,
            commonConfirmTwice: true,
            localMinRecords: 30,
            localMinShare: 0.0001,
            weeks: 48,
            rareGardenDays: 3,
            regionalThreshold: 0.10
        )
    }

    public var confirmWindow: TimeInterval { TimeInterval(confirmWindowMinutes * 60) }

    public static func load(from url: URL, model: AcousticModel = .companion) throws -> Thresholds {
        try load(from: url, modelName: model.rawValue)
    }

    public static func load(from url: URL, modelName: String) throws -> Thresholds {
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        let file = try decoder.decode(ThresholdsFile.self, from: Data(contentsOf: url))
        guard file.version == supportedVersion else {
            throw ThresholdsError.unsupportedVersion(file.version)
        }
        guard let limits = file.models[modelName] else {
            throw ThresholdsError.unknownModel(modelName)
        }
        let shared = file.shared
        return Thresholds(
            version: file.version,
            model: modelName,
            provisional: limits.status == "provisional",
            silentCheckMin: limits.silentCheckMin,
            minConfidence: limits.minConfidence,
            secondOpinionThreshold: limits.secondOpinionThreshold,
            rareMinConfidence: limits.rareMinConfidence,
            perchAgreement: shared.perchAgreement,
            perchLogitOffset: shared.perchLogitOffset,
            confirmWindowMinutes: shared.confirmWindowMinutes,
            requiredChecks: shared.requiredChecks,
            requiredChecksRescued: shared.requiredChecksRescued,
            commonConfirmTwice: shared.commonConfirmTwice,
            localMinRecords: shared.localMinRecords,
            localMinShare: shared.localMinShare,
            weeks: shared.weeks,
            rareGardenDays: shared.rareGardenDays,
            regionalThreshold: shared.regionalThreshold
        )
    }

    /// Which model each side uses by default (`defaults` in the file).
    public static func defaults(from url: URL) throws -> [String: String] {
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        return try decoder.decode(ThresholdsFile.self, from: Data(contentsOf: url)).defaults
    }
}

/// The file's layout (version 2): `shared` limits, then score limits per model.
struct ThresholdsFile: Decodable {
    struct Shared: Decodable {
        let perchAgreement: Double
        let perchLogitOffset: Double
        let confirmWindowMinutes: Int
        let requiredChecks: Int
        let requiredChecksRescued: Int
        let commonConfirmTwice: Bool
        let localMinRecords: Int
        let localMinShare: Double
        let weeks: Int
        let rareGardenDays: Int
        let regionalThreshold: Double
    }

    struct ModelLimits: Decodable {
        let status: String
        let silentCheckMin: Double
        let minConfidence: Double
        let secondOpinionThreshold: Double
        let rareMinConfidence: Double
    }

    let version: Int
    let defaults: [String: String]
    let shared: Shared
    let models: [String: ModelLimits]
}
