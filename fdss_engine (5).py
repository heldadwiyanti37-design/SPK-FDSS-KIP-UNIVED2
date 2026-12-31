import re
import json
import numpy as np

def load_rules(config_path="rules_config.json"):
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)

def trimf(x, a, b, c):
    x = np.asarray(x, dtype=float)
    y = np.zeros_like(x)
    if b != a:
        idx = (x >= a) & (x <= b)
        y[idx] = (x[idx] - a) / (b - a)
    if c != b:
        idx = (x >= b) & (x <= c)
        y[idx] = (c - x[idx]) / (c - b)
    y[x == b] = 1.0
    return np.clip(y, 0.0, 1.0)

def trapmf(x, a, b, c, d):
    x = np.asarray(x, dtype=float)
    y = np.zeros_like(x)
    if b != a:
        idx = (x >= a) & (x < b)
        y[idx] = (x[idx] - a) / (b - a)
    y[(x >= b) & (x <= c)] = 1.0
    if d != c:
        idx = (x > c) & (x <= d)
        y[idx] = (d - x[idx]) / (d - c)
    return np.clip(y, 0.0, 1.0)

def hitung_batas_skor_dinamis(cfg):
    bk = cfg["bobot_khusus"]
    bu = cfg["bobot_prioritas_umum"]
    bj = cfg.get("bobot_jarak_kota_km", {"gt_30": 30, "21_30": 25, "11_20": 20, "5_10": 15, "lt_5": 10})
    pg = cfg.get("pengali_dimensi", {})
    m_kartu, m_ekonomi, m_jarak = pg.get("kartu_bantuan", 1.0), pg.get("c2_ekonomi_ortu", 1.0), pg.get("jarak_kota", 1.0)
    return {
        "c1_max": bk["aktif_dtsen"] + max(bk["desil"].values()) + (bk["no_kip"] + bk["no_kks"]) * m_kartu,
        "c2_max": (bu["P1"] * 4) * m_ekonomi,
        "c3_max": bu["P1"] * 6,
        "c4_max": bu["P1"] * 2 + max(bj.values()) * m_jarak
    }

def defuzzifikasi_centroid(c1_n, c2_n, c3_n, c4_n):
    u = np.linspace(0, 1, 201)
    out_rendah = trapmf(u, 0.0, 0.0, 0.25, 0.45)
    out_sedang = trimf(u, 0.30, 0.50, 0.70)
    out_tinggi = trimf(u, 0.55, 0.72, 0.88)
    out_sangat = trapmf(u, 0.75, 0.88, 1.0, 1.0)
    mu_in = np.clip(0.35 * c1_n + 0.30 * c2_n + 0.20 * c3_n + 0.15 * c4_n, 0.0, 1.0)
    agregat = np.maximum.reduce([
        np.minimum(trapmf(np.array([mu_in]), 0.0, 0.0, 0.22, 0.42)[0], out_rendah),
        np.minimum(trimf(np.array([mu_in]), 0.28, 0.48, 0.68)[0], out_sedang),
        np.minimum(trimf(np.array([mu_in]), 0.52, 0.70, 0.86)[0], out_tinggi),
        np.minimum(trapmf(np.array([mu_in]), 0.72, 0.85, 1.0, 1.0)[0], out_sangat)
    ])
    return round(float(np.sum(u * agregat) / np.sum(agregat)), 4) if np.sum(agregat) > 0 else round(float(mu_in), 4)

