import Foundation
import WidgetKit

enum PanelAyar {
    static let grup = "group.com.tunc.fonTakip"
    static let urlKey = "fonTakip.baseURL"
    static let evKey = "fonTakip.evURL"
    static let keyKey = "fonTakip.apiKey"
    static let anKey = "fonTakip.widgetAn"
    static let varsayilanURL = "http://192.168.1.113:5052"
    static let uzakVarsayilanURL = "https://sunucu-adiniz.ts.net"

    static var depo: UserDefaults {
        UserDefaults(suiteName: grup) ?? .standard
    }

    static var evURL: String {
        get {
            let a = depo.string(forKey: evKey)
            let b = UserDefaults.standard.string(forKey: evKey)
            return (a?.isEmpty == false ? a : nil)
                ?? (b?.isEmpty == false ? b : nil)
                ?? varsayilanURL
        }
        set {
            depo.set(newValue, forKey: evKey)
            UserDefaults.standard.set(newValue, forKey: evKey)
        }
    }

    /// Dışarı adresi (Tailscale). Eski tek alan buraya yazılmıştı.
    static var baseURL: String {
        get {
            let a = depo.string(forKey: urlKey)
            let b = UserDefaults.standard.string(forKey: urlKey)
            let s = (a?.isEmpty == false ? a : nil)
                ?? (b?.isEmpty == false ? b : nil)
                ?? uzakVarsayilanURL
            return evAdresiMi(s) ? uzakVarsayilanURL : s
        }
        set {
            depo.set(newValue, forKey: urlKey)
            UserDefaults.standard.set(newValue, forKey: urlKey)
        }
    }

    static var apiKey: String {
        get {
            let a = depo.string(forKey: keyKey)
            let b = UserDefaults.standard.string(forKey: keyKey)
            return a ?? b ?? ""
        }
        set {
            depo.set(newValue, forKey: keyKey)
            UserDefaults.standard.set(newValue, forKey: keyKey)
        }
    }

    static func tasiEskiAyar() {
        if depo.string(forKey: urlKey) == nil,
           let u = UserDefaults.standard.string(forKey: urlKey) {
            depo.set(u, forKey: urlKey)
        }
        if depo.string(forKey: evKey) == nil,
           let e = UserDefaults.standard.string(forKey: evKey) {
            depo.set(e, forKey: evKey)
        }
        if depo.string(forKey: keyKey) == nil,
           let k = UserDefaults.standard.string(forKey: keyKey) {
            depo.set(k, forKey: keyKey)
        }
        // Eski tek kutu ev adresiydi; ev alanına al, dışarıya Tailscale yaz.
        if depo.string(forKey: evKey) == nil,
           let eski = depo.string(forKey: urlKey), evAdresiMi(eski) {
            depo.set(eski, forKey: evKey)
            UserDefaults.standard.set(eski, forKey: evKey)
            depo.set(uzakVarsayilanURL, forKey: urlKey)
            UserDefaults.standard.set(uzakVarsayilanURL, forKey: urlKey)
        }
    }

    static func evAdresiMi(_ s: String) -> Bool {
        let t = s.lowercased()
        return t.contains("192.168.1.113") || t.contains("127.0.0.1")
    }

    static func adresler() -> [String] {
        var out: [String] = []
        func ekle(_ ham: String) {
            let s = ham.trimmingCharacters(in: .whitespacesAndNewlines)
            guard !s.isEmpty, URL(string: s)?.scheme != nil else { return }
            if !out.contains(where: { $0.caseInsensitiveCompare(s) == .orderedSame }) {
                out.append(s)
            }
        }
        ekle(evURL)
        ekle(baseURL)
        return out
    }

    static func kaydetAn(_ an: WidgetAn) {
        if let data = try? JSONEncoder().encode(an) {
            depo.set(data, forKey: anKey)
        }
        WidgetCenter.shared.reloadAllTimelines()
    }

    static func onbellekAn() -> WidgetAn? {
        guard let data = depo.data(forKey: anKey) else { return nil }
        return try? JSONDecoder().decode(WidgetAn.self, from: data)
    }

    static func guncelAn() async -> WidgetAn {
        do {
            let o: Ozet = try await json("/api/ozet")
            let an = WidgetAn(ozet: o)
            kaydetAn(an)
            return an
        } catch {
            return onbellekAn() ?? .bos
        }
    }

    static func json<T: Decodable>(_ path: String, method: String = "GET") async throws -> T {
        let data = try await hamVeri(path, method: method)
        return try decoder.decode(T.self, from: data)
    }

    static func hamVeri(_ path: String, method: String = "GET") async throws -> Data {
        let adaylar = adresler()
        guard !adaylar.isEmpty else { throw URLError(.badURL) }

        let sonuc = await withTaskGroup(of: Result<Data, Error>.self) { group in
            for kok in adaylar {
                group.addTask {
                    do {
                        return .success(try await tekIstek(kok: kok, path: path, method: method))
                    } catch {
                        return .failure(error)
                    }
                }
            }
            var anahtarHatasi: Error?
            for await aday in group {
                switch aday {
                case .success(let data):
                    group.cancelAll()
                    return Result<Data, Error>.success(data)
                case .failure(let e):
                    if Self.anahtarHatasiMi(e) { anahtarHatasi = e }
                }
            }
            if let anahtarHatasi { return Result<Data, Error>.failure(anahtarHatasi) }
            return Result<Data, Error>.failure(PanelHata.erisim)
        }
        return try sonuc.get()
    }

