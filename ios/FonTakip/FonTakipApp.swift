import SwiftUI

@main
struct FonTakipApp: App {
    @StateObject private var store = PanelStore()
    @StateObject private var gorunum = GorunumAyar()

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(store)
                .environmentObject(gorunum)
                .preferredColorScheme(gorunum.tema.scheme)
                .dynamicTypeSize(gorunum.yaziBoyutu)
        }
    }
}
