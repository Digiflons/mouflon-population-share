import MouflonCore
import SwiftUI

/// Sprint 0 shell (MOUL-63): the app opens on the walk journal. Listening, the
/// models, maps and sync come in later sprints, once the architecture is approved.
@main
struct MouflonCompanionApp: App {
    var body: some Scene {
        WindowGroup {
            JournalView()
        }
    }
}
