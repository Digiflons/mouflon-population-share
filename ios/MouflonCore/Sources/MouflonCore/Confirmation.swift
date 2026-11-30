import Foundation

/// One BirdNET detection. On the phone, `source` is the walk ("Promenade"), never a
/// recording: windows of sound are not part of the logic.
public struct Observation: Equatable, Sendable {
    public let when: Date
    public let source: String
    public let confidence: Double

    public init(when: Date, source: String, confidence: Double) {
        self.when = when
        self.source = source
        self.confidence = confidence
    }
}

public enum CheckKey: String, CaseIterable, Sendable {
    case confident, again, perch, local
}

public enum CheckState: String, Sendable {
    case done, pending, failed, skipped
}

public enum ConfirmationState: String, Sendable {
    case confirmed, provisional
}

/// A bird shown at once as provisional while it is being confirmed.
public struct PendingEntry: Equatable, Sendable {
    public let scientific: String
    public let firstSeen: Date
    public internal(set) var observations: [Observation] = []
    public internal(set) var perch: PerchVerdict
    public internal(set) var local: LocalLevel
    /// Checks needed: 2 normally, 3 for a bird rescued by the silent check.
    public let required: Int
    /// A sure, common bird: confirmed only once heard again.
    public let needsRepeat: Bool
}

/// The two-of-four rule, a port of the Pi's `ConfirmationTracker`
/// (`shared/confirmation/`, tested against the same fixtures):
///
/// 1. confident: a detection at or above `rareMinConfidence`;
/// 2. again: heard at least twice within the window;
/// 3. perch: Perch agrees on the same window;
/// 4. local: regularly observed in Belgium at this time of year.
///
/// A skipped check never blocks.
public final class ConfirmationTracker {
    public let minConfidence: Double
    public let window: TimeInterval
    public let localLookup: ((String, Date) -> LocalLevel)?
    public private(set) var pending: [String: PendingEntry] = [:]

    public init(
        thresholds: Thresholds = .standard,
        localLookup: ((String, Date) -> LocalLevel)? = nil
    ) {
        minConfidence = thresholds.rareMinConfidence
        window = thresholds.confirmWindow
        self.localLookup = localLookup
    }

    /// Adds a detection. `required`, `needsRepeat` and `perch` set up a new entry only.
    @discardableResult
    public func observe(
        _ scientific: String,
        _ observation: Observation,
        required: Int = Thresholds.standard.requiredChecks,
        needsRepeat: Bool = false,
        perch: PerchVerdict = .skipped("not_needed")
    ) -> (ConfirmationState, PendingEntry) {
        var entry: PendingEntry
        if let existing = pending[scientific],
           observation.when.timeIntervalSince(existing.firstSeen) <= window
        {
            entry = existing
        } else {
            entry = PendingEntry(
                scientific: scientific,
                firstSeen: observation.when,
                perch: perch,
                local: localLookup?(scientific, observation.when) ?? .skipped("unavailable"),
                required: required,
                needsRepeat: needsRepeat
            )
        }
        entry.observations.append(observation)
        return (settle(entry, store: true), entry)
    }

    /// Stores Perch's verdict. A disagreement is kept over a later skip; an agreement is never lost.
    @discardableResult
    public func recordPerch(_ verdict: PerchVerdict, on entry: inout PendingEntry) -> ConfirmationState {
        let keep = entry.perch == .agree || (entry.perch == .disagree && verdict.isSkipped)
        if !keep { entry.perch = verdict }
        // Only the live entry is written back: an expired or replaced one stays out.
        let live = pending[entry.scientific]?.firstSeen == entry.firstSeen
        return settle(entry, store: live)
    }

    public func needsPerch(_ entry: PendingEntry) -> Bool {
        pending[entry.scientific] != nil && entry.perch != .agree && !entry.needsRepeat
    }

    public func isConfirmed(_ entry: PendingEntry) -> Bool {
        if entry.needsRepeat { return entry.observations.count >= 2 }
        return doneCount(entry) >= entry.required
    }

    public func states(_ entry: PendingEntry) -> [CheckKey: CheckState] {
        let perch: CheckState = switch entry.perch {
        case .agree: .done
        case .disagree: .failed
        case .skipped: .skipped
        }
        let local: CheckState = switch entry.local {
        case .observed: .done
        case .rare: .failed
        case .skipped: .skipped
        }
        return [
            .confident: entry.observations.contains { $0.confidence >= minConfidence } ? .done : .pending,
            .again: entry.observations.count >= 2 ? .done : .pending,
            .perch: perch,
            .local: local,
        ]
    }

    public func doneCount(_ entry: PendingEntry) -> Int {
        states(entry).values.filter { $0 == .done }.count
    }

    /// Progress bar in percent: min(done, needed) / needed; 50 for a sure common bird
    /// waiting for its repeat; 100 once confirmed. Rounded half to even, like the Pi.
    public func progress(_ entry: PendingEntry, confirmed: Bool = false) -> Int {
        if confirmed { return 100 }
        if entry.needsRepeat { return 50 }
        let done = min(doneCount(entry), entry.required)
        return Int((100 * Double(done) / Double(entry.required)).rounded(.toNearestOrEven))
    }

    public func minutesLeft(_ entry: PendingEntry, now: Date) -> Int {
        let left = entry.firstSeen.addingTimeInterval(window).timeIntervalSince(now)
        return max(0, Int(left / 60))
    }

    /// Entries whose window has ended: they are withdrawn.
    public func expire(now: Date) -> [PendingEntry] {
        let expired = pending.values.filter { now.timeIntervalSince($0.firstSeen) > window }
        for entry in expired {
            pending[entry.scientific] = nil
        }
        return expired
    }

    private func settle(_ entry: PendingEntry, store: Bool) -> ConfirmationState {
        if isConfirmed(entry) {
            if store { pending[entry.scientific] = nil }
            return .confirmed
        }
        if store { pending[entry.scientific] = entry }
        return .provisional
    }
}
