import SwiftUI
import WidgetKit

struct FonGirdi: TimelineEntry {
    let date: Date
    let an: WidgetAn
}

struct FonSaglayici: TimelineProvider {
    func placeholder(in context: Context) -> FonGirdi {
        FonGirdi(date: .now, an: .ornek)
    }

    func getSnapshot(in context: Context, completion: @escaping (FonGirdi) -> Void) {
        if context.isPreview {
            completion(FonGirdi(date: .now, an: .ornek))
            return
        }
        Task {
            let an = await PanelAyar.guncelAn()
            completion(FonGirdi(date: .now, an: an))
        }
    }

    func getTimeline(in context: Context, completion: @escaping (Timeline<FonGirdi>) -> Void) {
        Task {
            let an = await PanelAyar.guncelAn()
            let girdi = FonGirdi(date: .now, an: an)
            let sonraki = Calendar.current.date(byAdding: .minute, value: 15, to: .now) ?? .now.addingTimeInterval(900)
            completion(Timeline(entries: [girdi], policy: .after(sonraki)))
        }
    }
}

extension WidgetAn {
    static let ornek = WidgetAn(
        bistAd: "BİST 100",
        bistGunluk: -1.68,
        nakit: 9.2e9,
        guclu: ["DOH", "THF"],
        zayif: ["TLY"],
        fonlar: [
            WidgetFonOzet(kod: "TLY", gunluk: 0.06, girenPara: 1.73e8),
            WidgetFonOzet(kod: "TMV", gunluk: 2.17, girenPara: 1.38e8),
            WidgetFonOzet(kod: "THF", gunluk: 1.81, girenPara: 7.6e9),
            WidgetFonOzet(kod: "DOH", gunluk: 1.90, girenPara: 1.1e9),
            WidgetFonOzet(kod: "KHA", gunluk: 1.71, girenPara: 2.97e8),
            WidgetFonOzet(kod: "STI", gunluk: 0.47, girenPara: 1.4e8),
            WidgetFonOzet(kod: "LTL", gunluk: -0.68, girenPara: 2.0e7),
            WidgetFonOzet(kod: "IDI", gunluk: -2.05, girenPara: 1.8e7),
            WidgetFonOzet(kod: "YEF", gunluk: -1.32, girenPara: 1.0e7),
            WidgetFonOzet(kod: "TIE", gunluk: -1.36, girenPara: 8.0e6),
        ],
        saat: "15:23"
    )
}

struct FonOzetGorunum: View {
    @Environment(\.widgetFamily) private var aile
    var girdi: FonGirdi

    var body: some View {
        switch aile {
        case .systemSmall:
            kucuk
        case .systemMedium:
            orta
        case .accessoryRectangular:
            kilitDik
        case .accessoryCircular:
            kilitDaire
        default:
            kucuk
        }
    }

    private var an: WidgetAn { girdi.an }

    private var kucuk: some View {
        Group {
            if an.dolu {
                VStack(alignment: .leading, spacing: 8) {
                    HStack {
                        Text("Fon").font(.caption.weight(.semibold))
                        Spacer()
                        Text(an.saat).font(.caption2).foregroundStyle(.secondary)
                    }
                    satir(an.bistAd, Fmt.pct(an.bistGunluk), an.bistGunluk)
                    satir("Nakit", Fmt.kisaIsaretli(an.nakit), an.nakit)
                    if let f = an.oneCikan {
                        satir(f.kod, Fmt.pct(f.gunluk), f.gunluk, rozet: an.guclu.contains(f.kod) ? "Uygun" : nil)
                    }
                }
            } else {
                Text("Uygulamayı açıp panele bağlan.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
        }
        .containerBackground(.background, for: .widget)
    }

    private var orta: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .firstTextBaseline) {
                Text("Fon Takip").font(.caption.weight(.semibold))
                Spacer()
                Text("\(an.bistAd) \(Fmt.pct(an.bistGunluk))")
                    .font(.caption.weight(.medium).monospacedDigit())
                    .foregroundStyle(deltaColor(an.bistGunluk))
                Text(Fmt.kisaIsaretli(an.nakit))
                    .font(.caption.weight(.semibold).monospacedDigit())
                    .foregroundStyle(deltaColor(an.nakit))
            }
            LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 6), count: 3), spacing: 6) {
                ForEach(an.fonlar.prefix(9)) { f in
                    VStack(spacing: 2) {
                        Text(f.kod)
                            .font(.caption2.weight(.semibold))
                        Text(Fmt.pct(f.gunluk, digits: 1))
                            .font(.caption.weight(.bold).monospacedDigit())
                            .foregroundStyle(deltaColor(f.gunluk))
                            .minimumScaleFactor(0.7)
                            .lineLimit(1)
                    }
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 4)
                    .background(.fill.tertiary, in: RoundedRectangle(cornerRadius: 8, style: .continuous))
                }
            }
        }
        .containerBackground(.background, for: .widget)
    }

    private var kilitDik: some View {
        HStack {
            VStack(alignment: .leading, spacing: 2) {
                Text(an.bistAd).font(.caption2)
                Text(Fmt.pct(an.bistGunluk))
                    .font(.headline.monospacedDigit())
            }
            Spacer()
            VStack(alignment: .trailing, spacing: 2) {
                Text("Nakit").font(.caption2)
                Text(Fmt.kisaIsaretli(an.nakit))
                    .font(.headline.monospacedDigit())
            }
        }
        .containerBackground(.background, for: .widget)
    }

    private var kilitDaire: some View {
        VStack(spacing: 1) {
            Text("BIST").font(.caption2)
            Text(Fmt.pct(an.bistGunluk, digits: 1))
                .font(.caption.weight(.bold).monospacedDigit())
                .minimumScaleFactor(0.6)
                .lineLimit(1)
        }
        .containerBackground(.background, for: .widget)
    }

    private func satir(_ ad: String, _ deger: String, _ delta: Double?, rozet: String? = nil) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 4) {
            Text(ad)
                .font(.caption)
                .foregroundStyle(.secondary)
                .lineLimit(1)
            if let rozet {
                Text(rozet)
                    .font(.caption2.weight(.semibold))
                    .foregroundStyle(.green)
            }
            Spacer(minLength: 4)
            Text(deger)
                .font(.caption.weight(.semibold).monospacedDigit())
                .foregroundStyle(deltaColor(delta))
                .lineLimit(1)
                .minimumScaleFactor(0.7)
        }
    }
}

struct FonOzetWidget: Widget {
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: "FonOzet", provider: FonSaglayici()) { girdi in
            FonOzetGorunum(girdi: girdi)
        }
        .configurationDisplayName("Fon özet")
        .description("BİST 100, nakit ve günlük fon getirileri.")
        .supportedFamilies([
            .systemSmall,
            .systemMedium,
            .accessoryRectangular,
            .accessoryCircular,
        ])
    }
}

@main
struct FonWidgetPaket: WidgetBundle {
    var body: some Widget {
        FonOzetWidget()
    }
}
