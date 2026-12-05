import SwiftUI

struct BuyuklukView: View {
    @EnvironmentObject private var store: PanelStore

    var body: some View {
        NavigationStack {
            List {
                ForEach(store.ozet?.fonlar ?? []) { f in
                    let g = f.buyuklukGecmis
                    VStack(alignment: .leading, spacing: 10) {
                        Text(f.kod).font(.headline)
                        satir("Şimdi", g?.son ?? Nokta(t: nil, v: f.buyukluk), nil)
                        satir("Dün", g?.dun, g?.deltaDun)
                        satir("1 hafta", g?.hafta, g?.deltaHafta)
                        satir("1 ay", g?.ay, g?.deltaAy)
                        satir("6 ay", g?.altiAy, g?.deltaAltiAy)
                        satir("1 yıl", g?.yil, g?.deltaYil)
                    }
                    .padding(.vertical, 6)
                    .listRowBackground(Color.clear)
                }
            }
            .listStyle(.insetGrouped)
            .camListe()
            .navigationTitle("Büyüklük")
            .navigationBarTitleDisplayMode(.large)
            .refreshable { await store.yukle() }
        }
    }

    private func satir(_ ad: String, _ n: Nokta?, _ delta: Double?) -> some View {
        HStack {
            Text(ad).font(.subheadline).foregroundStyle(.secondary)
            Spacer()
            VStack(alignment: .trailing, spacing: 2) {
                Text(Fmt.buyuk(n?.v)).font(.subheadline.weight(.medium).monospacedDigit())
                HStack(spacing: 4) {
                    Text(Fmt.gun(n?.t)).font(.caption2).foregroundStyle(.tertiary)
                    if delta != nil {
                        Text(Fmt.pct(delta)).font(.caption2.monospacedDigit()).foregroundStyle(deltaColor(delta))
                    }
                }
            }
        }
    }
}
