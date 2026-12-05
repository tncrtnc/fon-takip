import Foundation

struct Ozet: Codable {
    var hazir: Bool?
    var yenileniyor: Bool?
    var yorumYenileniyor: Bool?
    var guncelleme: String?
    var mesaj: String?
    var fonlar: [Fon]?
    var piyasa: Piyasa?
    var kapIslem: KapIslem?
    var kapYenileniyor: Bool?
    var tefasDurum: TefasDurum?
    var karar: Karar?
    var yorum: Yorum?
    var ortusme: [OrtusmeSatir]?
    var maruziyet: MaruziyetOzet?
}

struct MaruziyetOzet: Codable {
    var fonToplami: Double?
    var hisseler: [MaruziyetHisse]?
}

struct MaruziyetHisse: Codable, Identifiable {
    var id: String { ticker }
    var ticker: String
    var oran: Double?
    var cekirdek: Bool?
}

struct OrtusmeSatir: Codable, Identifiable {
    var id: String { ticker }
    var ticker: String
    var fonSayisi: Int?
    var cekirdek: Bool?
    var toplam: Double?
    var fonlar: [OrtusmeFon]?
}

struct OrtusmeFon: Codable {
    var fon: String
    var agirlik: Double?
}

struct TefasDurum: Codable {
    var sonTarih: String?
    var bugun: String?
    var gecikmeli: Bool?
}

struct Karar: Codable {
    var guncelleme: String?
    var benchmark: KararBench?
    var cekirdek: [CekirdekHisse]?
    var fonlar: [KararFon]?
    var ozet: KararOzet?
    var gecis: [RozetGecis]?
    var esik: KararEsik?
}

struct KararEsik: Codable {
    var alt: Double?
    var ust: Double?
    var kaynak: String?
}

struct RozetGecis: Codable, Identifiable {
    var id: String { "\(tarih)-\(kod)-\(once ?? "")-\(sonra ?? "")" }
    var tarih: String
    var kod: String
    var once: String?
    var sonra: String?
    var sebep: String?
    var skor: Double?
}

struct KararBench: Codable {
    var ad: String?
    var kod: String?
    var fiyat: Double?
    var gunluk: Double?
    var haftalik: Double?
    var aylik: Double?
}

struct CekirdekHisse: Codable, Identifiable {
    var id: String { ticker }
    var ticker: String
    var fiyat: Double?
    var gunluk: Double?
    var haftalik: Double?
    var aylik: Double?
    var fiyatNotu: String?
}

struct KararFon: Codable, Identifiable {
    var id: String { kod }
    var kod: String
    var sinyal: String?
    var baslik: String?
    var neden: String?
    var sinif: String?
    var sinifAd: String?
    var alfa: Alfa?
    var haftalik: Double?
    var aylik: Double?
    var top1: Double?
    var kume: Double?
    var hisseAgirligi: Double?
    var sortino: Double?
    var maxDrawdown: Double?
    var sortinoUcAy: Double?
    var maxDrawdownUcAy: Double?
    var aumDeltaHafta: Double?
    var yonetimYillik: Double?
    var valorCikis: Int?
    var kistasAd: String?
    var skor: Double?
    var esikAlt: Double?
    var esikUst: Double?
    var esikKaynak: String?
    var sahip: Double?
    var kapDonem: String?
    var tefasTarih: String?
    var donus: String?
    var eksikler: [String]?
    var uyarilar: [String]?
}

struct Alfa: Codable {
    var gunluk: Double?
    var haftalik: Double?
    var aylik: Double?
}

struct KararOzetGrup: Codable {
    var yapilabilir: [String]?
    var bekle: [String]?
    var uygunDegil: [String]?
}

struct KararOzet: Codable {
    var hisse: KararOzetGrup?
    var paraPiyasasi: KararOzetGrup?
    var yapilabilir: [String]?
    var bekle: [String]?
    var uygunDegil: [String]?
    var paraUygun: [String]?
    var guclu: [String]?
    var zayif: [String]?
    var riskli: [String]?
}

