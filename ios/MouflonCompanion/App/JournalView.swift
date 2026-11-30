import MouflonCore
import SwiftUI

struct JournalView: View {
    var body: some View {
        NavigationStack {
            ZStack {
                Theme.paper.ignoresSafeArea()
                VStack(spacing: 16) {
                    Text(Texts.journalTitle)
                        .font(Theme.script(40))
                        .foregroundStyle(Theme.ink)
                    Text(Texts.emptyJournal)
                        .font(Theme.body(18))
                        .foregroundStyle(Theme.faded)
                    Text(Texts.rulesRequired(Thresholds.standard.requiredChecks))
                        .font(Theme.body(14))
                        .foregroundStyle(Theme.faded)
                }
                .padding()
            }
        }
    }
}

#Preview {
    JournalView()
}
