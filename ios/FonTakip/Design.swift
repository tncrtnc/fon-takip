import Charts
import SwiftUI
import Combine

@MainActor
final class GorunumAyar: ObservableObject {
    enum Tema: String, CaseIterable, Identifiable {
        case sistem, acik, koyu
        var id: String { rawValue }
        var baslik: String {
            switch self {
            case .sistem: "Sistem"
            case .acik: "Açık"
            case .koyu: "Koyu"
            }
        }
        var scheme: ColorScheme? {
            switch self {
            case .sistem: nil
            case .acik: .light
            case .koyu: .dark
            }
        }
    }

    private static let temaKey = "fonTakip.tema"
    private static let yaziKey = "fonTakip.yazi"
    static let yaziAdlari = ["Küçük", "Orta", "Normal", "Büyük", "Çok büyük"]
    private static let yaziBoyutlari: [DynamicTypeSize] = [.small, .medium, .large, .xLarge, .xxLarge]

    @Published var tema: Tema {
        didSet { UserDefaults.standard.set(tema.rawValue, forKey: Self.temaKey) }
    }
    @Published var yaziIndeks: Int {
        didSet { UserDefaults.standard.set(yaziIndeks, forKey: Self.yaziKey) }
    }

    var yaziBoyutu: DynamicTypeSize {
        Self.yaziBoyutlari[min(max(yaziIndeks, 0), Self.yaziBoyutlari.count - 1)]
    }

    var yaziAd: String {
        Self.yaziAdlari[min(max(yaziIndeks, 0), Self.yaziAdlari.count - 1)]
    }

    var kucultebilir: Bool { yaziIndeks > 0 }
    var buyutebilir: Bool { yaziIndeks < Self.yaziBoyutlari.count - 1 }

    init() {
        let t = UserDefaults.standard.string(forKey: Self.temaKey) ?? Tema.sistem.rawValue
        tema = Tema(rawValue: t) ?? .sistem
        let i = UserDefaults.standard.object(forKey: Self.yaziKey) as? Int ?? 2
        yaziIndeks = min(max(i, 0), Self.yaziBoyutlari.count - 1)
    }

    func kucult() {
        if kucultebilir { yaziIndeks -= 1 }
    }

    func buyut() {
        if buyutebilir { yaziIndeks += 1 }
    }
}

struct EkranArkaPlan: View {
    @Environment(\.colorScheme) private var scheme

    var body: some View {
        ZStack {
            Color(uiColor: .systemGroupedBackground)
            if #available(iOS 18.0, *) {
                MeshGradient(
                    width: 3,
                    height: 3,
                    points: [
                        .init(0.0, 0.0), .init(0.5, 0.0), .init(1.0, 0.0),
                        .init(0.0, 0.55), .init(0.48, 0.42), .init(1.0, 0.5),
                        .init(0.0, 1.0), .init(0.5, 1.0), .init(1.0, 1.0),
                    ],
                    colors: scheme == .dark ? Self.koyu : Self.acik
                )
                .opacity(scheme == .dark ? 0.55 : 0.9)
            } else {
                LinearGradient(
                    colors: [
                        Color.blue.opacity(0.12),
                        Color.mint.opacity(0.08),
                        Color(uiColor: .systemGroupedBackground),
                    ],
                    startPoint: .topLeading,
                    endPoint: .bottomTrailing
                )
            }
        }
        .ignoresSafeArea()
    }

    private static let acik: [Color] = [
        Color(red: 0.93, green: 0.96, blue: 1.00),
        Color(red: 0.86, green: 0.93, blue: 1.00),
        Color(red: 0.90, green: 0.97, blue: 0.96),
        Color(red: 0.88, green: 0.92, blue: 0.99),
        Color(red: 0.96, green: 0.97, blue: 1.00),
        Color(red: 0.84, green: 0.95, blue: 0.93),
        Color(red: 0.95, green: 0.95, blue: 0.98),
        Color(red: 0.91, green: 0.94, blue: 1.00),
        Color(red: 0.94, green: 0.98, blue: 0.97),
    ]

    private static let koyu: [Color] = [
        Color(red: 0.07, green: 0.10, blue: 0.18),
        Color(red: 0.08, green: 0.16, blue: 0.28),
        Color(red: 0.06, green: 0.18, blue: 0.20),
        Color(red: 0.10, green: 0.12, blue: 0.22),
        Color(red: 0.05, green: 0.07, blue: 0.12),
        Color(red: 0.05, green: 0.16, blue: 0.18),
        Color(red: 0.04, green: 0.05, blue: 0.08),
        Color(red: 0.08, green: 0.11, blue: 0.20),
        Color(red: 0.04, green: 0.10, blue: 0.12),
    ]
}

