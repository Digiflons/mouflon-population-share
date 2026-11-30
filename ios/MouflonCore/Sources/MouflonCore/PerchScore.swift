import Foundation

/// Perch's raw outputs are logits, not probabilities: the score is
/// sigmoid(logit - offset), calibrated on the Pi (architecture §11).
public enum PerchScore {
    public static func score(logit: Double, offset: Double = Thresholds.standard.perchLogitOffset) -> Double {
        1.0 / (1.0 + exp(offset - logit))
    }

    public static func verdict(score: Double, agreement: Double = Thresholds.standard.perchAgreement) -> PerchVerdict {
        score >= agreement ? .agree : .disagree
    }
}
