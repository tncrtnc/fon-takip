import SwiftUI

struct NakitView: View {
    @EnvironmentObject private var store: PanelStore

    private var fonlar: [Fon] { store.ozet?.fonlar ?? [] }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 22) {
                    if let hata = store.hata {
                        Text(hata).font(.footnote).foregroundStyle(.red)
                    }
                    nakitBlok
                    PortfoyBuyuklukTabloView(fonlar: fonlar)
                }
                .padding(.horizontal, 16)
                .padding(.bottom, 28)
            }
            .camArkaPlan()
            .navigationTitle("Nakit")
            .navigationBarTitleDisplayMode(.large)
            .refreshable { await store.yukle() }
        }
    }

    @ViewBuilder
    private var nakitBlok: some View {
        BolumBaslik(
            baslik: "Günlük nakit ve yatırımcı",
            alt: "Çubuk, izlenen fonların günlük net girişine göre orantılı. Ortadan: sağa giriş, sola çıkış."
        )
        let tavan = max(fonlar.map { abs($0.girenPara ?? 0) }.max() ?? 1, 1)
        CamKutu(spacing: 0) {
            VStack(spacing: 0) {
                ForEach(Array(fonlar.enumerated()), id: \.element.id) { i, f in
                    nakitSatir(f, tavan: tavan)
                    if i < fonlar.count - 1 {
                        Divider().opacity(0.28)
                    }
                }
            }
            .padding(.horizontal, 14)
            .padding(.vertical, 6)
            .camKart(radius: 22)
        }
    }

    private func nakitSatir(_ f: Fon, tavan: Double) -> some View {
        let nakit = f.girenPara ?? 0
        let pay = nakitPayi(nakit, buyukluk: f.buyukluk)
        return HStack(spacing: 10) {
            VStack(alignment: .leading, spacing: 2) {
                Text(f.kod)
                    .font(.subheadline.weight(.semibold))
                Text(Fmt.kisa(f.buyukluk))
                    .font(.caption2.monospacedDigit())
                    .foregroundStyle(.secondary)
            }
            .frame(width: 52, alignment: .leading)
            NakitCubuk(nakit: nakit, tavan: tavan)
                .frame(height: 18)
            VStack(alignment: .trailing, spacing: 1) {
                Text(Fmt.kisaIsaretli(f.girenPara))
                    .font(.subheadline.weight(.semibold).monospacedDigit())
                    .foregroundStyle(deltaColor(f.girenPara))
                Text(pay ?? "nakit")
                    .font(.caption2.monospacedDigit())
                    .foregroundStyle(.tertiary)
            }
            .frame(width: 78, alignment: .trailing)
            VStack(alignment: .trailing, spacing: 1) {
                Text(kisiIsaret(f.kisiDelta))
                    .font(.subheadline.weight(.semibold).monospacedDigit())
                    .foregroundStyle(deltaColor(f.kisiDelta.map(Double.init)))
                Text(Fmt.kisi(f.kisi))
                    .font(.caption2)
                    .foregroundStyle(.tertiary)
            }
            .frame(width: 64, alignment: .trailing)
        }
        .padding(.vertical, 10)
    }

    private func nakitPayi(_ nakit: Double, buyukluk: Double?) -> String? {
        guard let buyukluk, buyukluk > 0, nakit != 0 else { return nil }
        let p = nakit / buyukluk * 100
        return Fmt.pct(p, digits: abs(p) < 1 ? 2 : 1)
    }

    private func kisiIsaret(_ d: Int?) -> String {
        guard let d else { return "—" }
        if d > 0 { return "+\(Fmt.kisi(d))" }
        return Fmt.kisi(d)
    }
}

/// Ortadan iki yön: giriş sağa (yeşil), çıkış sola (kırmızı).
/// Uzunluk = |nakit| / izlenen fonlardaki en büyük |nakit| (doğrusal kıyas).
private struct NakitCubuk: View {
    let nakit: Double
    let tavan: Double

