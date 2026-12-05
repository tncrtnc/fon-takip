import Foundation
import SwiftUI

enum Fmt {
    /// Locale kurulumu ICU'ya iniyor; tabloda hücre başına yeniden üretmek pahalı.
    static let tr = Locale(identifier: "tr_TR")

    static func pct(_ v: Double?, digits: Int = 2) -> String {
        guard let v else { return "—" }
        let s = v.formatted(.number.precision(.fractionLength(digits)).locale(tr))
        if v > 0 { return "%+\(s)" }
        return "%\(s)"
    }

    static func ucret(_ v: Double?) -> String {
        guard let v else { return "—" }
        return "%" + v.formatted(.number.precision(.fractionLength(2)).locale(tr))
    }

    static func yuzdeSade(_ v: Double, digits: Int = 1) -> String {
        "%" + v.formatted(.number.precision(.fractionLength(digits)).locale(tr))
    }

    static func pp(_ v: Double?, digits: Int = 2) -> String {
        guard let v else { return "—" }
        let s = v.formatted(.number.precision(.fractionLength(digits)).locale(tr))
        if v > 0 { return "+\(s)" }
        return s
    }

    static func buyuk(_ n: Double?) -> String {
        guard let n, n != 0, !n.isNaN else { return "—" }
        let abs = Swift.abs(n)
        let loc = tr
        if abs >= 1e9 {
            let v = (abs / 1e9).formatted(.number.precision(.fractionLength(1)).locale(loc))
            return "\(v) milyar ₺"
        }
        if abs >= 1e6 {
            let v = (abs / 1e6).formatted(.number.precision(.fractionLength(0)).locale(loc))
            return "\(v) milyon ₺"
        }
        return abs.formatted(.number.locale(loc)) + " ₺"
    }

    static func kisa(_ n: Double?) -> String {
        guard let n, n != 0, !n.isNaN else { return "—" }
        let abs = Swift.abs(n)
        let loc = tr
        let isaret = n < 0 ? "−" : ""
        if abs >= 1e9 {
            let v = (abs / 1e9).formatted(.number.precision(.fractionLength(1)).locale(loc))
            return "\(isaret)\(v) mr"
        }
        if abs >= 1e6 {
            let v = (abs / 1e6).formatted(.number.precision(.fractionLength(0)).locale(loc))
            return "\(isaret)\(v) mn"
        }
        return isaret + abs.formatted(.number.locale(loc))
    }

    static func kisaIsaretli(_ n: Double?) -> String {
        guard let n, !n.isNaN else { return "—" }
        let s = kisa(n)
        if n > 0 { return "+\(s)" }
        return s
    }

    static func kisi(_ n: Int?) -> String {
        guard let n else { return "—" }
        return n.formatted(.number.locale(tr))
    }

    static func gun(_ iso: String?) -> String {
        guard let iso, iso.count >= 10 else { return "—" }
        let p = iso.prefix(10).split(separator: "-")
        guard p.count == 3 else { return iso }
        return "\(p[2]).\(p[1])"
    }

    static func fiyat(_ v: Double?, basamak: Int?) -> String {
        guard let v else { return "—" }
        let d = basamak ?? 2
        return v.formatted(.number.precision(.fractionLength(d)).locale(tr))
    }
}

extension Double {
    var isUp: Bool { self > 0 }
    var isDown: Bool { self < 0 }
}

func deltaColor(_ v: Double?) -> Color {
    guard let v else { return .secondary }
    if v > 0 { return Color.green }
    if v < 0 { return Color.red }
    return .secondary
}