struct BolumBaslik: View {
    let baslik: String
    var alt: String?

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(baslik)
                .font(.title2.weight(.bold))
                .foregroundStyle(.primary)
            if let alt, !alt.isEmpty {
                Text(alt)
                    .font(.footnote)
                    .foregroundStyle(.secondary)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.top, 6)
    }
}

struct CamRozet: View {
    let metin: String
    let renk: Color

    var body: some View {
        Text(metin)
            .font(.caption.weight(.semibold))
            .padding(.horizontal, 10)
            .padding(.vertical, 5)
            .foregroundStyle(renk)
            .background(renk.opacity(0.14), in: Capsule())
    }
}

struct GetiriPil: View {
    let deger: Double?
    var basamak: Int = 2
    var tepe = false

    var body: some View {
        Text(Fmt.pct(deger, digits: basamak))
            .font(.caption2.weight(tepe ? .bold : .semibold).monospacedDigit())
            .foregroundStyle(tepe ? Color.blue : deltaColor(deger))
            .padding(.horizontal, 7)
            .padding(.vertical, 5)
            .frame(minWidth: 62)
            .background(
                (tepe ? Color.blue : deltaColor(deger)).opacity(tepe || deger != nil ? 0.14 : 0.06),
                in: Capsule()
            )
    }
}

struct MiniGrafik: View {
    private let noktalar: [Double]
    private let renk: Color
    private let alt: Double
    private let ust: Double
    private let yukseklik: CGFloat

    /// Tüm hesap kuruluşta yapılır: Chart'ın veri kapanışı her nokta için çalıştığından,
    /// içeride hesaplanan her şey nokta sayısı kadar tekrar ediyordu.
    init(veri: [Double], yukseklik: CGFloat = 46) {
        let son = Array(veri.suffix(90))
        noktalar = son
        self.yukseklik = yukseklik

        if let ilk = son.first, let sonuncu = son.last {
            renk = sonuncu >= ilk ? .green : .red
        } else {
            renk = .secondary
        }

        // AreaMark tabanı varsayılan olarak sıfıra iner; ekseni veriye daraltıyoruz.
        var enAz = Double.greatestFiniteMagnitude
        var enCok = -Double.greatestFiniteMagnitude
        for d in son {
            enAz = min(enAz, d)
            enCok = max(enCok, d)
        }
        if enAz <= enCok {
            let pay = max((enCok - enAz) * 0.14, abs(enCok) * 0.004, 0.0001)
            alt = enAz - pay
            ust = enCok + pay
        } else {
            alt = 0
            ust = 1
        }
    }

    var body: some View {
        if noktalar.count > 1 {
            let dolgu = LinearGradient(
                colors: [renk.opacity(0.26), renk.opacity(0.01)],
                startPoint: .top,
                endPoint: .bottom
            )
            Chart(Array(noktalar.enumerated()), id: \.offset) { i, deger in
                AreaMark(x: .value("Gün", i), yStart: .value("Taban", alt), yEnd: .value("Fiyat", deger))
                    .foregroundStyle(dolgu)
                LineMark(x: .value("Gün", i), y: .value("Fiyat", deger))
                    .foregroundStyle(renk)
                    .lineStyle(StrokeStyle(lineWidth: 1.8, lineCap: .round))
            }
            .chartXAxis(.hidden)
            .chartYAxis(.hidden)
            .chartYScale(domain: alt...ust)
            .chartLegend(.hidden)
            .frame(height: yukseklik)
            .accessibilityHidden(true)
        }
    }
}

extension View {
    func camKart(radius: CGFloat = 28, interactive: Bool = false, tint: Color? = nil) -> some View {
        modifier(CamKartModifier(radius: radius, interactive: interactive, tint: tint))
    }

    func camCip(radius: CGFloat = 22) -> some View {
        modifier(CamKartModifier(radius: radius, interactive: true, tint: nil))
    }