struct Yorum: Codable {
    var gun: String?
    var hafta: String?
    var tarih: String?
    var kaynak: String?
    var model: String?
    var ozet: String?
    var tema: String?
    var fikir: String?
    var uyari: String?
    var ekonomi: String?
    var akis: String?
    var fonlar: [YorumFon]?
}

struct YorumFon: Codable, Identifiable {
    var id: String { kod }
    var kod: String
    var durum: String?
    var baslik: String?
    var yorum: String?
    var gerekce: String?
    var baglam: String?
    var hisseler: String?
}

struct Fon: Codable, Identifiable, Equatable {
    var id: String { kod }
    var kod: String
    var ad: String?
    var tarih: String?
    var buyukluk: Double?
    var gunluk: Double?
    var haftalik: Double?
    var aylik: Double?
    var ucAylik: Double?
    var altiAylik: Double?
    var ytd: Double?
    var yillik: Double?
    var girenPara: Double?
    var kisi: Int?
    var kisiDelta: Int?
    var donem: String?
    var buyuklukGecmis: BuyuklukGecmis?
    var pozisyonlar: [Pozisyon]?
    var varlikDagilimi: [VarlikKalem]?
    var grafik: [GrafikNoktasi]?

    var varlikDolu: [VarlikKalem] {
        (varlikDagilimi ?? [])
            .filter { abs($0.yuzde ?? 0) >= 0.05 }
            .sorted { abs($0.yuzde ?? 0) > abs($1.yuzde ?? 0) }
    }

    var hisseAnlamli: Bool {
        if let a = varlikDagilimi?.first(where: { $0.kod == "a" })?.yuzde {
            return a >= 1
        }
        return !(pozisyonlar ?? []).isEmpty
    }
}

struct VarlikKalem: Codable, Identifiable, Equatable {
    var id: String { kod }
    var kod: String
    var ad: String?
    var yuzde: Double?
}

struct GrafikNoktasi: Codable, Equatable {
    var t: String?
    var f: Double?
}

struct Pozisyon: Codable, Identifiable, Equatable {
    var id: String { ticker }
    var ticker: String
    var agirlik: Double?
    var onceki: Double?
    var delta: Double?
    var cekirdek: Bool?
}

struct BuyuklukGecmis: Codable, Equatable {
    var son: Nokta?
    var dun: Nokta?
    var hafta: Nokta?
    var ay: Nokta?
    var altiAy: Nokta?
    var yil: Nokta?
    var deltaDun: Double?
    var deltaHafta: Double?
    var deltaAy: Double?
    var deltaAltiAy: Double?
    var deltaYil: Double?
}

struct Nokta: Codable, Equatable {
    var t: String?
    var v: Double?
}

struct Piyasa: Codable {
    var guncelleme: String?
    var kalemler: [PiyasaKalem]?
}

struct PiyasaKalem: Codable, Identifiable {
    var id: String { ad }
    var ad: String
    var kod: String?
    var fiyat: Double?
    var degisim: Double?
    var basamak: Int?
}

struct KapIslem: Codable {
    var guncelleme: String?
    var gun: Int?
    var bildirimler: [KapBildirim]?
}

struct KapBildirim: Codable, Identifiable {
    var id: String { "\(oid ?? 0)-\(hisse ?? "")-\(yayin ?? "")-\(islemTarihi ?? "")" }
    var oid: Int?
    var hisse: String?
    var fonlar: [String]?
    var onceki: Double?
    var sonraki: Double?
    var delta: Double?
    var islemTarihi: String?
    var yayin: String?
    var url: String?
    var ozet: String?
    var alim: Double?
    var satim: Double?

    var ozetMetin: String {
        if let ozet, !ozet.isEmpty { return ozet }
        let ad = hisse ?? "Hisse"
        if let d = delta {
            if d < 0 { return "\(ad)’tan hisse satılmış" }
            if d > 0 { return "\(ad)’a hisse alınmış" }
        }
        return "\(ad) pay alım satım bildirimi"
    }
}

struct YenileCevap: Codable {
    var ok: Bool?
    var yenileniyor: Bool?
}
