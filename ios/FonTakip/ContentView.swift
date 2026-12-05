import SwiftUI

struct ContentView: View {
    @EnvironmentObject private var store: PanelStore
    @State private var tab = 0

    var body: some View {
        TabView(selection: $tab) {
            Tab("Bakış", systemImage: "checklist", value: 0) {
                KararView()
            }
            Tab("FON", systemImage: "chart.bar.fill", value: 1) {
                HomeView()
            }
            Tab("Nakit", systemImage: "arrow.left.arrow.right", value: 2) {
                NakitView()
            }
            Tab("KAP", systemImage: "doc.text", value: 3) {
                KapView()
            }
            Tab("Ayar", systemImage: "gearshape", value: 4) {
                SettingsView()
            }
        }
        .modifier(MinimizeTabBar())
        .task { await store.yukle() }
    }
}
