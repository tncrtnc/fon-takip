import SwiftUI

struct KararView: View {
    @EnvironmentObject private var store: PanelStore
    @State private var detayKod: String?

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    if let hata = store.hata {
                        Text(hata).font(.footnote).foregroundStyle(.red)
                    }
                    PiyasaSeritView()
                    bakisBlok
                }
                .padding(.horizontal, 16)
                .padding(.bottom, 28)
            }
            .camArkaPlan()
            .navigationTitle("Günlük bakış")
            .navigationBarTitleDisplayMode(.large)
            .toolbar { yenileDugme }
            .refreshable { await store.yukle() }
            .navigationDestination(item: $detayKod) { kod in
                if let fon = store.fon(kod: kod) {
                    FonDetayView(fon: fon)
                } else {
                    ContentUnavailableView("Fon bulunamadı", systemImage: "chart.bar")
                }
            }
        }
    }

    @ViewBuilder
    private var bakisBlok: some View {
        BolumBaslik(
            baslik: "Günlük bakış",
            alt: "Rozet al demek değil. Skor ve KAP tarihi rozetin altında. Kısaca hesaplanan neden."
        )
        if store.ozet?.karar == nil && store.ozet?.yorum == nil {
            Text("Panelden henüz veri gelmedi.")
                .font(.footnote)
                .foregroundStyle(.secondary)
        } else {
            if store.ozet?.karar != nil {
                bench
            }
            if let e = piyasaBugun, !e.isEmpty {
                blok("Piyasa bugün", e)
            }
            if let y = store.ozet?.yorum {
                lead(y)
                if let a = y.akis, !a.isEmpty {
                    blok("Kim para koydu, kim çekti", a)
                }
            } else {
                Text("Henüz günlük not yok. Sağ üstten yenile.")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
            }
            maruziyetBlok
            gecisBlok
            if !hisseFonlar.isEmpty {
                BolumBaslik(baslik: "Hisse / serbest")
                CamKutu(spacing: 10) {
                    VStack(spacing: 10) {
                        ForEach(hisseFonlar) { s in
                            Button { detayKod = s.kod } label: { birlesikKart(s) }
                                .buttonStyle(.plain)
                                .disabled(store.fon(kod: s.kod) == nil)
                        }
                    }
                }
            }
            if !likitFonlar.isEmpty {
                BolumBaslik(baslik: "Para piyasası", alt: "BİST ile kıyaslanmaz.")
                CamKutu(spacing: 10) {
                    VStack(spacing: 10) {
                        ForEach(likitFonlar) { s in
                            Button { detayKod = s.kod } label: { birlesikKart(s) }
                                .buttonStyle(.plain)
                                .disabled(store.fon(kod: s.kod) == nil)
                        }
                    }
                }
            }
        }
    }

    private var bench: some View {
        let b = store.ozet?.karar?.benchmark
        let bistGun = store.ozet?.piyasa?.kalemler?.first {
            $0.ad.localizedCaseInsensitiveContains("BİST 100")
                || $0.ad.localizedCaseInsensitiveContains("BIST 100")
                || ($0.kod?.localizedCaseInsensitiveContains("XU100") ?? false)
        }
        let gunluk = bistGun?.degisim ?? b?.gunluk
        let saat = store.ozet?.piyasa?.guncelleme ?? store.ozet?.karar?.guncelleme
        return VStack(alignment: .leading, spacing: 14) {
            Text("BİST 100")
                .font(.headline)
            HStack(spacing: 8) {
                kpi("Gün", Fmt.pct(gunluk), gunluk)
                kpi("1 hafta", Fmt.pct(b?.haftalik), b?.haftalik)
                kpi("1 ay", Fmt.pct(b?.aylik), b?.aylik)
            }
            if let g = saat {
                Text("Gün Truncgil · 1h/1a Yahoo · \(g.replacingOccurrences(of: "T", with: " ").prefix(16))")
                    .font(.caption2)
                    .foregroundStyle(.tertiary)
            }
        }
        .padding(18)
        .frame(maxWidth: .infinity, alignment: .leading)
        .camKart()
    }

    @ViewBuilder
    private var maruziyetBlok: some View {
        let xs = store.ozet?.maruziyet?.hisseler ?? []
        if !xs.isEmpty {
            let cek = xs.filter { $0.cekirdek == true }.compactMap(\.oran).reduce(0, +)
            BolumBaslik(
                baslik: "Tuttuğun hisseler",
                alt: "Look-through, yalnız portföydeki fonlar. Çekirdek küme \(Fmt.yuzdeSade(cek, digits: 2)). İzlenen ama tutulmayan yok."
            )
            CamKutu(spacing: 8) {
                ForEach(xs.prefix(8)) { h in
                    HStack {
                        Text(h.ticker)
                            .font(.subheadline.weight(h.cekirdek == true ? .semibold : .regular))
                        Spacer()
                        Text(h.oran.map { Fmt.yuzdeSade($0, digits: 2) } ?? "—")
                            .font(.subheadline.monospacedDigit())
                    }
                }
            }
        }
    }

    @ViewBuilder
    private var gecisBlok: some View {
        let xs = store.ozet?.karar?.gecis ?? []
        BolumBaslik(baslik: "Rozet geçişi", alt: store.ozet?.karar?.esik?.kaynak)
        CamKutu(spacing: 6) {
            if xs.isEmpty {
                Text("Henüz kayıt yok — sonraki değişimler tarih ve sebeple yazılacak.")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
            } else {
                ForEach(xs.prefix(8)) { g in
                    Text("\(g.tarih) \(g.kod): \(sinyalAd(g.once, nil)) → \(sinyalAd(g.sonra, nil))")
                        .font(.footnote)
                }
            }
        }
    }

    private var piyasaBugun: String? {
        let kalemler = store.ozet?.piyasa?.kalemler ?? []
        let parca = kalemler.compactMap { k -> String? in
            guard let d = k.degisim else { return nil }
            return "\(k.ad) \(Fmt.pct(d))"
        }
        guard !parca.isEmpty else { return store.ozet?.yorum?.ekonomi }
        let saat: String = {
            guard let g = store.ozet?.piyasa?.guncelleme, g.count >= 16 else { return "" }
            return String(g.replacingOccurrences(of: "T", with: " ").prefix(16).suffix(5))
        }()
        let govde = "Bugün piyasada: " + parca.prefix(6).joined(separator: "; ") + "."
        return saat.isEmpty ? govde : "\(saat) — \(govde)"
    }

    private var hisseFonlar: [KararFon] {
        (store.ozet?.karar?.fonlar ?? []).filter { !Self.likit($0) }
    }

    private var likitFonlar: [KararFon] {
        (store.ozet?.karar?.fonlar ?? []).filter { Self.likit($0) }
    }

    private static func likit(_ s: KararFon) -> Bool {
        s.sinif == "para_piyasasi" || s.sinif == "borclanma"
    }

    private func yorumFon(_ kod: String) -> YorumFon? {
        store.ozet?.yorum?.fonlar?.first { $0.kod.caseInsensitiveCompare(kod) == .orderedSame }
    }

    private func kisaNot(_ s: KararFon) -> String {
        func temiz(_ s: String?) -> String {
            (s ?? "").replacingOccurrences(of: "\\s+", with: " ", options: .regularExpression)
                .trimmingCharacters(in: .whitespacesAndNewlines)
        }
        func ilkCumleler(_ ham: String, _ n: Int, _ maxLen: Int) -> String {
            let parca = ham.components(separatedBy: ". ")
                .map { $0.trimmingCharacters(in: .whitespaces) }
                .filter { !$0.isEmpty }
                .prefix(n)
                .map { $0.hasSuffix(".") || $0.hasSuffix("!") ? $0 : $0 + "." }
            var out = ""
            for p in parca {
                let next = out.isEmpty ? p : out + " " + p
                if !out.isEmpty && next.count > maxLen { break }
                out = next
            }
            if out.count > maxLen {
                return String(out.prefix(maxLen - 1)).trimmingCharacters(in: .whitespaces) + "…"
            }
            return out
        }
        let gerHam = temiz(s.neden)
        var t = ilkCumleler(gerHam, 3, 280)
        if let d = s.donus, !d.isEmpty {
            t = t.isEmpty ? "Ne değişir: \(d)." : "\(t) Ne değişir: \(d)."
        }
        return t.isEmpty ? "—" : t
    }

    private func birlesikKart(_ s: KararFon) -> some View {
        let paraPiyasasi = Self.likit(s)
        let yf = yorumFon(s.kod)
        let rozet = paraPiyasasi
            ? sinyalAd(s.sinyal, s.baslik, sinif: s.sinif)
            : durumAd(yf?.durum)
        let renk = paraPiyasasi
            ? sinyalRenk(s.sinyal, sinif: s.sinif)
            : durumRenk(yf?.durum ?? s.sinyal)
        return VStack(alignment: .leading, spacing: 10) {
            HStack {
                VStack(alignment: .leading, spacing: 2) {
                    HStack(spacing: 4) {
                        Text(s.kod).font(.headline)
                        if store.fon(kod: s.kod) != nil {
                            Image(systemName: "chevron.right")
                                .font(.caption.weight(.semibold))
                                .foregroundStyle(.tertiary)
                        }
                    }
                    if let ad = s.sinifAd, !ad.isEmpty {
                        Text(ad).font(.caption2).foregroundStyle(.tertiary)
                    }
                    Text((s.sahip ?? 0) > 0 ? "Portföyde \(Fmt.yuzdeSade(s.sahip ?? 0, digits: 1))" : "İzleniyor, portföyde yok")
                        .font(.caption2)
                        .foregroundStyle(.tertiary)
                }
                Spacer()
                VStack(alignment: .trailing, spacing: 2) {
                    CamRozet(metin: rozet == "—" ? sinyalAd(s.sinyal, s.baslik, sinif: s.sinif) : rozet, renk: renk)
                    if let skor = s.skor {
                        let alt = s.esikAlt ?? -2
                        Text("\(skor > 0 ? "+" : "")\(skor.formatted(.number.precision(.fractionLength(0)))) / eşik \(alt.formatted(.number.precision(.fractionLength(0))))")
                            .font(.caption2)
                            .foregroundStyle(.tertiary)
                    }
                    if let kap = s.kapDonem, !kap.isEmpty {
                        Text("KAP \(kap)")
                            .font(.caption2)
                            .foregroundStyle(.tertiary)
                    }
                }
            }
            if paraPiyasasi {
                HStack(alignment: .top, spacing: 8) {
                    metrikHucre("Pay kazancı", Fmt.pct(s.haftalik), s.haftalik, alt: "1 ay \(Fmt.pct(s.aylik))")
                    Spacer(minLength: 0)
                }
            } else {
                HStack(alignment: .top, spacing: 8) {
                    metrikHucre("Pay · 1 hafta", Fmt.pct(s.haftalik), s.haftalik, alt: "1 ay \(Fmt.pct(s.aylik))")
                    if let so = s.sortinoUcAy ?? s.sortino {
                        let k = kaliteEtiket(so)
                        metrikHucre(
                            "Kalite · yüksek=iyi",
                            so.formatted(.number.precision(.fractionLength(2))),
                            nil,
                            alt: k.ad,
                            altRenk: k.renk
                        )
                    }
                    if let dd = s.maxDrawdown ?? s.maxDrawdownUcAy {
                        let d = dususEtiket(dd)
                        metrikHucre("Düşüş · küçük=iyi", Fmt.pct(dd), dd, alt: d.ad, altRenk: d.renk)
                    }
                }
                if let a = s.aumDeltaHafta {
                    Text("Fondaki para 1h \(Fmt.pct(a)) · kazanç değil")
                        .font(.caption2)
                        .foregroundStyle(deltaColor(a))
                }
                if let u = s.yonetimYillik {
                    Text("Yıllık ücret \(Fmt.ucret(u))")
                        .font(.caption2)
                        .foregroundStyle(.tertiary)
                }
            }
            Text(kisaNot(s))
                .font(.footnote)
                .foregroundStyle(.secondary)
        }
        .padding(16)
        .camKart(interactive: store.fon(kod: s.kod) != nil, tint: renk.opacity(0.35))
    }

    private func metrikHucre(
        _ baslik: String,
        _ deger: String,
        _ delta: Double?,
        alt: String,
        altRenk: Color? = nil
    ) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(baslik)
                .font(.caption2)
                .foregroundStyle(.secondary)
                .lineLimit(2)
                .minimumScaleFactor(0.8)
            Text(deger)
                .font(.subheadline.weight(.semibold).monospacedDigit())
                .foregroundStyle(delta == nil ? .primary : deltaColor(delta))
            Text(alt)
                .font(.caption2.weight(.medium))
                .foregroundStyle(altRenk ?? .secondary)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func kaliteEtiket(_ n: Double) -> (ad: String, renk: Color) {
        if n >= 1.5 { return ("iyi", Color(hex: "1B7A4A")) }
        if n >= 0.8 { return ("orta", Color(hex: "9A6700")) }
        return ("zayıf", Color(hex: "B42318"))
    }

    private func dususEtiket(_ n: Double) -> (ad: String, renk: Color) {
        if n > -6 { return ("sığ", Color(hex: "1B7A4A")) }
        if n > -12 { return ("orta", Color(hex: "9A6700")) }
        return ("derin", Color(hex: "B42318"))
    }

    private func lead(_ y: Yorum) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(y.tema ?? "Günlük okuma")
                .font(.headline)
            if let o = y.ozet, !o.isEmpty {
                Text(o).font(.body)
            }
            if let f = y.fikir, !f.isEmpty {
                Text(f).font(.subheadline).foregroundStyle(.secondary)
            }
            Text(meta(y)).font(.caption2).foregroundStyle(.tertiary)
            Text(y.uyari ?? "Yatırım tavsiyesi değildir.")
                .font(.caption2)
                .foregroundStyle(.secondary)
        }
        .padding(18)
        .frame(maxWidth: .infinity, alignment: .leading)
        .camKart()
    }

    private func blok(_ baslik: String, _ metin: String) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(baslik).font(.headline)
            Text(metin).font(.subheadline)
        }
        .padding(18)
        .frame(maxWidth: .infinity, alignment: .leading)
        .camKart()
    }

    private var yenileDugme: some ToolbarContent {
        ToolbarItemGroup(placement: .topBarTrailing) {
            Button {
                Task { await store.yenile() }
            } label: {
                if store.yukleniyor || store.ozet?.yenileniyor == true {
                    ProgressView()
                } else {
                    Image(systemName: "arrow.clockwise")
                }
            }
            .camDugme()
            Button {
                Task { await store.yorumYenile() }
            } label: {
                if store.ozet?.yorumYenileniyor == true {
                    ProgressView()
                } else {
                    Image(systemName: "arrow.triangle.2.circlepath")
                }
            }
            .disabled(store.ozet?.yorumYenileniyor == true)
            .camDugme()
        }
    }

    private func kpi(_ lbl: String, _ val: String, _ d: Double?) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(lbl).font(.caption2).foregroundStyle(.secondary)
            Text(val)
                .font(.subheadline.weight(.semibold).monospacedDigit())
                .foregroundStyle(deltaColor(d))
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func sinyalAd(_ s: String?, _ baslik: String?, sinif: String? = nil) -> String {
        let mm = sinif == "para_piyasasi" || sinif == "borclanma"
        switch s {
        case "yapilabilir", "guclu": return mm ? "Likidite uygun" : "Eşik üstü"
        case "bekle", "dikkat": return mm ? "İzle" : "Bekle"
        case "uygun_degil", "zayif": return "Uygun değil"
        default: return baslik ?? s ?? "—"
        }
    }

    private func sinyalRenk(_ s: String?, sinif: String? = nil) -> Color {
        let mm = sinif == "para_piyasasi" || sinif == "borclanma"
        switch s {
        case "yapilabilir", "guclu": return mm ? Color(hex: "0A84FF") : Color(hex: "1B7A4A")
        case "uygun_degil", "zayif": return Color(hex: "B42318")
        default: return Color(hex: "9A6700")
        }
    }

    private func meta(_ y: Yorum) -> String {
        let kaynak = y.kaynak == "kural" ? "sayısal özet" : (y.model ?? y.kaynak ?? "")
        return [y.gun ?? y.hafta, y.tarih.map { String($0.prefix(16)).replacingOccurrences(of: "T", with: " ") }, kaynak]
            .compactMap { $0 }
            .filter { !$0.isEmpty }
            .joined(separator: " · ")
    }

    private func durumAd(_ d: String?) -> String {
        switch d {
        case "alinabilir", "artir": return "Eşik üstü"
        case "bekle", "tut", "izle": return "Bekle"
        case "alma", "azalt": return "Alma"
        default: return d ?? "—"
        }
    }

    private func durumRenk(_ d: String?) -> Color {
        switch d {
        case "alinabilir", "artir": return .green
        case "alma", "azalt": return .red
        default: return .orange
        }
    }
}
