import Foundation

/// One bird in the walk journal: the only thing the companion keeps about what it
/// heard. Never sound (AGENTS.md rule 3, MOUL-63): no samples, clip, file path or
/// recording reference. The app's stored model and the synced page use exactly these
/// fields; a test fails if one is added without updating `allowedFields`.
public struct Sighting: Codable, Equatable, Sendable {
    public var scientific: String
    public var time: Date
    public var confidence: Double
    public var state: String
    public var model: String

    public init(scientific: String, time: Date, confidence: Double, state: String, model: String) {
        self.scientific = scientific
        self.time = time
        self.confidence = confidence
        self.state = state
        self.model = model
    }

    /// Species, time, confidence, confirmation state and the model that heard it.
    public static let allowedFields: Set<String> = ["scientific", "time", "confidence", "state", "model"]
}