    var body: some View {
        GeometryReader { g in
            let h = g.size.height
            let orta = g.size.width / 2
            let oran = CGFloat(tavan > 0 ? min(1, abs(nakit) / tavan) : 0)
            let cubuk = nakit == 0 || oran <= 0
                ? 0
                : max(oran < 0.04 ? 2 : 3, (orta - 2) * oran)
            ZStack {
                Capsule().fill(.fill.tertiary)
                Rectangle()
                    .fill(Color.primary.opacity(0.22))
                    .frame(width: 1.5, height: h)
                if nakit > 0 {
                    Capsule()
                        .fill(Color.green)
                        .frame(width: cubuk, height: h - 4)
                        .offset(x: cubuk / 2)
                } else if nakit < 0 {
                    Capsule()
                        .fill(Color.red)
                        .frame(width: cubuk, height: h - 4)
                        .offset(x: -cubuk / 2)
                }
            }
        }
        .accessibilityLabel(nakit >= 0 ? "Giriş" : "Çıkış")
    }
}

/// Sol sütun sabit kalır, sayısal sütunlar yatay kayar.
private enum Tablo {
    static let kodGenislik: CGFloat = 92
    static let baslikYukseklik: CGFloat = 30
    static let satirYukseklik: CGFloat = 46

    static func zebra(_ i: Int) -> Color {
        i.isMultiple(of: 2) ? .clear : Color.primary.opacity(0.04)
    }

    static let toplamZemin = Color.primary.opacity(0.07)
}

private struct FonEtiket: View {
    let fon: Fon

    var body: some View {
        VStack(alignment: .leading, spacing: 1) {
            Text(fon.kod).font(.caption.weight(.semibold))
            if let ad = fon.ad, !ad.isEmpty {
                Text(ad)
                    .font(.caption2)
                    .foregroundStyle(.secondary)
                    .lineLimit(1)
            }
        }
        .padding(.trailing, 6)
    }
}

struct OrtakHisselerView: View {
    let satirlar: [OrtusmeSatir]
    let fonlar: [Fon]

    private let likitKodlar: Set<String> = ["TP2", "PRY", "PNU"]
    private let tabanTicker: CGFloat = 32
    private let tabanHucre: CGFloat = 23
    private let baslikYukseklik: CGFloat = 16
    private let satirYukseklik: CGFloat = 23
    private let yanBosluk: CGFloat = 15

    private struct Olcu {
        var ticker: CGFloat
        var hucre: CGFloat
        var yazi: CGFloat
        var yaziKucuk: CGFloat
    }

    private var hisseFonlar: [Fon] {
        fonlar.filter { $0.hisseAnlamli && !likitKodlar.contains($0.kod.uppercased()) }
    }

    private var fonKodlari: [String] {
        hisseFonlar.map(\.kod)
    }

    private var fonTepe: [String: Set<String>] {
        var out: [String: Set<String>] = [:]
        for f in hisseFonlar {
            let poz = f.pozisyonlar ?? []
            guard let m = poz.compactMap(\.agirlik).max(), m > 0 else { continue }
            out[f.kod] = Set(poz.filter { ($0.agirlik ?? 0) == m }.map(\.ticker))
        }
        return out
    }

