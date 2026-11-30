public enum GardenLevel: String, Sendable {
    case new, rare, regular
}

public enum RegionalLevel: String, Sendable {
    case unknown, unusual, usual
}

/// "new" (never logged), "rare" (heard on fewer than `rareDays` distinct days in the
/// last 12 months) or "regular". The companion uses the same rule for its own walk
/// journal ("Nouveau pour moi").
public func gardenLevel(firstEver: Bool, distinctDays: Int, rareDays: Int = Thresholds.standard.rareGardenDays) -> GardenLevel {
    if firstEver { return .new }
    return distinctDays < rareDays ? .rare : .regular
}

public func regionalLevel(probability: Double?, threshold: Double = Thresholds.standard.regionalThreshold) -> RegionalLevel {
    guard let probability else { return .unknown }
    return probability < threshold ? .unusual : .usual
}
