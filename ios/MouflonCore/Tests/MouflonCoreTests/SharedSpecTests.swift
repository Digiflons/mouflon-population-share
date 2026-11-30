import Foundation
import XCTest
@testable import MouflonCore

final class ThresholdsTests: XCTestCase {
    func testBundledFileMatchesTheBuiltInDefaults() throws {
        for model in AcousticModel.allCases {
            XCTAssertEqual(try Fixtures.thresholds(model.rawValue), Thresholds.builtIn(model), model.rawValue)
        }
        XCTAssertEqual(try Fixtures.thresholds(), Thresholds.standard)
    }

    func testTheCompanionRunsBirdNET30() {
        XCTAssertEqual(AcousticModel.companion, .birdnet30)
        XCTAssertEqual(Thresholds.standard.model, "birdnet-3.0")
    }
}

final class ModelsTests: XCTestCase {
    struct File: Decodable {
        struct Case: Decodable {
            let model: String
            let provisional: Bool
            let limits: [String: Double]
        }
        let defaults: [String: String]
        let cases: [Case]
        let unknown: [String]
    }

    func testResolution() throws {
        let file = try Fixtures.load(File.self, "models")
        XCTAssertEqual(file.cases.count, AcousticModel.allCases.count)
        for c in file.cases {
            let t = try Fixtures.thresholds(c.model)
            XCTAssertEqual(t.provisional, c.provisional, c.model)
            let resolved: [String: Double] = [
                "silent_check_min": t.silentCheckMin,
                "min_confidence": t.minConfidence,
                "second_opinion_threshold": t.secondOpinionThreshold,
                "rare_min_confidence": t.rareMinConfidence,
                "perch_agreement": t.perchAgreement,
                "required_checks": Double(t.requiredChecks),
                "confirm_window_minutes": Double(t.confirmWindowMinutes),
            ]
            for (key, value) in c.limits {
                XCTAssertEqual(resolved[key], value, "\(c.model) \(key)")
            }
        }
        XCTAssertEqual(try Thresholds.defaults(from: Fixtures.thresholdsURL), file.defaults)
    }

    func testUnknownModelsAreRefused() throws {
        for name in try Fixtures.load(File.self, "models").unknown {
            XCTAssertThrowsError(try Fixtures.thresholds(name)) { error in
                XCTAssertEqual(error as? ThresholdsError, .unknownModel(name))
            }
        }
    }
}

final class CalendarTests: XCTestCase {
    struct File: Decodable {
        struct Case: Decodable { let date: String; let week: Int }
        let cases: [Case]
    }

    func testWeeks() throws {
        let file = try Fixtures.load(File.self, "calendar")
        XCTAssertFalse(file.cases.isEmpty)
        for c in file.cases {
            let parts = c.date.split(separator: "-").compactMap { Int($0) }
            XCTAssertEqual(BirdNETCalendar.week(month: parts[1], day: parts[2]), c.week, c.date)
        }
    }
}

final class PerchScoreTests: XCTestCase {
    struct File: Decodable {
        struct Case: Decodable { let logit: Double; let score: Double; let agree: Bool }
        let cases: [Case]
    }

    func testScoresAndAgreement() throws {
        let thresholds = try Fixtures.thresholds()
        for c in try Fixtures.load(File.self, "perch_score").cases {
            let score = PerchScore.score(logit: c.logit, offset: thresholds.perchLogitOffset)
            XCTAssertEqual(score, c.score, accuracy: 1e-3, "logit \(c.logit)")
            let verdict = PerchScore.verdict(score: score, agreement: thresholds.perchAgreement)
            XCTAssertEqual(verdict == .agree, c.agree, "logit \(c.logit)")
        }
    }
}

final class BandTests: XCTestCase {
    struct File: Decodable {
        struct Case: Decodable {
            let name: String
            let confidence: Double
            let is_rare: Bool
            let local: String
            let confirm_twice: Bool?
            let model: String?
            let band: String
        }
        let models: [String]
        let cases: [Case]
    }

    func testBands() throws {
        let file = try Fixtures.load(File.self, "bands")
        let runs = Fixtures.perModel(file.cases, models: file.models) { $0.model }
        XCTAssertGreaterThan(runs.count, file.cases.count)
        for (model, c) in runs {
            let thresholds = try Fixtures.thresholds(model)
            let band = confirmationBand(
                confidence: c.confidence,
                isRare: c.is_rare,
                local: LocalLevel(rawValue: c.local),
                thresholds: thresholds,
                confirmTwice: c.confirm_twice
            )
            XCTAssertEqual(band.rawValue, c.band, "\(model): \(c.name)")
        }
    }
}

final class SilentCheckTests: XCTestCase {
    struct File: Decodable {
        struct Case: Decodable {
            let name: String
            let local: String
            let perch: String?
            let score: Double?
            let outcome: String
        }
        let cases: [Case]
    }

    func testOutcomes() throws {
        let thresholds = try Fixtures.thresholds()
        for c in try Fixtures.load(File.self, "silent_check").cases {
            let outcome = silentCheckOutcome(
                local: LocalLevel(rawValue: c.local),
                perch: c.perch.map(PerchVerdict.init(rawValue:)),
                score: c.score,
                agreement: thresholds.perchAgreement
            )
            XCTAssertEqual(outcome.rawValue, c.outcome, c.name)
        }
    }
}

final class LocalCheckTests: XCTestCase {
    struct File: Decodable {
        struct Table: Decodable {
            struct Species: Decodable { let `default`: Int; let weeks: [String: Int] }
            let total_per_week: Int
            let aliases: [String: String]
            let species: [String: Species]
        }

        struct Case: Decodable {
            let table: String
            let species: String
            let week: Int
            let records: Int?
            let level: String
        }

