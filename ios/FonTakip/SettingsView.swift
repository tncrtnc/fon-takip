import SwiftUI

struct SettingsView: View {
    @EnvironmentObject private var store: PanelStore
    @EnvironmentObject private var gorunum: GorunumAyar
    @State private var deneme = ""

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    Picker("Tema", selection: $gorunum.tema) {
                        ForEach(GorunumAyar.Tema.allCases) { t in
                            Text(t.baslik).tag(t)
                        }
                    }
                    .pickerStyle(.segmented)
                } header: {
                    Text("Görünüm")
                } footer: {
                    Text("Sistem, iPhone’un açık veya koyu ayarını kullanır.")
                }

                Section {
                    HStack(spacing: 16) {
                        Button {
                            gorunum.kucult()
                        } label: {
                            Image(systemName: "textformat.size.smaller")
                                .font(.title2)
                                .frame(width: 44, height: 44)
                        }
                        .disabled(!gorunum.kucultebilir)
                        .accessibilityLabel("Yazıyı küçült")

                        VStack(spacing: 4) {
                            Text(gorunum.yaziAd)
                                .font(.headline)
                            Text("TLY  %+1,02")
                                .font(.title3.weight(.semibold).monospacedDigit())
                                .foregroundStyle(.green)
                        }
                        .frame(maxWidth: .infinity)

                        Button {
                            gorunum.buyut()
                        } label: {
                            Image(systemName: "textformat.size.larger")
                                .font(.title2)
                                .frame(width: 44, height: 44)
                        }
                        .disabled(!gorunum.buyutebilir)
                        .accessibilityLabel("Yazıyı büyüt")
                    }
                    .buttonStyle(.borderless)

                    Slider(
                        value: Binding(
                            get: { Double(gorunum.yaziIndeks) },
                            set: { gorunum.yaziIndeks = Int($0.rounded()) }
                        ),
                        in: 0...Double(GorunumAyar.yaziAdlari.count - 1),
                        step: 1
                    )
                    .accessibilityLabel("Yazı boyutu")
                } header: {
                    Text("Yazı boyutu")
                } footer: {
                    Text("Tüm sekmelerdeki yazılar bu ayara göre büyür veya küçülür.")
                }

                Section("Panel bağlantısı") {
                    TextField("Ev Wi‑Fi", text: $store.evURL)
                        .textInputAutocapitalization(.never)
                        .keyboardType(.URL)
                        .autocorrectionDisabled()
                    TextField("Dışarı (Tailscale)", text: $store.baseURL)
                        .textInputAutocapitalization(.never)
                        .keyboardType(.URL)
                        .autocorrectionDisabled()
                    SecureField("API anahtarı", text: $store.apiKey)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    Button("Bağlan ve yükle") {
                        Task {
                            deneme = ""
                            await store.yukle()
                            deneme = store.hata ?? (store.ozet?.hazir == true ? "Bağlandı." : (store.ozet?.mesaj ?? "Yanıt geldi."))
                        }
                    }
                    if !deneme.isEmpty {
                        Text(deneme).font(.footnote).foregroundStyle(store.hata == nil ? Color.secondary : Color.red)
                    }
                }
                Section("Not") {
                    Text("Evde Tailscale açmana gerek yok; uygulama önce ev adresini dener. Dışarıdayken Tailscale açık olsun, alttaki adres o zaman kullanılır. Anahtar ikisinde de aynıdır.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
                Section("Widget") {
                    Text("Ana ekranda boş bir yere uzun bas → Widget Ekle → Fon Takip. Küçük ve orta boy, kilit ekranında da dikdörtgen ve daire var. Uygulamayı açınca widget de güncellenir.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
            }
            .scrollContentBackground(.hidden)
            .camArkaPlan()
            .navigationTitle("Ayar")
            .navigationBarTitleDisplayMode(.large)
        }
    }
}
