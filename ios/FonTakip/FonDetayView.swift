import Charts
import SwiftUI

struct FonDetayView: View {
    let fon: Fon
    @EnvironmentObject private var store: PanelStore
    @State private var donem: Donem = .ucAy

    /// Seri kuruluşta bir kez ayrıştırılır. `body` içinde ayrıştırmak,
    /// her veri noktası için tüm geçmişi yeniden çözmek anlamına geliyordu.
    private let seri: [FiyatNoktasi]

    init(fon: Fon) {
        self.fon = fon
        seri = (fon.grafik ?? []).compactMap { g in
            guard let t = g.t, let f = g.f, let d = Tarih.ayristir(t) else { return nil }
            return FiyatNoktasi(tarih: d, deger: f)
        }
    }

    enum Donem: String, CaseIterable, Identifiable {
        case birAy = "1A"
        case ucAy = "3A"
        case altiAy = "6A"
        case birYil = "1Y"
        case tumu = "Tümü"

        var id: String { rawValue }

        /// TEFAS serisi işlem günü bazlı; ayda ~22 işlem günü.
        var islemGunu: Int? {
            switch self {
            case .birAy: 22
            case .ucAy: 66
            case .altiAy: 130
            case .birYil: 260
            case .tumu: nil
            }
        }
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 22) {
                baslik
                grafikBlok
                donemKarsilastirma
                nakitBlok
                kapBlok
                if let g = fon.buyuklukGecmis {
                    buyuklukBlok(g)
                }
                if !fon.varlikDolu.isEmpty {
                    varlikBlok
                }
                if fon.hisseAnlamli, let poz = fon.pozisyonlar, !poz.isEmpty {
                    portfoyBlok(poz)
                }
            }
            .padding(.horizontal, 16)
            .padding(.bottom, 88)
        }
        .camArkaPlan()
        .navigationTitle(fon.kod)
        .navigationBarTitleDisplayMode(.inline)
    }

    // MARK: - Başlık

    private var baslik: some View {
        VStack(alignment: .leading, spacing: 10) {
            if let ad = fon.ad, !ad.isEmpty {
                Text(ad).font(.headline).foregroundStyle(.secondary)
            }
            HStack(alignment: .firstTextBaseline, spacing: 12) {
                Text(Fmt.pct(fon.gunluk))
                    .font(.largeTitle.weight(.bold).monospacedDigit())
                    .foregroundStyle(deltaColor(fon.gunluk))
                VStack(alignment: .leading, spacing: 2) {
                    Text("TEFAS \(Fmt.gun(fon.tarih))")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                    Text(Fmt.buyuk(fon.buyukluk))
                        .font(.caption.weight(.medium))
                        .foregroundStyle(.secondary)
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.top, 4)
    }

    // MARK: - Grafik

    private var grafikBlok: some View {
        // Chart'ın veri kapanışı her nokta için çalışır; hesapları dışarıda tutuyoruz.
        let veri = noktalar
        let sinir = aralik(veri)
        let getiri = donemGetirisi(veri)
        let renk = cizgiRengi(getiri)
        let dolgu = LinearGradient(
            colors: [renk.opacity(0.28), renk.opacity(0.02)],
            startPoint: .top,
            endPoint: .bottom
        )
        return VStack(alignment: .leading, spacing: 12) {
            Picker("Dönem", selection: $donem) {
                ForEach(Donem.allCases) { d in
                    Text(d.rawValue).tag(d)
                }
            }
            .pickerStyle(.segmented)

            if veri.count > 1 {
                HStack(alignment: .firstTextBaseline, spacing: 8) {
                    Text(Fmt.pct(getiri))
                        .font(.title3.weight(.bold).monospacedDigit())
                        .foregroundStyle(deltaColor(getiri))
                    Text("bu dönemde")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
                Chart(veri) { n in
                    AreaMark(
                        x: .value("Tarih", n.tarih),
                        yStart: .value("Taban", sinir.alt),
                        yEnd: .value("Fiyat", n.deger)
                    )
                    .foregroundStyle(dolgu)
                    LineMark(
                        x: .value("Tarih", n.tarih),
                        y: .value("Fiyat", n.deger)
                    )
                    .foregroundStyle(renk)
                    .lineStyle(StrokeStyle(lineWidth: 2, lineCap: .round))
                }
                .chartYScale(domain: sinir.alt...sinir.ust)
                .chartXAxis {
                    AxisMarks(values: .automatic(desiredCount: 4)) { deger in
                        AxisGridLine().foregroundStyle(.quaternary)
                        AxisValueLabel(format: .dateTime.day().month(.abbreviated))
                            .font(.caption2)
                    }
                }
                .chartYAxis {
                    AxisMarks(position: .trailing, values: .automatic(desiredCount: 4)) {
                        AxisGridLine().foregroundStyle(.quaternary)
                        AxisValueLabel().font(.caption2)
                    }
                }
                .frame(height: 220)
            } else {
                Text("Bu dönem için grafik verisi yok.")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
                    .frame(height: 120)
            }
        }
        .padding(16)
        .camKart(radius: 24)
    }

    private var noktalar: [FiyatNoktasi] {
        guard let n = donem.islemGunu, n < seri.count else { return seri }
        return Array(seri.suffix(n))
    }

    /// AreaMark tabanı varsayılan olarak sıfıra iner; ekseni veriye daraltıyoruz.
    private func aralik(_ veri: [FiyatNoktasi]) -> (alt: Double, ust: Double) {
        var enAz = Double.greatestFiniteMagnitude
        var enCok = -Double.greatestFiniteMagnitude
        for n in veri {
            enAz = min(enAz, n.deger)
            enCok = max(enCok, n.deger)
        }
        guard enAz <= enCok else { return (0, 1) }
        let pay = max((enCok - enAz) * 0.12, abs(enCok) * 0.004, 0.0001)
        return (enAz - pay, enCok + pay)
    }

    private func donemGetirisi(_ veri: [FiyatNoktasi]) -> Double? {
        guard let ilk = veri.first?.deger, let son = veri.last?.deger, ilk != 0 else { return nil }
        return (son - ilk) / ilk * 100
    }

    private func cizgiRengi(_ getiri: Double?) -> Color {
        let r = deltaColor(getiri)
        return r == .secondary ? .accentColor : r
    }

    // MARK: - Dönem karşılaştırma

    private var donemKarsilastirma: some View {
        let satirlar = donemSatirlari
        return VStack(alignment: .leading, spacing: 12) {
            Text("Dönem karşılaştırma").font(.headline)
            Text("Seçili dönem grafikte. BİST sütunu resmi endeks getirisi; alfa = fon − BİST.")
                .font(.caption)
                .foregroundStyle(.secondary)
            HStack {
                Text("Dönem")
                    .frame(maxWidth: .infinity, alignment: .leading)
                Text("Fon")
                    .frame(width: 72, alignment: .trailing)
                Text("BİST")
                    .frame(width: 72, alignment: .trailing)
                Text("Alfa")
                    .frame(width: 72, alignment: .trailing)
            }
            .font(.caption2.weight(.semibold))
            .foregroundStyle(.tertiary)
            VStack(spacing: 0) {
                ForEach(Array(satirlar.enumerated()), id: \.element.id) { i, s in
                    Button {
                        if let d = s.donem { donem = d }
                    } label: {
                        donemSatir(s)
                    }
                    .buttonStyle(.plain)
                    .disabled(s.donem == nil)
                    if i < satirlar.count - 1 {
                        Divider().opacity(0.25)
                    }
                }
            }
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .camKart(radius: 24)
    }

    private func donemSatir(_ s: DonemSatir) -> some View {
        let secili = s.donem == donem
        return HStack {
            HStack(spacing: 6) {
                Text(s.ad)
                    .font(.subheadline.weight(secili ? .semibold : .regular))
                if secili {
                    Image(systemName: "chart.xyaxis.line")
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            Text(Fmt.pct(s.fon))
                .font(.subheadline.weight(.semibold).monospacedDigit())
                .foregroundStyle(deltaColor(s.fon))
                .lineLimit(1)
                .minimumScaleFactor(0.65)
                .frame(width: 72, alignment: .trailing)
            Text(Fmt.pct(s.bist))
                .font(.subheadline.monospacedDigit())
                .foregroundStyle(s.bist == nil ? Color.secondary : deltaColor(s.bist))
                .lineLimit(1)
                .minimumScaleFactor(0.65)
                .frame(width: 72, alignment: .trailing)
            Text(s.alfa == nil ? "—" : Fmt.pct(s.alfa, digits: 1))
                .font(.subheadline.weight(.medium).monospacedDigit())
                .foregroundStyle(s.alfa == nil ? Color.secondary : deltaColor(s.alfa))
                .lineLimit(1)
                .minimumScaleFactor(0.65)
                .frame(width: 72, alignment: .trailing)
        }
        .padding(.vertical, 8)
        .padding(.horizontal, 8)
        .background(secili ? Color.accentColor.opacity(0.10) : .clear, in: RoundedRectangle(cornerRadius: 10, style: .continuous))
        .accessibilityLabel("\(s.ad), fon \(Fmt.pct(s.fon)), BİST \(Fmt.pct(s.bist))")
        .accessibilityAddTraits(secili ? .isSelected : [])
    }

    private var donemSatirlari: [DonemSatir] {
        let b = store.ozet?.karar?.benchmark
        return [
            DonemSatir(id: "gun", ad: "Gün", fon: fon.gunluk, bist: b?.gunluk, donem: nil),
            DonemSatir(id: "1h", ad: "1 hafta", fon: fon.haftalik, bist: b?.haftalik, donem: nil),
            DonemSatir(id: "1a", ad: "1 ay", fon: fon.aylik, bist: b?.aylik, donem: .birAy),
            DonemSatir(id: "3a", ad: "3 ay", fon: fon.ucAylik, bist: nil, donem: .ucAy),
            DonemSatir(id: "6a", ad: "6 ay", fon: fon.altiAylik, bist: nil, donem: .altiAy),
            DonemSatir(id: "ytd", ad: "Yılbaşı", fon: fon.ytd, bist: nil, donem: nil),
            DonemSatir(id: "1y", ad: "1 yıl", fon: fon.yillik, bist: nil, donem: .birYil),
        ]
    }

    // MARK: - Nakit

    private var nakitBlok: some View {
        let nakit = fon.girenPara ?? 0
        let tavan = max((store.ozet?.fonlar ?? []).map { abs($0.girenPara ?? 0) }.max() ?? 1, 1)
        let oran = CGFloat(min(1, abs(nakit) / tavan))
        let sira = nakitSirasi
        return VStack(alignment: .leading, spacing: 12) {
            Text("Nakit").font(.headline)
            Text("Net giriş = Δ tedavüldeki pay × son NAV. Çubuk, izlenen fonlar içindeki büyüklük.")
                .font(.caption)
                .foregroundStyle(.secondary)
            HStack(alignment: .firstTextBaseline, spacing: 10) {
                Text(Fmt.kisaIsaretli(fon.girenPara))
                    .font(.title2.weight(.bold).monospacedDigit())
                    .foregroundStyle(deltaColor(fon.girenPara))
                Text("bugün")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                Spacer()
                if let sira {
                    Text("\(sira). giriş")
                        .font(.caption.weight(.medium))
                        .foregroundStyle(.secondary)
                }
            }
            GeometryReader { g in
                ZStack(alignment: .leading) {
                    Capsule().fill(.fill.tertiary)
                    Capsule()
                        .fill(nakit >= 0 ? Color.green : Color.red)
                        .frame(width: oran <= 0 ? 0 : max(8, g.size.width * oran))
                }
            }
            .frame(height: 8)
            HStack {
                nakitKutu("Yatırımcı", Fmt.kisi(fon.kisi), kisiIsaret(fon.kisiDelta), deltaColor(fon.kisiDelta.map(Double.init)))
                nakitKutu(
                    "Portföy dün",
                    Fmt.buyuk(fon.buyuklukGecmis?.dun?.v ?? fon.buyukluk),
                    fon.buyuklukGecmis?.deltaDun.map { Fmt.pct($0) },
                    deltaColor(fon.buyuklukGecmis?.deltaDun)
                )
            }
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .camKart(radius: 24)
    }

    private func nakitKutu(_ ad: String, _ deger: String, _ alt: String?, _ renk: Color) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(ad)
                .font(.caption2)
                .foregroundStyle(.secondary)
            Text(deger)
                .font(.subheadline.weight(.semibold).monospacedDigit())
                .lineLimit(1)
                .minimumScaleFactor(0.7)
            if let alt, !alt.isEmpty {
                Text(alt)
                    .font(.caption.weight(.medium).monospacedDigit())
                    .foregroundStyle(renk)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(12)
        .background(.fill.tertiary, in: RoundedRectangle(cornerRadius: 14, style: .continuous))
    }

    private var nakitSirasi: Int? {
        let sirali = (store.ozet?.fonlar ?? []).sorted { ($0.girenPara ?? 0) > ($1.girenPara ?? 0) }
        guard let i = sirali.firstIndex(where: { $0.kod == fon.kod }) else { return nil }
        return i + 1
    }

    private func kisiIsaret(_ d: Int?) -> String? {
        guard let d else { return nil }
        if d > 0 { return "+\(Fmt.kisi(d))" }
        return Fmt.kisi(d)
    }

    // MARK: - Büyüklük

    private func buyuklukBlok(_ g: BuyuklukGecmis) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("Portföy büyüklüğü").font(.headline)
            satir("Şimdi", g.son ?? Nokta(t: fon.tarih, v: fon.buyukluk), nil)
            Divider().opacity(0.3)
            satir("Dün", g.dun, g.deltaDun)
            Divider().opacity(0.3)
            satir("1 hafta", g.hafta, g.deltaHafta)
            Divider().opacity(0.3)
            satir("1 ay", g.ay, g.deltaAy)
            Divider().opacity(0.3)
            satir("6 ay", g.altiAy, g.deltaAltiAy)
            Divider().opacity(0.3)
            satir("1 yıl", g.yil, g.deltaYil)
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .camKart(radius: 24)
    }

    private func satir(_ ad: String, _ n: Nokta?, _ delta: Double?) -> some View {
        HStack {
            Text(ad).font(.subheadline).foregroundStyle(.secondary)
            Spacer()
            Text(Fmt.buyuk(n?.v))
                .font(.subheadline.weight(.medium).monospacedDigit())
            if let delta {
                Text(Fmt.pct(delta))
                    .font(.caption.weight(.medium).monospacedDigit())
                    .foregroundStyle(deltaColor(delta))
                    .frame(width: 68, alignment: .trailing)
            } else {
                Text(Fmt.gun(n?.t))
                    .font(.caption)
                    .foregroundStyle(.tertiary)
                    .frame(width: 68, alignment: .trailing)
            }
        }
    }

    // MARK: - Portföy

    private var varlikBlok: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(alignment: .firstTextBaseline) {
                Text("Varlık dağılımı").font(.headline)
                Spacer()
                if let donem = fon.donem {
                    Text("KAP \(donem.replacingOccurrences(of: "-", with: "."))")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
            }
            VarlikSeritView(kalemler: fon.varlikDolu, baslik: "", aciklamaGoster: false)
            VStack(spacing: 0) {
                ForEach(Array(fon.varlikDolu.enumerated()), id: \.element.id) { i, k in
                    HStack(spacing: 10) {
                        Circle()
                            .fill(VarlikRenk.renk(k.kod))
                            .frame(width: 9, height: 9)
                        Text(k.ad ?? k.kod).font(.subheadline.weight(.medium))
                        Spacer()
                        Text(Fmt.yuzdeSade(k.yuzde ?? 0))
                            .font(.subheadline.monospacedDigit())
                            .foregroundStyle(.secondary)
                    }
                    .padding(.vertical, 7)
                    if i < fon.varlikDolu.count - 1 {
                        Divider().opacity(0.25)
                    }
                }
            }
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .camKart(radius: 24)
    }

    private func portfoyBlok(_ poz: [Pozisyon]) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(alignment: .firstTextBaseline) {
                Text("Hisse dağılımı").font(.headline)
                Spacer()
                if let donem = fon.donem {
                    Text("KAP \(donem.replacingOccurrences(of: "-", with: "."))")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
            }
            PortfoySutunView(pozisyonlar: poz, baslikGoster: false)
            VStack(spacing: 0) {
                ForEach(Array(poz.prefix(12).enumerated()), id: \.element.id) { i, p in
                    HStack(spacing: 10) {
                        Circle()
                            .fill(HisseRenk.renk(p.ticker))
                            .frame(width: 9, height: 9)
                        Text(p.ticker).font(.subheadline.weight(.medium))
                        Spacer()
                        if let d = p.delta, abs(d) >= 0.05 {
                            Text(Fmt.pp(d))
                                .font(.caption.monospacedDigit())
                                .foregroundStyle(deltaColor(d))
                        }
                        Text(Fmt.yuzdeSade(p.agirlik ?? 0))
                            .font(.subheadline.monospacedDigit())
                            .foregroundStyle(.secondary)
                    }
                    .padding(.vertical, 7)
                    if i < min(poz.count, 12) - 1 {
                        Divider().opacity(0.25)
                    }
                }
            }
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .camKart(radius: 24)
    }

    // MARK: - KAP

    private var kapKayitlari: [KapBildirim] {
        (store.ozet?.kapIslem?.bildirimler ?? []).filter {
            ($0.fonlar ?? []).contains(fon.kod)
        }
    }

    private var kapBlok: some View {
        let kayitlar = Array(kapKayitlari.prefix(10))
        let alim = kapKayitlari.filter { ($0.delta ?? 0) > 0 }.count
        let satim = kapKayitlari.filter { ($0.delta ?? 0) < 0 }.count
        return VStack(alignment: .leading, spacing: 12) {
            Text("KAP").font(.headline)
            if kapKayitlari.isEmpty {
                Text("Son dönemde bu fona ait pay alım satım bildirimi yok.")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
                    .padding(16)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .camKart(radius: 24)
            } else {
                HStack(spacing: 8) {
                    kapOzet("Alım", "\(alim)", .green)
                    kapOzet("Satım", "\(satim)", .red)
                    kapOzet("Bildirim", "\(kapKayitlari.count)", .primary)
                }
                VStack(spacing: 10) {
                    ForEach(kayitlar) { b in
                        KapKart(bildirim: b, tarihGoster: true)
                    }
                }
                if kapKayitlari.count > kayitlar.count {
                    Text("+\(kapKayitlari.count - kayitlar.count) bildirim daha KAP sekmesinde.")
                        .font(.caption)
                        .foregroundStyle(.tertiary)
                }
            }
        }
    }

    private func kapOzet(_ ad: String, _ deger: String, _ renk: Color) -> some View {
        VStack(spacing: 2) {
            Text(deger)
                .font(.headline.weight(.bold).monospacedDigit())
                .foregroundStyle(renk)
            Text(ad)
                .font(.caption2)
                .foregroundStyle(.secondary)
        }
        .frame(maxWidth: .infinity)
        .padding(.vertical, 10)
        .background(.fill.tertiary, in: RoundedRectangle(cornerRadius: 14, style: .continuous))
    }
}

struct DonemSatir: Identifiable {
    let id: String
    let ad: String
    let fon: Double?
    let bist: Double?
    let donem: FonDetayView.Donem?

    var alfa: Double? {
        guard let fon, let bist else { return nil }
        return fon - bist
    }
}

struct FonDetayLink<Label: View>: View {
    @EnvironmentObject private var store: PanelStore
    let kod: String
    @ViewBuilder var label: () -> Label

    var body: some View {
        if let fon = store.fon(kod: kod) {
            NavigationLink {
                FonDetayView(fon: fon)
            } label: {
                label()
            }
            .buttonStyle(.plain)
            .accessibilityHint("Fon detayını aç")
        } else {
            label()
        }
    }
}

struct FiyatNoktasi: Identifiable {
    var id: Date { tarih }
    let tarih: Date
    let deger: Double
}

enum Tarih {
    private static let takvim: Calendar = {
        var c = Calendar(identifier: .gregorian)
        c.timeZone = TimeZone(identifier: "Europe/Istanbul") ?? .current
        return c
    }()

    /// "yyyy-MM-dd" için elle ayrıştırma; DateFormatter yüzlerce noktada çok pahalı.
    static func ayristir(_ iso: String) -> Date? {
        let b = Array(iso.utf8)
        guard b.count >= 10 else { return nil }
        func sayi(_ bas: Int, _ uzunluk: Int) -> Int? {
            var d = 0
            for i in bas..<(bas + uzunluk) {
                let c = b[i]
                guard c >= 48, c <= 57 else { return nil }
                d = d * 10 + Int(c - 48)
            }
            return d
        }
        guard let yil = sayi(0, 4), let ay = sayi(5, 2), let gun = sayi(8, 2) else { return nil }
        return takvim.date(from: DateComponents(year: yil, month: ay, day: gun))
    }
}
