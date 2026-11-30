/// Which confirmation path a BirdNET detection takes (owner's decision, 2026-11-23).
public enum ConfirmationBand: String, Sendable {
    /// Below the silent band: dropped.
    case ignored
    /// Silent check: shown only if observed locally and Perch agrees.
    case silent
    /// Unsure, new, rare, threatened or rarely observed locally: four checks, two needed.
    case checks
    /// Sure and common: confirmed once heard again, no Perch call.
    case repeatToConfirm = "repeat"
    /// Sure and common, when confirming twice is off.
    case atOnce = "at_once"
}

public func confirmationBand(
    confidence: Double,
    isRare: Bool,
    local: LocalLevel,
    thresholds: Thresholds = .standard,
    confirmTwice: Bool? = nil
) -> ConfirmationBand {
    if confidence < thresholds.silentCheckMin { return .ignored }
    if confidence < thresholds.minConfidence { return .silent }
    if confidence < thresholds.secondOpinionThreshold || isRare || local == .rare { return .checks }
    return (confirmTwice ?? thresholds.commonConfirmTwice) ? .repeatToConfirm : .atOnce
}

public enum SilentCheckOutcome: String, Sendable {
    case rescued, rejected, skipped
}

/// `perch` is nil when Perch was not asked (local check failed first, or Perch off).
public func silentCheckOutcome(
    local: LocalLevel,
    perch: PerchVerdict?,
    score: Double?,
    agreement: Double = Thresholds.standard.perchAgreement
) -> SilentCheckOutcome {
    switch local {
    case .rare: return .rejected
    case .skipped: return .skipped
    case .observed: break
    }
    guard let perch, !perch.isSkipped else { return .skipped }
    return (score ?? 0) >= agreement ? .rescued : .rejected
}
