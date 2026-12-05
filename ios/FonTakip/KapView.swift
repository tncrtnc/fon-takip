import SwiftUI

struct KapView: View {
    @EnvironmentObject private var store: PanelStore
    @State private var filtre: Filtre = .tumu

    enum Filtre: String, CaseIterable, Identifiable {
        case tumu = "Tümü"
        case alim = "Alım"
        case satim = "Satım"
        var id: String { rawValue }
    }

    private var bildirimler: [KapBildirim] {
        store.ozet?.kapIslem?.bildirimler ?? []
    }

    private var gorunen: [KapBildirim] {
        switch filtre {
        case .tumu: bildirimler
        case .alim: bildirimler.filter { ($0.delta ?? 0) > 0 }
        case .satim: bildirimler.filter { ($0.delta ?? 0) < 0 }
        }
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 22) {
                    if let hata = store.hata {
                        Text(hata).font(.footnote).foregroundStyle(.red)
                    }
                    ozetSerit
                    if !siralama.isEmpty {
                        hisseHareket
                    }
                    bildirimAkisi
                }
                .padding(.horizontal, 16)
                .padding(.bottom, 28)
            }
            .camArkaPlan()
            .navigationTitle("KAP")
            .navigationBarTitleDisplayMode(.large)
            .toolbar { yenileDugme }
            .refreshable { await store.kapYenile() }
            .task { await store.kapDongu() }
        }
    }

    // MARK: - Özet

    private var ozetSerit: some View {
        let alim = bildirimler.filter { ($0.delta ?? 0) > 0 }.count
        let satim = bildirimler.filter { ($0.delta ?? 0) < 0 }.count
        return VStack(alignment: .leading, spacing: 12) {
            BolumBaslik(
                baslik: "Pay alım satım",
                alt: meta
            )
            HStack(spacing: 8) {
                ozetKutu("Alım", "\(alim)", .green)
                ozetKutu("Satım", "\(satim)", .red)
                ozetKutu("Bildirim", "\(bildirimler.count)", .primary)
            }
        }
    }

    private var meta: String {
        let gun = store.ozet?.kapIslem?.gun ?? 14
        if let g = store.ozet?.kapIslem?.guncelleme, g.count >= 16 {
            let saat = g.replacingOccurrences(of: "T", with: " ").prefix(16)
            return "Son \(gun) gün · kontrol \(saat)"
        }
        return "Son \(gun) gün · KAP taraması"
    }

    private func ozetKutu(_ ad: String, _ deger: String, _ renk: Color) -> some View {
        VStack(spacing: 4) {
            Text(deger)
                .font(.title3.weight(.bold).monospacedDigit())
                .foregroundStyle(renk)
            Text(ad)
                .font(.caption2)
                .foregroundStyle(.secondary)
        }
        .frame(maxWidth: .infinity)
        .padding(.vertical, 12)
        .camKart(radius: 18)
    }

    // MARK: - Hisse hareketi

    private var siralama: [(hisse: String, delta: Double)] {
        var kova: [String: Double] = [:]
        for b in bildirimler {
            let t = b.hisse ?? "?"
            kova[t, default: 0] += b.delta ?? 0
        }
        return kova
            .map { (hisse: $0.key, delta: $0.value) }
            .sorted { abs($0.delta) > abs($1.delta) }
            .prefix(6)
            .map { $0 }
    }

    private var hisseHareket: some View {
        let tavan = max(siralama.map { abs($0.delta) }.max() ?? 1, 0.01)
        return VStack(alignment: .leading, spacing: 10) {
            Text("Net sermaye payı")
                .font(.headline)
            Text("Hisse bazında toplanmış değişim.")
                .font(.caption)
                .foregroundStyle(.secondary)
            VStack(spacing: 10) {
                ForEach(siralama, id: \.hisse) { s in
                    HStack(spacing: 10) {
                        Circle()
                            .fill(HisseRenk.renk(s.hisse))
                            .frame(width: 8, height: 8)
                        Text(s.hisse)
                            .font(.subheadline.weight(.semibold))
                            .frame(width: 58, alignment: .leading)
                        GeometryReader { g in
                            ZStack(alignment: .leading) {
                                Capsule().fill(.fill.tertiary)
                                Capsule()
                                    .fill(s.delta >= 0 ? Color.green : Color.red)
                                    .frame(width: max(4, g.size.width * CGFloat(abs(s.delta) / tavan)))
                            }
                        }
                        .frame(height: 7)
                        Text(Fmt.pct(s.delta))
                            .font(.caption.weight(.semibold).monospacedDigit())
                            .foregroundStyle(deltaColor(s.delta))
                            .frame(width: 68, alignment: .trailing)
                    }
                }
            }
            .padding(16)
            .camKart(radius: 22)
        }
    }

    // MARK: - Akış

    private var bildirimAkisi: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Text("Bildirimler").font(.headline)
                Spacer()
            }
            Picker("Filtre", selection: $filtre) {
                ForEach(Filtre.allCases) { f in
                    Text(f.rawValue).tag(f)
                }
            }
            .pickerStyle(.segmented)

            if gorunen.isEmpty {
                ContentUnavailableView(
                    "Bu dönemde bildirim yok",
                    systemImage: "doc.text",
                    description: Text(filtre == .tumu
                        ? "İzlenen fonlara ait pay alım satım yok."
                        : "Bu filtreye uyan bildirim yok.")
                )
                .frame(maxWidth: .infinity)
                .padding(.vertical, 24)
            } else {
                CamKutu(spacing: 12) {
                    VStack(spacing: 18) {
                        ForEach(gruplar, id: \.gun) { g in
                            VStack(alignment: .leading, spacing: 10) {
                                Text(g.etiket)
                                    .font(.caption.weight(.semibold))
                                    .foregroundStyle(.secondary)
                                    .textCase(.uppercase)
                                VStack(spacing: 10) {
                                    ForEach(g.kayitlar) { b in
                                        KapKart(bildirim: b)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    private var gruplar: [(gun: String, etiket: String, kayitlar: [KapBildirim])] {
        var sira: [String] = []
        var kova: [String: [KapBildirim]] = [:]
        for b in gorunen {
            let k = (b.islemTarihi ?? b.yayin ?? "").prefix(10).description
            let anahtar = k.isEmpty ? "—" : k
            if kova[anahtar] == nil { sira.append(anahtar) }
            kova[anahtar, default: []].append(b)
        }
        return sira.map { gun in
            (gun: gun, etiket: gunEtiket(gun), kayitlar: kova[gun] ?? [])
        }
    }

    private func gunEtiket(_ iso: String) -> String {
        guard iso.count >= 10 else { return "Tarihsiz" }
        let p = iso.split(separator: "-")
        guard p.count == 3, let ay = Int(p[1]) else { return Fmt.gun(iso) }
        let aylar = ["", "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
                     "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
        let ayAd = (1...12).contains(ay) ? aylar[ay] : p[1].description
        return "\(Int(p[2]) ?? 0) \(ayAd)"
    }

    private var yenileDugme: some ToolbarContent {
        ToolbarItem(placement: .topBarTrailing) {
            Button {
                Task { await store.kapYenile() }
            } label: {
                if store.ozet?.kapYenileniyor == true {
                    ProgressView()
                } else {
                    Image(systemName: "arrow.clockwise")
                }
            }
            .disabled(store.ozet?.kapYenileniyor == true)
            .camDugme()
        }
    }
}

struct KapKart: View {
    let bildirim: KapBildirim
    var tarihGoster = false

    private var alim: Bool { (bildirim.delta ?? 0) >= 0 }
    private var renk: Color { alim ? .green : .red }

    var body: some View {
        HStack(alignment: .top, spacing: 0) {
            RoundedRectangle(cornerRadius: 3, style: .continuous)
                .fill(renk)
                .frame(width: 4)
            VStack(alignment: .leading, spacing: 10) {
                HStack(alignment: .firstTextBaseline, spacing: 8) {
                    Circle()
                        .fill(HisseRenk.renk(bildirim.hisse ?? ""))
                        .frame(width: 10, height: 10)
                    Text(bildirim.hisse ?? "—")
                        .font(.headline)
                    CamRozet(metin: alim ? "Alım" : "Satım", renk: renk)
                    Spacer(minLength: 0)
                    VStack(alignment: .trailing, spacing: 2) {
                        Text(Fmt.pct(bildirim.delta))
                            .font(.body.weight(.semibold).monospacedDigit())
                            .foregroundStyle(deltaColor(bildirim.delta))
                        if tarihGoster {
                            Text(Fmt.gun(bildirim.islemTarihi ?? bildirim.yayin))
                                .font(.caption2)
                                .foregroundStyle(.tertiary)
                        }
                    }
                }
                Text(bildirim.ozetMetin)
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                if let fonlar = bildirim.fonlar, !fonlar.isEmpty {
                    HStack(spacing: 6) {
                        ForEach(fonlar, id: \.self) { kod in
                            Text(kod)
                                .font(.caption2.weight(.semibold))
                                .padding(.horizontal, 8)
                                .padding(.vertical, 4)
                                .background(.fill.tertiary, in: Capsule())
                        }
                    }
                }
                HStack {
                    Text(pay(bildirim.onceki))
                        .foregroundStyle(.tertiary)
                    Image(systemName: "arrow.right")
                        .font(.caption2.weight(.semibold))
                        .foregroundStyle(.quaternary)
                    Text(pay(bildirim.sonraki))
                        .foregroundStyle(.secondary)
                    Spacer()
                }
                .font(.caption.monospacedDigit())
            }
            .padding(14)
        }
        .clipShape(RoundedRectangle(cornerRadius: 20, style: .continuous))
        .camKart(radius: 20)
        .accessibilityElement(children: .combine)
        .accessibilityLabel(erisilebilirlik)
    }

    private func pay(_ v: Double?) -> String {
        guard let v else { return "—" }
        return Fmt.yuzdeSade(v, digits: 2)
    }

    private var erisilebilirlik: String {
        "\(bildirim.hisse ?? "Hisse"), \(alim ? "alım" : "satım") \(Fmt.pct(bildirim.delta))"
    }
}