def evaluate_applicant(row, cfg):
    bk, bu = cfg["bobot_khusus"], cfg["bobot_prioritas_umum"]
    bj = cfg.get("bobot_jarak_kota_km", {"gt_30": 30, "21_30": 25, "11_20": 20, "5_10": 15, "lt_5": 10})
    pg = cfg.get("pengali_dimensi", {})
    batas = hitung_batas_skor_dinamis(cfg)
    m_kartu, m_ekonomi, m_jarak = pg.get("kartu_bantuan", 1.0), pg.get("c2_ekonomi_ortu", 1.0), pg.get("jarak_kota", 1.0)
    gagal_mutlak, alasan_gugur = False, []

    t_dtsen = str(row.get("Aktif DTSEN", "")).lower().strip()
    p_dtsen = bk["aktif_dtsen"] if ("aktif" in t_dtsen and "tidak" not in t_dtsen) else 0
    match = re.search(r"\d+", str(row.get("Desil DTSEN", "")))
    p_desil = 0
    if match:
        d = int(match.group())
        if str(d) in bk["desil"]: p_desil = bk["desil"][str(d)]
        elif d >= 5:
            gagal_mutlak = True
            alasan_gugur.append(f"Desil {d} (Veto: Desil 5-10 Gugur Mutlak)")
    p_kip = bk["no_kip"] * m_kartu if str(row.get("No. KIP", "")).strip() not in ["-", "", "0", "nan", "None", "Tidak Diketahui", "Tidak Ada"] else 0
    p_kks = bk["no_kks"] * m_kartu if str(row.get("No. KKS", "")).strip() not in ["-", "", "0", "nan", "None", "Tidak Diketahui", "Tidak Ada"] else 0
    c1 = p_dtsen + p_desil + p_kip + p_kks

    def k_pk(teks, is_ibu=False):
        t = str(teks).lower().strip()
        if any(k in t for k in ["belum", "tidak bekerja"]): return bu["P1"]
        if is_ibu and "ibu rumah tangga" in t: return bu["P1"]
        if any(k in t for k in ["buruh", "harian lepas", "pembantu"]): return bu["P2"]
        if any(k in t for k in ["tukang", "tabib", "paraji", "mekanik", "sopir", "pandai besi", "penata", "seniman", "ustadz", "mubaligh"]): return bu["P3"]
        if any(k in t for k in ["perdagangan", "pedagang", "petani", "pekebun", "peternak", "nelayan", "perikanan", "industri", "konstruksi", "transportasi"]): return bu["P4"]
        if any(k in t for k in ["guru", "perawat", "bidan", "karyawan", "swasta", "honorer", "tata usaha", "operator", "wartawan", "pensiunan"]): return bu["P5"]
        return bu["P6"]

    def k_ph(teks):
        t = str(teks).lower().strip()
        if "tidak berpenghasilan" in t: return bu["P1"]
        elif "<" in t or "kurang" in t or ("1.000.000" in t and "–" not in t and "-" not in t): return bu["P2"]
        elif "1.000.000" in t and "2.500.000" in t: return bu["P3"]
        elif "2.500.001" in t: return bu["P4"]
        return bu["P5"]

    c2 = (k_pk(row.get("Pekerjaan Ayah", ""), False) + k_pk(row.get("Pekerjaan Ibu", ""), True) +
          k_ph(row.get("Penghasilan Ayah", "")) + k_ph(row.get("Penghasilan Ibu", ""))) * m_ekonomi

    t_r = str(row.get("Kepemilikan Rumah", "")).lower()
    p_r = bu["P1"] if ("bebas sewa" in t_r or "menumpang" in t_r) else (bu["P2"] if ("kontrak" in t_r or "sewa" in t_r) else (bu["P3"] if "milik sendiri" in t_r else bu["P4"]))
    t_l = str(row.get("Sumber Listrik", "")).lower()
    p_l = bu["P1"] if "tidak ada" in t_l else (bu["P2"] if "menumpang" in t_l else (bu["P3"] if ("genset" in t_l or "mandiri" in t_l) else bu["P4"]))
    t_t = str(row.get("Luas Tanah", "")).lower()
    p_t = bu["P1"] if ("tidak memiliki" in t_t or "0 m2" in t_t) else (bu["P2"] if ("< 50" in t_t or "sempit" in t_t) else (bu["P3"] if ("50-100" in t_t or "sederhana" in t_t) else (bu["P4"] if ("101-200" in t_t or "menengah" in t_t) else bu["P5"])))
    t_b = str(row.get("Luas Bangunan", row.get("Sumber Bangunan", ""))).lower()
    p_b = bu["P1"] if ("< 21" in t_b or "sangat sempit" in t_b or "darurat" in t_b) else (bu["P2"] if ("21 - 36" in t_b or "21-36" in t_b or "kecil" in t_b) else (bu["P3"] if ("37-60" in t_b or "sederhana" in t_b) else (bu["P4"] if ("61-100" in t_b or "menengah" in t_b) else bu["P5"])))
    t_a = str(row.get("Sumber Air", "")).lower()
    p_a = bu["P1"] if any(w in t_a for w in ["mata air", "sungai", "danau", "waduk", "hujan"]) else (bu["P2"] if ("sumur gali" in t_a or "terlindung" in t_a) else (bu["P3"] if ("bor" in t_a or "pompa" in t_a or "isi ulang" in t_a) else bu["P4"]))
    t_m = str(row.get("MCK", "")).lower()
    p_m = bu["P1"] if "berbagi" in t_m else (bu["P2"] if "diluar" in t_m else bu["P3"])
    c3 = p_r + p_l + p_t + p_b + p_a + p_m

    t_pr = str(row.get("Prestasi Siswa", "")).lower()
    p_pr = bu["P1"] if "nasional" in t_pr else (bu['P2'] if ("provinsi" in t_pr or "provensi" in t_pr) else (bu["P3"] if ("kabupaten" in t_pr or "kota" in t_pr) else (bu["P4"] if "sekolah" in t_pr else bu["P5"])))
    t_tg = str(row.get("Jumlah Tanggungan", "")).lower().strip()
    p_tg = bu["P1"] if (">6" in t_tg or "6" in t_tg) else (bu["P2"] if "5" in t_tg else (bu["P3"] if "4" in t_tg else (bu["P4"] if "3" in t_tg else (bu["P5"] if "2" in t_tg else bu["P6"]))))
    try: jkm = float(row.get("Jarak Pusat Kota (KM)", 15.0))
    except Exception: jkm = 15.0
    p_jk = (bj["gt_30"] if jkm > 30 else (bj["21_30"] if jkm >= 21 else (bj["11_20"] if jkm >= 11 else (bj["5_10"] if jkm >= 5 else bj["lt_5"])))) * m_jarak
    c4 = p_pr + p_tg + p_jk

    skor = round(c1 + c2 + c3 + c4, 2)
    if gagal_mutlak:
        indeks_fuzzy, kat = 0.0, "GUGUR ADMINISTRATIF"
    else:
        indeks_fuzzy = defuzzifikasi_centroid(
            np.clip(c1 / max(batas["c1_max"], 1.0), 0.0, 1.0),
            np.clip(c2 / max(batas["c2_max"], 1.0), 0.0, 1.0),
            np.clip(c3 / max(batas["c3_max"], 1.0), 0.0, 1.0),
            np.clip(c4 / max(batas["c4_max"], 1.0), 0.0, 1.0)
        )
        fm = cfg["fuzzy_membership"]
        if indeks_fuzzy >= fm["sangat_layak_min"]: kat = "SANGAT LAYAK"
        elif indeks_fuzzy >= fm["layak_min"]: kat = "LAYAK"
        elif indeks_fuzzy >= fm["dipertimbangkan_min"]: kat = "DIPERTIMBANGKAN"
        else: kat = "KURANG LAYAK"

    return {
        "Skor_Pakar": skor, "Indeks_Fuzzy": indeks_fuzzy, "Kategori_Keputusan": kat,
        "Flag_Gugur": gagal_mutlak,
        "Keterangan": "; ".join(alasan_gugur) if alasan_gugur else "Memenuhi Syarat Administratif",
        "Detail_Poin": {"C1_Admin_Desil": c1, "C2_Ekonomi_Ortu": c2, "C3_Hunian_Sanitasi": c3, "C4_Tanggungan_Prestasi_Jarak": c4}
    }
