import Combine
import Foundation

@MainActor
final class PanelStore: ObservableObject {
    @Published var ozet: Ozet?
    @Published var hata: String?
    @Published var yukleniyor = false
    @Published var evURL: String {
        didSet { PanelAyar.evURL = evURL }
    }
    @Published var baseURL: String {
        didSet { PanelAyar.baseURL = baseURL }
    }
    @Published var apiKey: String {
        didSet { PanelAyar.apiKey = apiKey }
    }

    init() {
        PanelAyar.tasiEskiAyar()
        evURL = PanelAyar.evURL
        baseURL = PanelAyar.baseURL
        apiKey = PanelAyar.apiKey
    }

    func fon(kod: String) -> Fon? {
        ozet?.fonlar?.first { $0.kod.caseInsensitiveCompare(kod) == .orderedSame }
    }

    func yukle() async {
        yukleniyor = true
        hata = nil
        defer { yukleniyor = false }
        do {
            ozet = try await getJSON("/api/ozet")
            if let ozet {
                PanelAyar.kaydetAn(WidgetAn(ozet: ozet))
            }
        } catch {
            kaydetHata(error)
        }
    }

    func yenile() async {
        hata = nil
        do {
            let _: YenileCevap = try await postJSON("/api/yenile")
            for _ in 0..<20 {
                try await Task.sleep(nanoseconds: 1_500_000_000)
                let d: Ozet = try await getJSON("/api/ozet")
                ozet = d
                PanelAyar.kaydetAn(WidgetAn(ozet: d))
                if d.hazir == true && d.yenileniyor != true { break }
            }
        } catch {
            kaydetHata(error)
        }
    }

    func yorumYenile() async {
        hata = nil
        do {
            let _: YenileCevap = try await postJSON("/api/yorum")
            for _ in 0..<40 {
                try await Task.sleep(nanoseconds: 1_500_000_000)
                let d: Ozet = try await getJSON("/api/ozet")
                ozet = d
                PanelAyar.kaydetAn(WidgetAn(ozet: d))
                if d.yorumYenileniyor != true { break }
            }
        } catch {
            kaydetHata(error)
        }
    }

    func kapYenile() async {
        hata = nil
        do {
            let _: YenileCevap = try await postJSON("/api/kap")
            for _ in 0..<20 {
                try await Task.sleep(for: .seconds(1.5))
                let d: Ozet = try await getJSON("/api/ozet")
                ozet = d
                PanelAyar.kaydetAn(WidgetAn(ozet: d))
                if d.kapYenileniyor != true { break }
            }
        } catch {
            kaydetHata(error)
        }
    }

    func kapDongu() async {
        await kapYenile()
        while !Task.isCancelled {
            do {
                try await Task.sleep(for: .seconds(15 * 60))
            } catch {
                break
            }
            guard !Task.isCancelled else { break }
            await kapYenile()
        }
    }

    /// Sekme değişince SwiftUI görevi iptal eder; bunu kullanıcıya hata diye göstermeyiz.
    private func kaydetHata(_ error: Error) {
        if error is CancellationError { return }
        if (error as? URLError)?.code == .cancelled { return }
        hata = error.localizedDescription
    }

    private func getJSON<T: Decodable>(_ path: String) async throws -> T {
        try await PanelAyar.json(path)
    }

    private func postJSON<T: Decodable>(_ path: String) async throws -> T {
        try await PanelAyar.json(path, method: "POST")
    }
}
