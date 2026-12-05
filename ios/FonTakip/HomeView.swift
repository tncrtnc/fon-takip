import SwiftUI

struct HomeView: View {
    @EnvironmentObject private var store: PanelStore

    var body: some View {
        NavigationStack {
            Group {
                if store.ozet == nil {
                    ProgressView("Panele bağlanılıyor…")
                        .controlSize(.large)
                        .frame(maxWidth: .infinity, maxHeight: .infinity)
                } else if let msg = store.ozet?.mesaj, store.ozet?.hazir != true {
                    ContentUnavailableView("Veri bekleniyor", systemImage: "hourglass", description: Text(msg))
                } else {
                    ScrollView {
                        VStack(alignment: .leading, spacing: 22) {
                            if let hata = store.hata {
                                Text(hata).font(.footnote).foregroundStyle(.red)
                            }
                            OrtakHisselerView(
                                satirlar: store.ozet?.ortusme ?? [],
                                fonlar: store.ozet?.fonlar ?? []
                            )
                            CamKutu(spacing: 14) {
                                VStack(spacing: 14) {
                                    ForEach(store.ozet?.fonlar ?? []) { fon in
                                        NavigationLink {
                                            FonDetayView(fon: fon)
                                        } label: {
                                            FonKartView(fon: fon)
                                        }
                                        .buttonStyle(.plain)
                                    }
                                }
                            }
                        }
                        .padding(.horizontal, 16)
                        .padding(.bottom, 28)
                    }
                }
            }
            .camArkaPlan()
            .navigationTitle("FON")
            .navigationBarTitleDisplayMode(.large)
            .toolbar { yenileDugme }
            .refreshable { await store.yukle() }
        }
    }

    private var yenileDugme: some ToolbarContent {
        ToolbarItem(placement: .topBarTrailing) {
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
        }
    }
}

struct PiyasaSeritView: View {
    @EnvironmentObject private var store: PanelStore

    private let sutunlar = [
        GridItem(.flexible(), spacing: 8),
        GridItem(.flexible(), spacing: 8),
        GridItem(.flexible(), spacing: 8),
    ]

    var body: some View {
        CamKutu(spacing: 8) {
            LazyVGrid(columns: sutunlar, spacing: 8) {
                ForEach(store.ozet?.piyasa?.kalemler ?? []) { k in
                    VStack(alignment: .leading, spacing: 3) {
                        Text(k.ad)
                            .font(.caption2)
                            .foregroundStyle(.secondary)
                            .lineLimit(1)
                            .minimumScaleFactor(0.8)
                        Text(Fmt.fiyat(k.fiyat, basamak: k.basamak))
                            .font(.subheadline.weight(.semibold).monospacedDigit())
                            .lineLimit(1)
                            .minimumScaleFactor(0.65)
                        Text(Fmt.pct(k.degisim))
                            .font(.caption.weight(.medium).monospacedDigit())
                            .foregroundStyle(deltaColor(k.degisim))
                            .lineLimit(1)
                    }
                    .padding(.horizontal, 10)
                    .padding(.vertical, 10)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .camCip(radius: 18)
                }
            }
        }
    }
}

struct FonKartView: View {
    let fon: Fon

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            baslik
            MiniGrafik(veri: (fon.grafik?.suffix(90) ?? []).compactMap(\.f))
            LazyVGrid(columns: [GridItem(.flexible()), GridItem(.flexible()), GridItem(.flexible())], spacing: 8) {
                kpi("1 hafta", Fmt.pct(fon.haftalik), fon.haftalik)
                kpi("1 ay", Fmt.pct(fon.aylik), fon.aylik)
                kpi("3 ay", Fmt.pct(fon.ucAylik), fon.ucAylik)
                kpi("6 ay", Fmt.pct(fon.altiAylik), fon.altiAylik)
                kpi("Yılbaşı", Fmt.pct(fon.ytd), fon.ytd)
                kpi("1 yıl", Fmt.pct(fon.yillik), fon.yillik)
            }
            HStack(spacing: 8) {
                stat("Günlük giriş", Fmt.kisaIsaretli(fon.girenPara), fon.girenPara)
                stat("Yatırımcı", "\(Fmt.kisi(fon.kisi)) (\(isaret(fon.kisiDelta)))", fon.kisiDelta.map(Double.init))
            }
            if !fon.varlikDolu.isEmpty {
                VarlikSeritView(kalemler: fon.varlikDolu)
            }
            if fon.hisseAnlamli, let poz = fon.pozisyonlar, !poz.isEmpty {
                PortfoySutunView(pozisyonlar: poz)
            }
        }
        .padding(18)
        .camKart()
    }

    private var baslik: some View {
        HStack(alignment: .top, spacing: 10) {
            VStack(alignment: .leading, spacing: 2) {
                HStack(spacing: 4) {
                    Text(fon.kod).font(.title3.weight(.semibold))
                    Image(systemName: "chevron.right")
                        .font(.caption2.weight(.semibold))
                        .foregroundStyle(.tertiary)
                }
                if let ad = fon.ad {
                    Text(ad)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .lineLimit(2)
                }
            }
            Spacer(minLength: 0)
            VStack(alignment: .trailing, spacing: 2) {
                Text(Fmt.pct(fon.gunluk))
                    .font(.title3.weight(.bold).monospacedDigit())
                    .foregroundStyle(deltaColor(fon.gunluk))
                Text(Fmt.buyuk(fon.buyukluk))
                    .font(.caption2)
                    .foregroundStyle(.secondary)
            }
            .fixedSize(horizontal: true, vertical: false)
        }
    }

    private func kpi(_ lbl: String, _ val: String, _ d: Double?) -> some View {
        VStack(spacing: 3) {
            Text(lbl).font(.caption2).foregroundStyle(.secondary)
            Text(val)
                .font(.caption.weight(.semibold).monospacedDigit())
                .foregroundStyle(deltaColor(d))
        }
        .frame(maxWidth: .infinity)
        .padding(.vertical, 8)
        .background(.fill.tertiary, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
    }

    private func stat(_ lbl: String, _ val: String, _ d: Double?) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(lbl).font(.caption2).foregroundStyle(.secondary)
            Text(val)
                .font(.caption.weight(.semibold))
                .foregroundStyle(d == nil ? Color.primary : deltaColor(d))
                .lineLimit(2)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func isaret(_ d: Int?) -> String {
        guard let d else { return "—" }
        if d > 0 { return "+\(Fmt.kisi(d))" }
        return Fmt.kisi(d)
    }
}

