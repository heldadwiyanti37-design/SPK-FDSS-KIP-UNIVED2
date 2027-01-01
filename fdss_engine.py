import re
import json
import numpy as np

def load_rules(config_path="rules_config.json"):
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)

def trimf(x, params):
    a, b, c = params
    x = np.asarray(x, dtype=float)
    y = np.zeros_like(x)
    if b != a:
        idx = (a <= x) & (x <= b)
        y[idx] = (x[idx] - a) / (b - a)
    if c != b:
        idx = (b <= x) & (x <= c)
        y[idx] = np.maximum(y[idx], (c - x[idx]) / (c - b))
    y[x == b] = 1.0
    return np.clip(y, 0.0, 1.0)

def trapmf(x, params):
    a, b, c, d = params
    x = np.asarray(x, dtype=float)
    y = np.zeros_like(x)
    if b != a:
        idx = (a <= x) & (x < b)
        y[idx] = (x[idx] - a) / (b - a)
    y[(b <= x) & (x <= c)] = 1.0
    if d != c:
        idx = (c < x) & (x <= d)
        y[idx] = (d - x[idx]) / (d - c)
    return np.clip(y, 0.0, 1.0)

def get_dynamic_bounds(cfg):
    bk = cfg["bobot_khusus"]
    bu = cfg["bobot_prioritas_umum"]
    pg = cfg.get("pengali_dimensi", {"ekonomi_ortu": 1.0, "kartu_khusus": 1.0, "jarak_wilayah": 1.0})
    p_max = max(bu.values())
    desil_vals = [float(v) for v in bk["desil"].values()]
    return {
        "C1_MAX": bk["aktif_dtsen"] + (bk["no_kip"] + bk["no_kks"]) * pg["kartu_khusus"] + max(desil_vals),
        "C2_MAX": 4 * p_max * pg["ekonomi_ortu"],
        "C3_MAX": 6 * p_max,
        "C4_MAX": 2 * p_max + p_max * pg["jarak_wilayah"]
    }