    private var tabloYukseklik: CGFloat {
        8 + baslikYukseklik + satirYukseklik * CGFloat(satirlar.count)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            BolumBaslik(
                baslik: "Ortak hisseler",
                alt: "KAP ağırlığı (%). — yok. Mavi: satır max. Yeşil: fonun en ağır hissesi."
            )
            if satirlar.isEmpty {
                Text("İki fonda birden görünen hisse yok.")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.horizontal, 16)
                    .padding(.vertical, 14)
                    .camKart(radius: 22)
            } else {
                GeometryReader { g in
                    let o = olcu(genislik: g.size.width)
                    HStack(spacing: 0) {
                        sabitSutun(o)
                        Divider()
                        kayanSutunlar(o)
                    }
                }
                .frame(height: tabloYukseklik)
                .camKart(radius: 16)
            }
        }
    }

    private func olcu(genislik: CGFloat) -> Olcu {
        let n = CGFloat(max(fonKodlari.count, 1))
        let ic = max(genislik - yanBosluk, 1)
        let unit = ic / (tabanTicker + tabanHucre * n)
        let hucre = tabanHucre * unit
        let yazi = min(12, max(9, 9 * (unit + 1) / 2))
        return Olcu(
            ticker: tabanTicker * unit,
            hucre: hucre,
            yazi: yazi,
            yaziKucuk: max(8, yazi - 1)
        )
    }

    private func sabitSutun(_ o: Olcu) -> some View {
        VStack(spacing: 0) {
            Text("Hisse")
                .font(.system(size: o.yaziKucuk, weight: .semibold))
                .foregroundStyle(.secondary)
                .frame(width: o.ticker, height: baslikYukseklik, alignment: .leading)
            ForEach(Array(satirlar.enumerated()), id: \.element.id) { i, s in
                Text(s.ticker)
                    .font(.system(size: o.yazi, weight: s.cekirdek == true ? .bold : .semibold))
                    .foregroundStyle(HisseRenk.renk(s.ticker))
                    .lineLimit(1)
                    .minimumScaleFactor(0.7)
                    .frame(width: o.ticker, height: satirYukseklik, alignment: .leading)
                    .background(Tablo.zebra(i))
            }
        }
        .padding(.leading, 8)
    }

    private func kayanSutunlar(_ o: Olcu) -> some View {
        VStack(spacing: 0) {
            HStack(spacing: 0) {
                ForEach(fonKodlari, id: \.self) { kod in
                    Text(kod)
                        .font(.system(size: o.yaziKucuk, weight: .semibold))
                        .lineLimit(1)
                        .minimumScaleFactor(0.6)
                        .frame(width: o.hucre)
                }
            }
            .foregroundStyle(.secondary)
            .frame(height: baslikYukseklik)

            ForEach(Array(satirlar.enumerated()), id: \.element.id) { i, s in
                satirHucreleri(s, o: o)
                    .frame(height: satirYukseklik)
                    .background(Tablo.zebra(i))
            }
        }
        .padding(.horizontal, 6)
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func satirHucreleri(_ s: OrtusmeSatir, o: Olcu) -> some View {
        let agirliklar = fonAgirlikHaritasi(s)
        let satirMax = fonKodlari.compactMap { agirliklar[$0] }.max()
        return HStack(spacing: 0) {
            ForEach(fonKodlari, id: \.self) { kod in
                hucre(kod: kod, agirlik: agirliklar[kod], satirMax: satirMax, ticker: s.ticker, o: o)
            }
        }
    }

    private func fonAgirlikHaritasi(_ s: OrtusmeSatir) -> [String: Double] {
        Dictionary(uniqueKeysWithValues: (s.fonlar ?? []).map { ($0.fon, $0.agirlik ?? 0) })
    }

    private func hucre(kod: String, agirlik: Double?, satirMax: Double?, ticker: String, o: Olcu) -> some View {
        let satirTepe = agirlik != nil && satirMax != nil && agirlik == satirMax
        let fonTepeMi = (fonTepe[kod] ?? []).contains(ticker)
        let zemin: Color = {
            if satirTepe && fonTepeMi { return Color.green.opacity(0.28) }
            if fonTepeMi { return Color.green.opacity(0.18) }
            if satirTepe { return Color.blue.opacity(0.12) }
            return .clear
        }()
        let renk: Color = {
            if satirTepe && fonTepeMi { return Color(red: 0.12, green: 0.48, blue: 0.20) }
            if fonTepeMi { return Color(red: 0.12, green: 0.48, blue: 0.20) }
            if satirTepe { return .blue }
            return .primary
        }()
        return Group {
            if let agirlik {
                Text(String(format: "%.1f", agirlik))
                    .font(.system(size: o.yazi, weight: satirTepe || fonTepeMi ? .bold : .medium).monospacedDigit())
                    .foregroundStyle(renk)
                    .lineLimit(1)
                    .minimumScaleFactor(0.6)
            } else {
                Text("—")
                    .font(.system(size: o.yaziKucuk, weight: .semibold))
                    .foregroundStyle(.tertiary)
            }
        }
        .frame(width: o.hucre)
        .frame(maxHeight: .infinity)
        .background(zemin)
    }
}

struct FonKarsilastirmaView: View {
    let fonlar: [Fon]
    var tefasTarih: String?

    private let getiriGenislik: CGFloat = 72
    private let buyuklukGenislik: CGFloat = 78

