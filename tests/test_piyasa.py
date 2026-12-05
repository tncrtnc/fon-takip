"""Günün özeti — ağ yok, ayrıştırma ve yüzde hesabı."""

from piyasa import _degisim_al, _dolu, _fiyat_al, _metin_sayi, _trunc_al, endeks_degisim, spark_son, truncgil_yukle


def test_endeks_degisim():
    assert round(endeks_degisim(14358.98, 14127.98), 2) == 1.64
    assert endeks_degisim(100, 0) is None
    assert endeks_degisim(None, 100) is None


def test_truncgil_eksik_parantez():
    ham = '{"Update_Date":"2026-08-19 15:28:01","USD":{"Buying":47.9,"Selling":47.94,"Change":0.06}'
    d = truncgil_yukle(ham)
    assert d["USD"]["Selling"] == 47.94
    assert d["USD"]["Change"] == 0.06


def test_metin_sayi():
    assert _metin_sayi("48,2538") == 48.2538
    assert _metin_sayi("6.907,88") == 6907.88
    assert _metin_sayi("$4.454,79") == 4454.79
    assert _metin_sayi(14641.56) == 14641.56
    assert _fiyat_al(0) is None
    assert _fiyat_al("0") is None
    assert _degisim_al("%-3,19") == -3.19
    assert _degisim_al(0.45) == 0.45


def test_trunc_al():
    d = {
        "XU100": {"Selling": 14641.56, "Change": 0.45},
        "USD": {"Selling": "48,2538", "Change": "%0,18"},
        "ons": {"Selling": "$4.454,79", "Change": "%-3,19"},
    }
    f, g = _trunc_al(d, "XU100")
    assert f == 14641.56 and g == 0.45
    f, g = _trunc_al(d, "USD")
    assert round(f, 4) == 48.2538 and g == 0.18
    f, g = _trunc_al(d, "ons")
    assert f == 4454.79 and g == -3.19


def test_spark_son():
    paket = {
        "XU100.IS": {
            "close": [14000.0, 14127.98, 14358.98],
            "previousClose": 14127.98,
        },
        "BTC-USD": {
            "close": [100000.0, 103000.0],
            "previousClose": 100000.0,
        },
    }
    fiyat, deg = spark_son(paket, "XU100.IS")
    assert fiyat == 14358.98
    assert round(deg, 2) == 1.64
    btc, btc_d = spark_son(paket, "BTC-USD")
    assert btc == 103000.0
    assert round(btc_d, 2) == 3.0
    assert spark_son({}, "XU100.IS") == (None, None)
    assert _dolu({"kalemler": [{"fiyat": None}]}) is False
    assert _dolu({"kalemler": [{"fiyat": 100.0}]}) is True