    func camArkaPlan() -> some View {
        background { EkranArkaPlan() }
    }

    func camListe() -> some View {
        scrollContentBackground(.hidden)
            .camArkaPlan()
    }

    @ViewBuilder
    func camDugme(prominent: Bool = false) -> some View {
        if #available(iOS 26.0, *) {
            if prominent {
                buttonStyle(.glassProminent)
            } else {
                buttonStyle(.glass)
            }
        } else {
            self
        }
    }
}

private struct CamKartModifier: ViewModifier {
    let radius: CGFloat
    let interactive: Bool
    let tint: Color?

    func body(content: Content) -> some View {
        let shape = RoundedRectangle(cornerRadius: radius, style: .continuous)
        if #available(iOS 26.0, *) {
            content
                .glassEffect(cam, in: shape)
        } else {
            content
                .background(.ultraThinMaterial, in: shape)
        }
    }

    @available(iOS 26.0, *)
    private var cam: Glass {
        var g: Glass = interactive ? .regular.interactive() : .regular
        if let tint {
            g = g.tint(tint)
        }
        return g
    }
}

struct CamKutu<Content: View>: View {
    var spacing: CGFloat = 12
    @ViewBuilder var content: () -> Content

    var body: some View {
        if #available(iOS 26.0, *) {
            GlassEffectContainer(spacing: spacing) {
                content()
            }
        } else {
            content()
        }
    }
}

struct MinimizeTabBar: ViewModifier {
    func body(content: Content) -> some View {
        if #available(iOS 26.0, *) {
            content.tabBarMinimizeBehavior(.onScrollDown)
        } else {
            content
        }
    }
}

extension Color {
    init(hex: String) {
        let s = hex.trimmingCharacters(in: CharacterSet.alphanumerics.inverted)
        var n: UInt64 = 0
        Scanner(string: s).scanHexInt64(&n)
        self.init(
            red: Double((n >> 16) & 0xFF) / 255,
            green: Double((n >> 8) & 0xFF) / 255,
            blue: Double(n & 0xFF) / 255
        )
    }
}

enum HisseRenk {
    private static let sabit: [String: String] = [
        "OZATD": "FF375F", "DSTKF": "007AFF", "TEHOL": "FF9F0A", "PEKGY": "34C759",
        "TERA": "5856D6", "TRHOL": "AF52DE", "ANELE": "64D2FF", "IEYHO": "FFD60A",
        "ALKLC": "5AC8FA", "SELEC": "A2845E", "MANAS": "FF6482", "KARCL": "30D158",
        "BIGEN": "BF5AF2",
    ]

    static func renk(_ ticker: String) -> Color {
        let k = anahtar(ticker)
        if k.replacingOccurrences(of: "Ğ", with: "G") == "DIGER" {
            return Color(hex: "C7C7CC")
        }
        if let hex = sabit[k] { return Color(hex: hex) }
        let h = fnv(k)
        let hue = Double(h % 360) / 360
        let sat = 0.56 + Double((h >> 9) % 28) / 100
        let bri = 0.70 + Double((h >> 14) % 14) / 100
        return Color(hue: hue, saturation: sat, brightness: bri)
    }

    private static func anahtar(_ t: String) -> String {
        t.uppercased(with: Locale(identifier: "en_US_POSIX"))
            .replacingOccurrences(of: "İ", with: "I")
            .replacingOccurrences(of: "ı", with: "I")
    }

    private static func fnv(_ s: String) -> UInt32 {
        var h: UInt32 = 2_166_136_261
        for b in s.utf8 {
            h ^= UInt32(b)
            h &*= 16_777_619
        }
        return h
    }
}

enum VarlikRenk {
    private static let sabit: [String: String] = [
        "a": "FF375F", "b": "8E8E93", "c": "007AFF", "d": "5AC8FA",
        "e": "34C759", "f": "FF9F0A", "g": "5856D6", "h": "AF52DE",
        "i": "FFD60A", "j": "C7C7CC", "k": "64D2FF", "l": "30D158",
        "m": "A2845E", "n": "FF6482", "o": "BF5AF2", "p": "0A84FF",
        "r": "FF9500", "s": "66D4CF",
    ]

    static func renk(_ kod: String) -> Color {
        Color(hex: sabit[kod.lowercased()] ?? "8E8E93")
    }
}
