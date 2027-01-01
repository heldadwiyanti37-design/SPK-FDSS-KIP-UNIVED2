import json
import re
import numpy as np
import pandas as pd

TEXT_COLS = [
    "No_Pendaftaran", "NIK", "Nama Siswa", "Asal Sekolah", "Pilihan Prodi 1",
    "Aktif DTSEN", "Desil DTSEN", "No. KIP", "No. KKS",
    "Pekerjaan Ayah", "Pekerjaan Ibu", "Penghasilan Ayah", "Penghasilan Ibu",
    "Kepemilikan Rumah", "Sumber Listrik", "Luas Tanah", "Luas Bangunan",
    "Sumber Air", "MCK", "Prestasi Siswa", "Jumlah Tanggungan"
]

def load_rules(config_path="rules_config.json"):
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)

def compute_dynamic_score_bounds(cfg):
    bk = cfg["bobot_khusus"]
    bu = cfg["bobot_prioritas_umum"]
    km_cfg = cfg.get("jarak_pusat_kota_km", {"gt_30": 30, "21_30": 25, "11_20": 20, "5_10": 15, "lt_5": 10})
    min_bu = min(bu.values())
    skor_min = float(min_bu * 12 + min(km_cfg.values()))
    max_desil = max(bk["desil"].values()) if bk.get("desil") else 0
    skor_max = float(
        bk["aktif_dtsen"] + bk["no_kip"] + bk["no_kks"] + max_desil
        + bu["P1"] * 4 + bu["P2"] * 1 + bu["P3"] * 2 + bu["P4"] * 3 + bu["P5"] * 2 + bu["P6"] * 1
        + max(km_cfg.values())
    )
    return skor_min, max(skor_max, skor_min + 1.0)

def trapmf(x, a, b, c, d):
    y = np.zeros_like(x, dtype=float)
    if b > a:
        idx = (x > a) & (x < b)
        y[idx] = (x[idx] - a) / (b - a)
    idx = (x >= b) & (x <= c)
    y[idx] = 1.0
    if d > c:
        idx = (x > c) & (x < d)
        y[idx] = (d - x[idx]) / (d - c)
    if d == c:
        y = np.where(x >= c, 1.0, y)
    return np.clip(y, 0.0, 1.0)

def trimf(x, a, b, c):
    return trapmf(x, a, b, b, c)

def centroid_defuzzify(c1, c2, c3, c4):
    u = np.linspace(0.0, 100.0, 501)
    mu_rendah = np.minimum(c1, trapmf(u, 0, 0, 25, 45))
    mu_sedang = np.minimum(c2, trimf(u, 30, 50, 70))
    mu_tinggi = np.minimum(c3, trimf(u, 55, 72, 88))
    mu_sangat = np.minimum(c4, trapmf(u, 75, 88, 100, 100))
    agg = np.maximum.reduce([mu_rendah, mu_sedang, mu_tinggi, mu_sangat])
    denom = float(np.trapezoid(agg, u))
    if denom == 0.0:
        return 0.0
    return float(np.clip((np.trapezoid(u * agg, u) / denom) / 100.0, 0.0, 1.0))

def skor_jarak_km(km_val, cfg):
    km_cfg = cfg.get("jarak_pusat_kota_km", {"gt_30": 30, "21_30": 25, "11_20": 20, "5_10": 15, "lt_5": 10})
    if km_val > 30: return int(km_cfg["gt_30"])
    if km_val >= 21: return int(km_cfg["21_30"])
    if km_val >= 11: return int(km_cfg["11_20"])
    if km_val >= 5: return int(km_cfg["5_10"])
    return int(km_cfg["lt_5"])