    private let sutunlar: [(ad: String, alan: KeyPath<Fon, Double?>)] = [
        ("TEFAS", \.gunluk),
        ("1 hafta", \.haftalik),
        ("1 ay", \.aylik),
        ("3 ay", \.ucAylik),
        ("6 ay", \.altiAylik),
        ("Yılbaşı", \.ytd),
        ("1 yıl", \.yillik),
    ]

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            BolumBaslik(baslik: "Fon karşılaştırması", alt: meta)
            HStack(spacing: 0) {
                sabitSutun
                Divider()
                ScrollView(.horizontal, showsIndicators: false) {
                    kayanSutunlar
                }
            }
            .padding(.vertical, 8)
            .camKart(radius: 22)
        }
    }

    private var sabitSutun: some View {
        VStack(spacing: 0) {
            Text("Fon")
                .font(.caption2.weight(.semibold))
                .foregroundStyle(.secondary)
                .frame(width: Tablo.kodGenislik, height: Tablo.baslikYukseklik, alignment: .leading)
            ForEach(Array(fonlar.enumerated()), id: \.element.id) { i, f in
                FonEtiket(fon: f)
                    .frame(width: Tablo.kodGenislik, height: Tablo.satirYukseklik, alignment: .leading)
                    .background(Tablo.zebra(i))
            }
            VStack(alignment: .leading, spacing: 1) {
                Text("Toplam").font(.caption.weight(.semibold))
                Text("eşit ağırlık").font(.caption2).foregroundStyle(.tertiary)
            }
            .frame(width: Tablo.kodGenislik, height: Tablo.satirYukseklik, alignment: .leading)
            .background(Tablo.toplamZemin)
        }
        .padding(.leading, 14)
    }

    private var kayanSutunlar: some View {
        // ForEach gövdesinden erişilirse hücre sayısı kadar yeniden hesaplanırlar.
        let tepe = tepeler
        let enBuyuk = fonlar.compactMap(\.buyukluk).max()
        return VStack(spacing: 0) {
            HStack(spacing: 0) {
                Text("Büyüklük").frame(width: buyuklukGenislik, alignment: .trailing)
                ForEach(sutunlar, id: \.ad) { s in
                    Text(s.ad).frame(width: getiriGenislik)
                }
            }
            .font(.caption2.weight(.semibold))
            .foregroundStyle(.secondary)
            .frame(height: Tablo.baslikYukseklik)

            ForEach(Array(fonlar.enumerated()), id: \.element.id) { i, f in
                HStack(spacing: 0) {
                    Text(Fmt.kisa(f.buyukluk))
                        .font(.caption.weight(tepeMi(f.buyukluk, enBuyuk) ? .bold : .medium).monospacedDigit())
                        .foregroundStyle(tepeMi(f.buyukluk, enBuyuk) ? Color.blue : .primary)
                        .frame(width: buyuklukGenislik, alignment: .trailing)
                    ForEach(sutunlar, id: \.ad) { s in
                        GetiriPil(
                            deger: f[keyPath: s.alan],
                            tepe: tepeMi(f[keyPath: s.alan], tepe[s.alan])
                        )
                        .frame(width: getiriGenislik)
                    }
                }
                .frame(height: Tablo.satirYukseklik)
                .background(Tablo.zebra(i))
            }

            HStack(spacing: 0) {
                Text(Fmt.kisa(buyukToplam))
                    .font(.caption.weight(.semibold).monospacedDigit())
                    .frame(width: buyuklukGenislik, alignment: .trailing)
                ForEach(sutunlar, id: \.ad) { s in
                    GetiriPil(deger: esit(fonlar, s.alan)).frame(width: getiriGenislik)
                }
            }
            .frame(height: Tablo.satirYukseklik)
            .background(Tablo.toplamZemin)
        }
        .padding(.horizontal, 12)
    }

    private var meta: String {
        "\(fonlar.count) fon · TEFAS resmi \(Fmt.gun(tefasTarih)) · bugün net giriş \(Fmt.kisaIsaretli(girenToplam))"
    }

    private var girenToplam: Double {
        fonlar.reduce(0) { $0 + ($1.girenPara ?? 0) }
    }

    private var buyukToplam: Double {
        fonlar.reduce(0) { $0 + ($1.buyukluk ?? 0) }
    }

    private var tepeler: [KeyPath<Fon, Double?>: Double] {
        var d: [KeyPath<Fon, Double?>: Double] = [:]
        for s in sutunlar {
            if let m = fonlar.compactMap({ $0[keyPath: s.alan] }).max() {
                d[s.alan] = m
            }
        }
        return d
    }
}

struct PortfoyBuyuklukTabloView: View {
    let fonlar: [Fon]

    private let hucreGenislik: CGFloat = 84

