import Foundation
import XCTest
@testable import MouflonCore

/// Mirrors the Pi's "no audio is kept" tests (the bird log's allowed columns):
/// a journal entry holds text and numbers only, never sound.
final class NoAudioTests: XCTestCase {
    let sample = Sighting(
        scientific: "Turdus merula",
        time: Date(timeIntervalSince1970: 1_778_396_400),
        confidence: 0.82,
        state: "confirmed",
        model: AcousticModel.companion.rawValue
    )

    func testASightingHasOnlyTheAllowedFields() {
        let names = Set(Mirror(reflecting: sample).children.compactMap(\.label))
        XCTAssertEqual(names, Sighting.allowedFields)
    }

    func testNoFieldCanHoldSound() {
        for child in Mirror(reflecting: sample).children {
            let label = child.label ?? "?"
            XCTAssertFalse(child.value is Data, label)
            XCTAssertFalse(child.value is [Float], label)
            XCTAssertFalse(child.value is [Double], label)
            XCTAssertFalse(child.value is [Int16], label)
            XCTAssertFalse(child.value is URL, label)
        }
    }

    func testTheEncodedEntryHasOnlyTheAllowedKeys() throws {
        let data = try JSONEncoder().encode(sample)
        let object = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
        XCTAssertEqual(Set(object.keys), Sighting.allowedFields)
        let text = String(decoding: data, as: UTF8.self).lowercased()
        for word in ["audio", "clip", "sample", "wav", "m4a", "caf"] {
            XCTAssertFalse(text.contains(word), word)
        }
    }
}
