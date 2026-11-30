import SwiftUI

/// The garden App's vintage look: taupe paper, dark sepia ink, OFL fonts
/// (IM Fell English, Pinyon Script) bundled from app/fonts.
enum Theme {
    /// Same paper as the Pi's renderer (vintage.PAPER, RGB 214/203/186).
    static let paper = Color(red: 214 / 255, green: 203 / 255, blue: 186 / 255)
    static let ink = Color(red: 0.24, green: 0.19, blue: 0.14)
    static let faded = Color(red: 0.42, green: 0.36, blue: 0.29)

    static func title(_ size: CGFloat) -> Font { .custom("IMFellEnglish-Regular", size: size) }
    static func body(_ size: CGFloat) -> Font { .custom("IMFellEnglish-Regular", size: size) }
    static func script(_ size: CGFloat) -> Font { .custom("PinyonScript-Regular", size: size) }
}