    private static let sutunlar: [(ad: String, nokta: (Fon) -> Nokta?, delta: (Fon) -> Double?)] =
        [
            ("Şimdi", { $0.buyuklukGecmis?.son ?? Nokta(t: $0.tarih, v: $0.buyukluk) }, { _ in nil }),
            ("Dün", { $0.buyuklukGecmis?.dun }, { $0.buyuklukGecmis?.deltaDun }),
            ("1 hafta", { $0.buyuklukGecmis?.hafta }, { $0.buyuklukGecmis?.deltaHafta }),
            ("1 ay", { $0.buyuklukGecmis?.ay }, { $0.buyuklukGecmis?.deltaAy }),
            ("6 ay", { $0.buyuklukGecmis?.altiAy }, { $0.buyuklukGecmis?.deltaAltiAy }),
            ("1 yıl", { $0.buyuklukGecmis?.yil }, { $0.buyuklukGecmis?.deltaYil }),
        ]

    private var sutunlar: [(ad: String, nokta: (Fon) -> Nokta?, delta: (Fon) -> Double?)] {
        Self.sutunlar
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            BolumBaslik(
                baslik: "Portföy büyüklüğü",
                alt: "TEFAS portföy büyüklüğü. Dün = önceki işlem günü. Yüzde, o güne göre değişim."
            )
            HStack(spacing: 0) {
                sabitSutun
                Divider()
                ScrollView(.horizontal, showsIndicators: false) {
                    kayanSutunlar
                }
            }
            .padding(.vertical, 8)
            .camKart(radius: 22)
        }
    }

    private var sabitSutun: some View {
        VStack(spacing: 0) {
            Text("Fon")
                .font(.caption2.weight(.semibold))
                .foregroundStyle(.secondary)
                .frame(width: Tablo.kodGenislik, height: Tablo.baslikYukseklik, alignment: .leading)
            ForEach(Array(fonlar.enumerated()), id: \.element.id) { i, f in
                FonEtiket(fon: f)
                    .frame(width: Tablo.kodGenislik, height: Tablo.satirYukseklik, alignment: .leading)
                    .background(Tablo.zebra(i))
            }
            Text("Toplam")
                .font(.caption.weight(.semibold))
                .frame(width: Tablo.kodGenislik, height: Tablo.satirYukseklik, alignment: .leading)
                .background(Tablo.toplamZemin)
        }
        .padding(.leading, 14)
    }

    private var kayanSutunlar: some View {
        VStack(spacing: 0) {
            HStack(spacing: 0) {
                ForEach(sutunlar, id: \.ad) { s in
                    Text(s.ad).frame(width: hucreGenislik, alignment: .trailing)
                }
            }
            .font(.caption2.weight(.semibold))
            .foregroundStyle(.secondary)
            .frame(height: Tablo.baslikYukseklik)

            ForEach(Array(fonlar.enumerated()), id: \.element.id) { i, f in
                HStack(spacing: 0) {
                    ForEach(sutunlar, id: \.ad) { s in
                        hucre(s.nokta(f), s.delta(f))
                    }
                }
                .frame(height: Tablo.satirYukseklik)
                .background(Tablo.zebra(i))
            }

            HStack(spacing: 0) {
                ForEach(sutunlar, id: \.ad) { s in
                    Text(Fmt.kisa(toplam(s.nokta)))
                        .font(.caption.weight(.semibold).monospacedDigit())
                        .frame(width: hucreGenislik, alignment: .trailing)
                }
            }
            .frame(height: Tablo.satirYukseklik)
            .background(Tablo.toplamZemin)
        }
        .padding(.horizontal, 12)
    }

    private func hucre(_ n: Nokta?, _ delta: Double?) -> some View {
        VStack(alignment: .trailing, spacing: 2) {
            Text(Fmt.kisa(n?.v))
                .font(.caption.weight(.medium).monospacedDigit())
            if delta != nil {
                Text(Fmt.pct(delta))
                    .font(.caption2.weight(.medium).monospacedDigit())
                    .foregroundStyle(deltaColor(delta))
            }
        }
        .frame(width: hucreGenislik, alignment: .trailing)
    }

    private func toplam(_ nokta: (Fon) -> Nokta?) -> Double? {
        let xs = fonlar.compactMap { nokta($0)?.v }
        return xs.isEmpty ? nil : xs.reduce(0, +)
    }
}

private func tepeMi(_ v: Double?, _ max: Double?) -> Bool {
    guard let v, let max else { return false }
    return v == max
}

private func esit(_ fonlar: [Fon], _ key: KeyPath<Fon, Double?>) -> Double? {
    let xs = fonlar.compactMap { $0[keyPath: key] }
    guard !xs.isEmpty else { return nil }
    return xs.reduce(0, +) / Double(xs.count)
}
