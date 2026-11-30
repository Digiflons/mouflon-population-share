import Foundation

/// BirdNET's 48-week calendar: four "weeks" per month.
public enum BirdNETCalendar {
    public static let weeks = 48

    public static func week(month: Int, day: Int) -> Int {
        (month - 1) * 4 + min(4, (day + 6) / 7)
    }

    public static func week(of date: Date, in calendar: Calendar = .current) -> Int {
        let parts = calendar.dateComponents([.month, .day], from: date)
        return week(month: parts.month ?? 1, day: parts.day ?? 1)
    }
}
