import Foundation

/// Every string shown to the user, looked up in `Localizable.xcstrings` (String
/// Catalog): French by default, English available (owner's decision 2026-11-28).
/// Never write user-facing text inline; add a key here and in the catalog, with both
/// languages (a test checks it). Bird names come from the model's label file in the
/// same language, not from here.
enum Texts {
    static var journalTitle: String { String(localized: "journal.title", defaultValue: "Carnet de promenades") }
    static var emptyJournal: String { String(localized: "journal.empty", defaultValue: "Aucune promenade pour l'instant.") }
    static var newForMe: String { String(localized: "badge.new_for_me", defaultValue: "Nouveau pour moi") }
    static var newForGarden: String { String(localized: "badge.new_for_garden", defaultValue: "Nouveau pour le jardin") }
    static var seasonNew: String { String(localized: "journal.season_new", defaultValue: "Nouveautés de la saison") }
    static var startWalk: String { String(localized: "walk.start", defaultValue: "Commencer la promenade") }
    static var finishWalk: String { String(localized: "walk.finish", defaultValue: "Terminer") }
    static var gardenSetting: String { String(localized: "settings.garden", defaultValue: "Mon jardin") }

    static func rulesRequired(_ checks: Int) -> String {
        String(
            format: String(
                localized: "rules.required",
                defaultValue: "Règles de confirmation partagées avec le jardin : %lld vérifications sur 4"
            ),
            checks
        )
    }
}