def evaluate_applicant(row, cfg):
    bk = cfg["bobot_khusus"]
    bu = cfg["bobot_prioritas_umum"]
    gagal_mutlak = False
    alasan_gugur = []

    t_dtsen = str(row.get("Aktif DTSEN", "")).lower().strip()
    p_dtsen = bk["aktif_dtsen"] if ("aktif" in t_dtsen and "tidak" not in t_dtsen) else 0

    match = re.search(r"\d+", str(row.get("Desil DTSEN", "")))
    p_desil = 0
    if match:
        d = int(match.group())
        if str(d) in bk["desil"]:
            p_desil = bk["desil"][str(d)]
        elif d >= 5:
            gagal_mutlak = True
            alasan_gugur.append(f"Desil {d} (GUGUR ADMINISTRATIF: Desil 5-10)")

    t_kip = str(row.get("No. KIP", "")).strip()
    p_kip = bk["no_kip"] if t_kip not in ["-", "", "0", "nan", "None", "Tidak Diketahui", "Tidak Ada"] else 0

    t_kks = str(row.get("No. KKS", "")).strip()
    p_kks = bk["no_kks"] if t_kks not in ["-", "", "0", "nan", "None", "Tidak Diketahui", "Tidak Ada"] else 0

    def kasta_pekerjaan(teks, is_ibu=False):
        t = str(teks).lower().strip()
        if any(k in t for k in ["belum", "tidak bekerja"]) or (is_ibu and "ibu rumah tangga" in t): return bu["P1"]
        if any(k in t for k in ["buruh", "harian lepas", "pembantu"]): return bu["P2"]
        if any(k in t for k in ["tukang", "tabib", "paraji", "mekanik", "sopir", "pandai besi", "penata", "seniman", "ustadz", "mubaligh"]): return bu["P3"]
        if any(k in t for k in ["perdagangan", "pedagang", "petani", "pekebun", "peternak", "nelayan", "perikanan", "industri", "konstruksi", "transportasi"]): return bu["P4"]
        if any(k in t for k in ["guru", "perawat", "bidan", "karyawan", "swasta", "honorer", "tata usaha", "operator", "wartawan", "pensiunan"]): return bu["P5"]
        return bu["P6"]

    def kasta_penghasilan(teks):
        t = str(teks).lower().strip()
        if "tidak berpenghasilan" in t: return bu["P1"]
        if "<" in t or "kurang" in t: return bu["P2"]
        if "1.000.000" in t and "2.500.000" in t: return bu["P3"]
        if "2.500.001" in t: return bu["P4"]
        return bu["P5"]

    p_pk = kasta_pekerjaan(row.get("Pekerjaan Ayah", ""), False) + kasta_pekerjaan(row.get("Pekerjaan Ibu", ""), True)
    p_gh = kasta_penghasilan(row.get("Penghasilan Ayah", "")) + kasta_penghasilan(row.get("Penghasilan Ibu", ""))

    t_rumah = str(row.get("Kepemilikan Rumah", "")).lower()
    p_rumah = bu["P1"] if ("bebas sewa" in t_rumah or "menumpang" in t_rumah) else (bu["P2"] if ("kontrak" in t_rumah or "sewa" in t_rumah) else (bu["P3"] if "milik sendiri" in t_rumah else bu["P4"]))

    t_listrik = str(row.get("Sumber Listrik", "")).lower()
    p_listrik = bu["P1"] if "tidak ada" in t_listrik else (bu["P2"] if "menumpang" in t_listrik else (bu["P3"] if ("genset" in t_listrik or "mandiri" in t_listrik) else bu["P4"]))

    t_tanah = str(row.get("Luas Tanah", "")).lower()
    p_tanah = bu["P1"] if ("tidak memiliki" in t_tanah or "0 m2" in t_tanah) else (bu["P2"] if ("< 50" in t_tanah or "sempit" in t_tanah) else (bu["P3"] if ("50-100" in t_tanah or "sederhana" in t_tanah) else (bu["P4"] if ("101-200" in t_tanah or "menengah" in t_tanah) else bu["P5"])))

    col_b = "Luas Bangunan" if "Luas Bangunan" in row else "Sumber Bangunan"
    t_bang = str(row.get(col_b, "")).lower()
    p_bang = bu["P1"] if ("< 21" in t_bang or "darurat" in t_bang) else (bu["P2"] if ("21 - 36" in t_bang or "21-36" in t_bang or "kecil" in t_bang) else (bu["P3"] if ("37-60" in t_bang or "sederhana" in t_bang) else (bu["P4"] if ("61-100" in t_bang or "menengah" in t_bang) else bu["P5"])))

    t_air = str(row.get("Sumber Air", "")).lower()
    p_air = bu["P1"] if any(w in t_air for w in ["mata air", "sungai", "danau", "waduk", "hujan"]) else (bu["P2"] if ("sumur gali" in t_air or "terlindung" in t_air) else (bu["P3"] if ("bor" in t_air or "pompa" in t_air or "isi ulang" in t_air) else bu["P4"]))

    t_mck = str(row.get("MCK", "")).lower()
    p_mck = bu["P1"] if "berbagi" in t_mck else (bu["P2"] if "diluar" in t_mck else bu["P3"])

    t_pres = str(row.get("Prestasi Siswa", "")).lower()
    p_pres = bu["P1"] if "nasional" in t_pres else (bu["P2"] if ("provinsi" in t_pres or "provensi" in t_pres) else (bu["P3"] if ("kabupaten" in t_pres or "kota" in t_pres) else (bu["P4"] if "sekolah" in t_pres else bu["P5"])))

    t_tang = str(row.get("Jumlah Tanggungan", "")).lower().strip()
    p_tang = bu["P1"] if (">6" in t_tang or "6" in t_tang) else (bu["P2"] if "5" in t_tang else (bu["P3"] if "4" in t_tang else (bu["P4"] if "3" in t_tang else (bu["P5"] if "2" in t_tang else bu["P6"]))))

    km_val = float(pd.to_numeric(row.get("Jarak Pusat Kota (KM)", 15.0), errors="coerce") or 15.0)
    p_km = skor_jarak_km(km_val, cfg)

    skor = p_dtsen + p_desil + p_kip + p_kks + p_pk + p_gh + p_rumah + p_listrik + p_tanah + p_bang + p_air + p_mck + p_pres + p_tang + p_km

    c1 = float(np.clip((p_dtsen + p_desil + p_kip + p_kks) / 450.0, 0.0, 1.0))
    c2 = float(np.clip((p_pk + p_gh) / 120.0, 0.0, 1.0))
    c3 = float(np.clip((p_rumah + p_listrik + p_tanah + p_bang + p_air + p_mck) / 175.0, 0.0, 1.0))
    c4 = float(np.clip((p_pres + p_tang + p_km) / 90.0, 0.0, 1.0))

    if gagal_mutlak:
        indeks_fuzzy = 0.0
        kategori = "GUGUR ADMINISTRATIF"
    else:
        indeks_fuzzy = centroid_defuzzify(c1, c2, c3, c4)
        fm = cfg["fuzzy_membership"]
        if indeks_fuzzy >= fm["sangat_layak_min"]: kategori = "SANGAT LAYAK"
        elif indeks_fuzzy >= fm["layak_min"]: kategori = "LAYAK"
        elif indeks_fuzzy >= fm["dipertimbangkan_min"]: kategori = "DIPERTIMBANGKAN"
        else: kategori = "KURANG LAYAK"

    detail = {
        "C1_DTSEN_KIP_KKS": p_dtsen + p_desil + p_kip + p_kks,
        "C2_Ekonomi_Ortu": p_pk + p_gh,
        "C3_Hunian_Sanitasi": p_rumah + p_listrik + p_tanah + p_bang + p_air + p_mck,
        "C4_Prestasi_Tanggungan_Jarak": p_pres + p_tang + p_km,
        "Jarak_KM_Poin": p_km
    }
    return {
        "Skor_Pakar": float(skor),
        "Indeks_Fuzzy": round(indeks_fuzzy, 4),
        "Kategori_Keputusan": kategori,
        "Flag_Gugur": gagal_mutlak,
        "Keterangan": "; ".join(alasan_gugur) if alasan_gugur else "Memenuhi Syarat Administratif",
        "Detail_Poin": detail
    }

def rank_applicants_fair(df_in):
    df = df_in.copy()
    valid = df[~df["Flag_Gugur"]].copy()
    invalid = df[df["Flag_Gugur"]].copy()
    if not valid.empty:
        valid = valid.sort_values(by=["Indeks_Fuzzy", "Skor_Pakar", "No_Pendaftaran"], ascending=[False, False, True])
        valid["Peringkat"] = valid["Indeks_Fuzzy"].rank(ascending=False, method="min").astype(int)
    if not invalid.empty:
        invalid["Peringkat"] = 0
        invalid["Kategori_Keputusan"] = "GUGUR ADMINISTRATIF"
    out = pd.concat([valid, invalid], ignore_index=True)
    return out.sort_values(by=["Flag_Gugur", "Peringkat", "Indeks_Fuzzy"], ascending=[True, True, False]).reset_index(drop=True)
