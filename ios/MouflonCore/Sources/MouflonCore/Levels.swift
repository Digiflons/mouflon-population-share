/// Local observation level: "observed", "rare" or "skipped:<reason>".
public enum LocalLevel: Equatable, Sendable {
    case observed
    case rare
    case skipped(String)

    public init(rawValue: String) {
        switch rawValue {
        case "observed": self = .observed
        case "rare": self = .rare
        default:
            let reason = rawValue.split(separator: ":", maxSplits: 1).dropFirst().first
            self = .skipped(reason.map(String.init) ?? "unavailable")
        }
    }

    public var rawValue: String {
        switch self {
        case .observed: "observed"
        case .rare: "rare"
        case let .skipped(reason): "skipped:\(reason)"
        }
    }
}

/// Perch's verdict on one window: "agree", "disagree" or "skipped:<reason>".
public enum PerchVerdict: Equatable, Sendable {
    case agree
    case disagree
    case skipped(String)

    public init(rawValue: String) {
        switch rawValue {
        case "agree": self = .agree
        case "disagree": self = .disagree
        default:
            let reason = rawValue.split(separator: ":", maxSplits: 1).dropFirst().first
            self = .skipped(reason.map(String.init) ?? "unavailable")
        }
    }

    public var rawValue: String {
        switch self {
        case .agree: "agree"
        case .disagree: "disagree"
        case let .skipped(reason): "skipped:\(reason)"
        }
    }

    public var isSkipped: Bool {
        if case .skipped = self { return true }
        return false
    }
}