        let tables: [String: Table]
        let cases: [Case]
    }

    func testLevels() throws {
        let thresholds = try Fixtures.thresholds()
        let file = try Fixtures.load(File.self, "local_check")
        var tables: [String: LocalObservations] = [:]
        for (name, spec) in file.tables {
            let expand = { (s: File.Table.Species) in
                (1 ... BirdNETCalendar.weeks).map { s.weeks[String($0)] ?? s.default }
            }
            tables[name] = try LocalObservations(
                totals: Array(repeating: spec.total_per_week, count: BirdNETCalendar.weeks),
                species: spec.species.mapValues(expand),
                aliases: spec.aliases,
                thresholds: thresholds
            )
        }
        // The real table, shared with the Pi.
        tables["bundled"] = try LocalObservations.load(
            from: Fixtures.root.appendingPathComponent("app/crosscheck/belgium-weekly.json"),
            thresholds: thresholds
        )
        XCTAssertFalse(file.cases.isEmpty)
        for c in file.cases {
            let table = try XCTUnwrap(tables[c.table], c.table)
            let label = "\(c.species) week \(c.week)"
            if let records = c.records {
                XCTAssertEqual(table.share(c.species, week: c.week).records, records, label)
            }
            XCTAssertEqual(table.level(c.species, week: c.week).rawValue, c.level, label)
        }
    }

    func testRejectsAWrongCalendar() {
        XCTAssertThrowsError(try LocalObservations(totals: [1, 2], species: [:]))
    }
}

final class RarityTests: XCTestCase {
    struct File: Decodable {
        struct Garden: Decodable { let first_ever: Bool; let distinct_days: Int; let level: String }
        struct Regional: Decodable { let probability: Double?; let level: String }
        let garden: [Garden]
        let regional: [Regional]
    }

    func testLevels() throws {
        let thresholds = try Fixtures.thresholds()
        let file = try Fixtures.load(File.self, "garden_rarity")
        for c in file.garden {
            let level = gardenLevel(firstEver: c.first_ever, distinctDays: c.distinct_days, rareDays: thresholds.rareGardenDays)
            XCTAssertEqual(level.rawValue, c.level)
        }
        for c in file.regional {
            let level = regionalLevel(probability: c.probability, threshold: thresholds.regionalThreshold)
            XCTAssertEqual(level.rawValue, c.level)
        }
    }
}

final class ConfirmationTests: XCTestCase {
    struct File: Decodable {
        struct Expect: Decodable {
            let state: String
            let done: Int
            let progress: Int
            let checks: [String: String]?
        }

        struct Event: Decodable {
            let t: Double?
            let detect: Double?
            let perch: String?
            let expect: Expect
        }

        struct Scenario: Decodable {
            let name: String
            let local: String
            let required: Int?
            let needs_repeat: Bool?
            let perch: String?
            let model: String?
            let events: [Event]
        }

        let models: [String]
        let scenarios: [Scenario]
    }

    func testScenarios() throws {
        let start = Date(timeIntervalSince1970: 1_778_396_400)
        let file = try Fixtures.load(File.self, "confirmation")
        let runs = Fixtures.perModel(file.scenarios, models: file.models) { $0.model }
        XCTAssertFalse(runs.isEmpty)
        for (model, scenario) in runs {
            let thresholds = try Fixtures.thresholds(model)
            let local = LocalLevel(rawValue: scenario.local)
            let tracker = ConfirmationTracker(thresholds: thresholds) { _, _ in local }
            var entry: PendingEntry?
            for (index, event) in scenario.events.enumerated() {
                let label = "\(model): \(scenario.name), event \(index)"
                let state: ConfirmationState
                if let confidence = event.detect {
                    let seen = Observation(
                        when: start.addingTimeInterval((event.t ?? 0) * 60),
                        source: "Promenade",
                        confidence: confidence
                    )
                    let result = tracker.observe(
                        "Species testus",
                        seen,
                        required: scenario.required ?? thresholds.requiredChecks,
                        needsRepeat: scenario.needs_repeat ?? false,
                        perch: PerchVerdict(rawValue: scenario.perch ?? "skipped:not_needed")
                    )
                    state = result.0
                    entry = result.1
                } else {
                    var current = try XCTUnwrap(entry, label)
                    let verdict = try XCTUnwrap(event.perch, label)
                    state = tracker.recordPerch(PerchVerdict(rawValue: verdict), on: &current)
                    entry = current
                }
                let settled = try XCTUnwrap(entry, label)
                XCTAssertEqual(state.rawValue, event.expect.state, label)
                XCTAssertEqual(tracker.doneCount(settled), event.expect.done, label)
                XCTAssertEqual(tracker.progress(settled, confirmed: state == .confirmed), event.expect.progress, label)
                if let checks = event.expect.checks {
                    let states = tracker.states(settled)
                    let actual = Dictionary(uniqueKeysWithValues: states.map { ($0.key.rawValue, $0.value.rawValue) })
                    XCTAssertEqual(actual, checks, label)
                }
            }
        }
    }

    func testAnExpiredEntryIsWithdrawnAndNotRevivedByPerch() {
        let start = Date(timeIntervalSince1970: 0)
        let tracker = ConfirmationTracker { _, _ in .rare }
        var entry = tracker.observe("Upupa epops", Observation(when: start, source: "Promenade", confidence: 0.6)).1
        let withdrawn = tracker.expire(now: start.addingTimeInterval(16 * 60))
        XCTAssertEqual(withdrawn.map(\.scientific), ["Upupa epops"])
        XCTAssertEqual(tracker.recordPerch(.agree, on: &entry), .provisional)
        XCTAssertTrue(tracker.pending.isEmpty)
    }
}