    private static func anahtarHatasiMi(_ error: Error) -> Bool {
        if error as? PanelHata == .anahtar { return true }
        return (error as? URLError)?.code == .userAuthenticationRequired
    }

    private static func tekIstek(kok: String, path: String, method: String) async throws -> Data {
        var req = URLRequest(url: try endpoint(kok: kok, path: path))
        req.httpMethod = method
        req.timeoutInterval = evAdresiMi(kok) ? 4 : 12
        let key = apiKey.trimmingCharacters(in: .whitespacesAndNewlines)
        if !key.isEmpty {
            req.setValue(key, forHTTPHeaderField: "X-Fon-Key")
        }
        let (data, yanit) = try await URLSession.shared.data(for: req)
        try dogrula(yanit)
        return data
    }

    static func dogrula(_ yanit: URLResponse) throws {
        guard let http = yanit as? HTTPURLResponse else { throw URLError(.badServerResponse) }
        if http.statusCode == 401 { throw PanelHata.anahtar }
        guard (200..<300).contains(http.statusCode) else { throw URLError(.badServerResponse) }
    }

    private static func endpoint(kok: String, path: String) throws -> URL {
        let s = kok.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let taban = URL(string: s), taban.scheme != nil else { throw URLError(.badURL) }
        let temiz = path.hasPrefix("/") ? String(path.dropFirst()) : path
        return taban.appending(path: temiz)
    }

    static let decoder: JSONDecoder = {
        let d = JSONDecoder()
        d.keyDecodingStrategy = .convertFromSnakeCase
        return d
    }()
}

enum PanelHata: LocalizedError, Equatable {
    case anahtar
    case erisim

    var errorDescription: String? {
        switch self {
        case .anahtar:
            return "API anahtarı eksik veya hatalı. Ayar’dan kontrol et."
        case .erisim:
            return "Panele ulaşılamadı. Evde Wi‑Fi’ye, dışarıdayken Tailscale’e bak."
        }
    }
}

struct WidgetFonOzet: Codable, Identifiable {
    var id: String { kod }
    var kod: String
    var gunluk: Double?
    var girenPara: Double?
}

struct WidgetAn: Codable {
    var bistAd: String
    var bistGunluk: Double?
    var nakit: Double?
    var guclu: [String]
    var zayif: [String]
    var fonlar: [WidgetFonOzet]
    var saat: String

    static let bos = WidgetAn(
        bistAd: "BİST 100",
        bistGunluk: nil,
        nakit: nil,
        guclu: [],
        zayif: [],
        fonlar: [],
        saat: ""
    )

    var dolu: Bool { !fonlar.isEmpty || bistGunluk != nil }

    var oneCikan: WidgetFonOzet? {
        if let kod = guclu.first, let f = fonlar.first(where: { $0.kod == kod }) { return f }
        return fonlar.max { abs($0.gunluk ?? 0) < abs($1.gunluk ?? 0) }
    }

    init(bistAd: String, bistGunluk: Double?, nakit: Double?, guclu: [String], zayif: [String], fonlar: [WidgetFonOzet], saat: String) {
        self.bistAd = bistAd
        self.bistGunluk = bistGunluk
        self.nakit = nakit
        self.guclu = guclu
        self.zayif = zayif
        self.fonlar = fonlar
        self.saat = saat
    }

    init(ozet o: Ozet) {
        let bistPiyasa = o.piyasa?.kalemler?.first { $0.ad.localizedCaseInsensitiveContains("BİST 100") || $0.ad.localizedCaseInsensitiveContains("BIST 100") }
        bistAd = o.karar?.benchmark?.ad ?? bistPiyasa?.ad ?? "BİST 100"
        bistGunluk = bistPiyasa?.degisim ?? o.karar?.benchmark?.gunluk
        nakit = o.fonlar?.reduce(0) { $0 + ($1.girenPara ?? 0) }
        guclu = o.karar?.ozet?.hisse?.yapilabilir ?? o.karar?.ozet?.yapilabilir ?? o.karar?.ozet?.guclu ?? []
        zayif = o.karar?.ozet?.uygunDegil ?? o.karar?.ozet?.zayif ?? []
        fonlar = (o.fonlar ?? []).map {
            WidgetFonOzet(kod: $0.kod, gunluk: $0.gunluk, girenPara: $0.girenPara)
        }
        if let g = o.guncelleme, g.count >= 16 {
            saat = String(g.replacingOccurrences(of: "T", with: " ").prefix(16).suffix(5))
        } else {
            let f = Date.now.formatted(date: .omitted, time: .shortened)
            saat = f
        }
    }
}