struct PortfoySutunView: View {
    let pozisyonlar: [Pozisyon]
    var baslikGoster = true

    private var kalemler: [Pozisyon] {
        Array(pozisyonlar.prefix(8))
    }

    private var tavan: Double {
        max(kalemler.compactMap(\.agirlik).max() ?? 1, 0.01)
    }

    var body: some View {
        let n = kalemler.count
        let kucuk = n > 6
        VStack(alignment: .leading, spacing: 10) {
            if baslikGoster {
                Text("Portföy")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
            HStack(alignment: .bottom, spacing: kucuk ? 4 : 7) {
                ForEach(kalemler) { p in
                    sutun(p)
                }
            }
            .frame(height: 176)
        }
    }

    private func sutun(_ p: Pozisyon) -> some View {
        let v = p.agirlik ?? 0
        let oran = CGFloat(v / tavan)
        let renk = HisseRenk.renk(p.ticker)
        let yukseklik = max(10, 128 * oran)
        return VStack(spacing: 5) {
            Text(yuzde(v))
                .font(.caption2.weight(.semibold).monospacedDigit())
                .foregroundStyle(.secondary)
                .lineLimit(1)
                .minimumScaleFactor(0.5)
            RoundedRectangle(cornerRadius: 7, style: .continuous)
                .fill(renk)
                .frame(maxWidth: .infinity)
                .frame(height: yukseklik)
            Text(kisaAd(p.ticker))
                .font(.caption2.weight(.semibold))
                .foregroundStyle(.primary)
                .lineLimit(1)
                .minimumScaleFactor(0.5)
        }
        .frame(maxWidth: .infinity)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("\(p.ticker), fonda \(yuzde(v))")
    }

    private func yuzde(_ v: Double) -> String {
        Fmt.yuzdeSade(v)
    }

    private func kisaAd(_ t: String) -> String {
        t.count > 6 ? String(t.prefix(5)) + "…" : t
    }
}

struct VarlikSeritView: View {
    let kalemler: [VarlikKalem]
    var baslik: String = "Varlık dağılımı"
    var aciklamaGoster = true

    private var toplam: Double {
        max(kalemler.reduce(0) { $0 + abs($1.yuzde ?? 0) }, 0.01)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            if !baslik.isEmpty {
                Text(baslik)
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
            GeometryReader { geo in
                HStack(spacing: 1) {
                    ForEach(kalemler) { k in
                        let w = geo.size.width * CGFloat(abs(k.yuzde ?? 0) / toplam)
                        Rectangle()
                            .fill(VarlikRenk.renk(k.kod))
                            .frame(width: max(w, 1))
                    }
                }
            }
            .frame(height: 12)
            .clipShape(Capsule())
            if aciklamaGoster {
                FlexibleKalemler(kalemler: kalemler)
            }
        }
    }
}

private struct FlexibleKalemler: View {
    let kalemler: [VarlikKalem]

    var body: some View {
        LazyVGrid(
            columns: [GridItem(.adaptive(minimum: 96), spacing: 6)],
            alignment: .leading,
            spacing: 6
        ) {
            ForEach(kalemler.prefix(8)) { k in
                HStack(spacing: 5) {
                    Circle()
                        .fill(VarlikRenk.renk(k.kod))
                        .frame(width: 7, height: 7)
                    Text(k.ad ?? k.kod)
                        .font(.caption2)
                        .lineLimit(1)
                    Text(Fmt.yuzdeSade(k.yuzde ?? 0))
                        .font(.caption2.monospacedDigit())
                        .foregroundStyle(.secondary)
                }
            }
        }
    }
}