def evaluate_applicant(row, cfg):
    gagal_mutlak = False
    alasan_gugur = []
    detail = {}
    bk = cfg["bobot_khusus"]
    bu = cfg["bobot_prioritas_umum"]
    pg = cfg.get("pengali_dimensi", {"ekonomi_ortu": 1.0, "kartu_khusus": 1.0, "jarak_wilayah": 1.0})
    batas = get_dynamic_bounds(cfg)

    t_dtsen = str(row.get("Aktif DTSEN", "")).lower().strip()
    p_dtsen = bk["aktif_dtsen"] if ("aktif" in t_dtsen and "tidak" not in t_dtsen) else 0
    detail["Aktif DTSEN"] = p_dtsen

    p_desil = 0
    match = re.search(r"\d+", str(row.get("Desil DTSEN", "")))
    if match:
        d = int(match.group())
        if str(d) in bk["desil"]:
            p_desil = bk["desil"][str(d)]
        elif d >= 5:
            gagal_mutlak = True
            alasan_gugur.append(f"Desil {d} (Gugur Administratif)")
    detail["Desil DTSEN"] = p_desil

    t_kip = str(row.get("No. KIP", "")).strip()
    p_kip = bk["no_kip"] * pg["kartu_khusus"] if t_kip not in ["-", "", "0", "nan", "None", "Tidak Diketahui", "Tidak Ada"] else 0
    t_kks = str(row.get("No. KKS", "")).strip()
    p_kks = bk["no_kks"] * pg["kartu_khusus"] if t_kks not in ["-", "", "0", "nan", "None", "Tidak Diketahui", "Tidak Ada"] else 0
    detail["No. KIP"] = round(p_kip, 2)
    detail["No. KKS"] = round(p_kks, 2)
    c1_skor = p_dtsen + p_desil + p_kip + p_kks

    def kasta_pekerjaan(teks, is_ibu=False):
        t = str(teks).lower().strip()
        if any(k in t for k in ["belum", "tidak bekerja"]): return bu["P1"]
        if is_ibu and "ibu rumah tangga" in t: return bu["P1"]
        if any(k in t for k in ["buruh", "harian lepas", "pembantu"]): return bu["P2"]
        if any(k in t for k in ["tukang", "tabib", "paraji", "mekanik", "sopir", "pandai besi", "penata", "seniman", "ustadz", "mubaligh"]): return bu["P3"]
        if any(k in t for k in ["perdagangan", "pedagang", "petani", "pekebun", "peternak", "nelayan", "perikanan", "industri", "konstruksi", "transportasi"]): return bu["P4"]
        if any(k in t for k in ["guru", "perawat", "bidan", "karyawan", "swasta", "honorer", "tata usaha", "operator", "wartawan", "pensiunan"]): return bu["P5"]
        return bu["P6"]

    def kasta_penghasilan(teks):
        t = str(teks).lower().strip()
        if "tidak berpenghasilan" in t: return bu["P1"]
        elif "<" in t or "kurang" in t or ("1.000.000" in t and "–" not in t and "-" not in t): return bu["P2"]
        elif "1.000.000" in t and "2.500.000" in t: return bu["P3"]
        elif "2.500.001" in t: return bu["P4"]
        return bu["P5"]

    c2_skor = (kasta_pekerjaan(row.get("Pekerjaan Ayah", ""), False) + kasta_pekerjaan(row.get("Pekerjaan Ibu", ""), True) +
               kasta_penghasilan(row.get("Penghasilan Ayah", "")) + kasta_penghasilan(row.get("Penghasilan Ibu", ""))) * pg["ekonomi_ortu"]
    detail["Ekonomi Ortu"] = round(c2_skor, 2)

    t_rumah = str(row.get("Kepemilikan Rumah", "")).lower()
    p_rumah = bu["P1"] if ("bebas sewa" in t_rumah or "menumpang" in t_rumah) else (bu["P2"] if ("kontrak" in t_rumah or "sewa" in t_rumah) else (bu["P3"] if "milik sendiri" in t_rumah else bu["P4"]))
    t_listrik = str(row.get("Sumber Listrik", "")).lower()
    p_listrik = bu["P1"] if "tidak ada" in t_listrik else (bu["P2"] if "menumpang" in t_listrik else (bu["P3"] if ("genset" in t_listrik or "mandiri" in t_listrik) else bu["P4"]))
    t_tanah = str(row.get("Luas Tanah", "")).lower()
    p_tanah = bu["P1"] if ("tidak memiliki" in t_tanah or "0 m2" in t_tanah) else (bu["P2"] if ("< 50" in t_tanah or "sempit" in t_tanah) else (bu["P3"] if "50-100" in t_tanah else (bu["P4"] if "101-200" in t_tanah else bu["P5"])))
    col_b = "Luas Bangunan" if "Luas Bangunan" in row else "Sumber Bangunan"
    t_bangunan = str(row.get(col_b, "")).lower()
    p_bangunan = bu["P1"] if ("< 21" in t_bangunan or "darurat" in t_bangunan) else (bu["P2"] if ("21 - 36" in t_bangunan or "21-36" in t_bangunan or "kecil" in t_bangunan) else (bu["P3"] if "37-60" in t_bangunan else (bu["P4"] if "61-100" in t_bangunan else bu["P5"])))
    t_air = str(row.get("Sumber Air", "")).lower()
    p_air = bu["P1"] if any(w in t_air for w in ["mata air", "sungai", "danau", "waduk", "hujan"]) else (bu["P2"] if "sumur gali" in t_air else (bu["P3"] if ("bor" in t_air or "pompa" in t_air) else bu["P4"]))
    t_mck = str(row.get("MCK", "")).lower()
    p_mck = bu["P1"] if "berbagi" in t_mck else (bu["P2"] if "diluar" in t_mck else bu["P3"])
    c3_skor = p_rumah + p_listrik + p_tanah + p_bangunan + p_air + p_mck
    detail["Rumah & Sanitasi"] = c3_skor

    t_prestasi = str(row.get("Prestasi Siswa", "")).lower()
    p_prestasi = bu["P1"] if "nasional" in t_prestasi else (bu["P2"] if ("provinsi" in t_prestasi or "provensi" in t_prestasi) else (bu["P3"] if ("kabupaten" in t_prestasi or "kota" in t_prestasi) else (bu["P4"] if "sekolah" in t_prestasi else bu["P5"])))
    t_tanggungan = str(row.get("Jumlah Tanggungan", "")).lower().strip()
    p_tanggungan = bu["P1"] if (">6" in t_tanggungan or "6" in t_tanggungan) else (bu["P2"] if "5" in t_tanggungan else (bu["P3"] if "4" in t_tanggungan else (bu["P4"] if "3" in t_tanggungan else (bu["P5"] if "2" in t_tanggungan else bu["P6"]))))
    jarak_km = float(row.get("Jarak Pusat Kota (KM)", 10.0))
    p_jarak = (bu["P1"] if jarak_km > 30 else (bu["P2"] if jarak_km >= 21 else (bu["P3"] if jarak_km >= 11 else (bu["P4"] if jarak_km >= 5 else bu["P5"])))) * pg["jarak_wilayah"]
    c4_skor = p_prestasi + p_tanggungan + p_jarak
    detail["Prestasi, Tanggungan & Jarak"] = round(c4_skor, 2)

    skor = round(c1_skor + c2_skor + c3_skor + c4_skor, 2)

    if gagal_mutlak:
        indeks_fuzzy = 0.0
        kategori = "GUGUR ADMINISTRATIF"
    else:
        n1 = np.clip(c1_skor / max(1.0, batas["C1_MAX"]), 0.0, 1.0)
        n2 = np.clip(c2_skor / max(1.0, batas["C2_MAX"]), 0.0, 1.0)
        n3 = np.clip(c3_skor / max(1.0, batas["C3_MAX"]), 0.0, 1.0)
        n4 = np.clip(c4_skor / max(1.0, batas["C4_MAX"]), 0.0, 1.0)
        u = float(np.clip(0.35 * n1 + 0.25 * n2 + 0.22 * n3 + 0.18 * n4, 0.0, 1.0))

        mu_rendah = float(trapmf(u, [0.0, 0.0, 0.30, 0.48]))
        mu_sedang = float(trimf(u, [0.32, 0.52, 0.72]))
        mu_tinggi = float(trapmf(u, [0.58, 0.76, 1.0, 1.0]))
        x_out = np.linspace(0.0, 1.0, 201)
        agregat = np.fmax(
            np.minimum(mu_rendah, trapmf(x_out, [0.0, 0.0, 0.25, 0.45])),
            np.fmax(
                np.minimum(mu_sedang, trimf(x_out, [0.35, 0.55, 0.75])),
                np.minimum(mu_tinggi, trapmf(x_out, [0.60, 0.80, 1.0, 1.0]))
            )
        )
        indeks_fuzzy = round(float(np.sum(x_out * agregat) / np.sum(agregat)) if np.sum(agregat) > 0 else u, 4)
        fm = cfg["fuzzy_membership"]
        if indeks_fuzzy >= fm["sangat_layak_min"]: kategori = "SANGAT LAYAK"
        elif indeks_fuzzy >= fm["layak_min"]: kategori = "LAYAK"
        elif indeks_fuzzy >= fm["dipertimbangkan_min"]: kategori = "DIPERTIMBANGKAN"
        else: kategori = "KURANG LAYAK"

    return {
        "Skor_Pakar": skor,
        "Indeks_Fuzzy": indeks_fuzzy,
        "Kategori_Keputusan": kategori,
        "Flag_Gugur": gagal_mutlak,
        "Keterangan": "; ".join(alasan_gugur) if alasan_gugur else "Memenuhi Syarat Administratif",
        "Detail_Poin": detail
    }
