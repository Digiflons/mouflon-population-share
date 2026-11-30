import Foundation

/// The bundled Belgian GBIF weekly statistics (`app/crosscheck/belgium-weekly.json`),
/// the same file as the Pi's. Read only, never fetched from the internet.
public struct LocalObservations: Sendable {
    public enum LoadError: Error, Equatable {
        case unexpectedCalendar
        case wrongWeekCount
    }

    public let totals: [Int]
    public let species: [String: [Int]]
    public let aliases: [String: String]
    public let years: [Int]
    public let minRecords: Int
    public let minShare: Double

    public init(
        totals: [Int],
        species: [String: [Int]],
        aliases: [String: String] = [:],
        years: [Int] = [],
        thresholds: Thresholds = .standard
    ) throws {
        let weeks = BirdNETCalendar.weeks
        guard totals.count == weeks, species.values.allSatisfy({ $0.count == weeks }) else {
            throw LoadError.wrongWeekCount
        }
        self.totals = totals
        self.species = species
        self.aliases = aliases
        self.years = years
        minRecords = thresholds.localMinRecords
        minShare = thresholds.localMinShare
    }

    private struct File: Decodable {
        let calendar: String
        let totals: [Int]
        let species: [String: [Int]]
        let aliases: [String: String]?
        let years: [Int]?
    }

    public static func load(from url: URL, thresholds: Thresholds = .standard) throws -> LocalObservations {
        let file = try JSONDecoder().decode(File.self, from: Data(contentsOf: url))
        guard file.calendar == "birdnet-48" else { throw LoadError.unexpectedCalendar }
        return try LocalObservations(
            totals: file.totals,
            species: file.species,
            aliases: file.aliases ?? [:],
            years: file.years ?? [],
            thresholds: thresholds
        )
    }

    private func counts(_ scientific: String) -> [Int]? {
        if let found = species[scientific] { return found }
        if let alias = aliases[scientific] { return species[alias] }
        return nil
    }

    private static func around(_ values: [Int], week: Int) -> Int {
        let weeks = BirdNETCalendar.weeks
        let i = week - 1
        return values[(i - 1 + weeks) % weeks] + values[i] + values[(i + 1) % weeks]
    }

    /// Records over the week and its two neighbours, and their share of all bird records.
    public func share(_ scientific: String, week: Int) -> (records: Int, share: Double) {
        guard let values = counts(scientific) else { return (0, 0) }
        let records = Self.around(values, week: week)
        let total = Self.around(totals, week: week)
        return (records, total > 0 ? Double(records) / Double(total) : 0)
    }

    public func level(_ scientific: String, week: Int) -> LocalLevel {
        let found = share(scientific, week: week)
        return found.records >= minRecords && found.share >= minShare ? .observed : .rare
    }
}
