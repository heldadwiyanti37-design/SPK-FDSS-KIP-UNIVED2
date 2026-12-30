import re, json
import numpy as np

def load_rules(config_path="rules_config.json"):
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)

def trapmf(x, a, b, c, d):
    x = np.asarray(x, dtype=float)
    y = np.zeros_like(x)
    idx1 = (x >= a) & (x < b)
    if b > a: y[idx1] = (x[idx1] - a) / (b - a)
    idx2 = (x >= b) & (x <= c)
    y[idx2] = 1.0
    idx3 = (x > c) & (x <= d)
    if d > c: y[idx3] = (d - x[idx3]) / (d - c)
    return np.clip(y, 0.0, 1.0)

def trimf(x, a, b, c):
    x = np.asarray(x, dtype=float)
    y = np.zeros_like(x)
    idx1 = (x >= a) & (x < b)
    if b > a: y[idx1] = (x[idx1] - a) / (b - a)
    idx2 = (x == b)
    y[idx2] = 1.0
    idx3 = (x > b) & (x <= c)
    if c > b: y[idx3] = (c - x[idx3]) / (c - b)
    return np.clip(y, 0.0, 1.0)

def hitung_batas_skor_dinamis(cfg):
    bk, bu, pg = cfg["bobot_khusus"], cfg["bobot_prioritas_umum"], cfg.get("pengali_dimensi", {})
    m_kip, m_eko, m_hun, m_jrk = pg.get("kartu_kip_kks", 1.0), pg.get("c2_ekonomi", 1.0), pg.get("c3_hunian", 1.0), pg.get("jarak_kota", 1.0)
    desil_vals = list(bk["desil"].values())
    return (
        bk["aktif_dtsen"] + max(desil_vals) + (bk["no_kip"] + bk["no_kks"]) * m_kip,
        (bu["P1"] * 4) * m_eko,
        (bu["P1"] * 6) * m_hun,
        (bu["P1"] * 2) + (bu["P1"] * m_jrk)
    )

def fuzzy_centroid(n1, n2, n3, n4):
    def r(v): return float(trapmf([v], 0.0, 0.0, 0.25, 0.50)[0])
    def s(v): return float(trimf([v], 0.25, 0.55, 0.80)[0])
    def t(v): return float(trapmf([v], 0.55, 0.78, 1.0, 1.0)[0])
    c_r = 0.35*r(n1) + 0.30*r(n2) + 0.20*r(n3) + 0.15*r(n4)
    c_s = 0.35*s(n1) + 0.30*s(n2) + 0.20*s(n3) + 0.15*s(n4)
    c_t = 0.35*t(n1) + 0.30*t(n2) + 0.20*t(n3) + 0.15*t(n4)
    u = np.linspace(0.0, 1.0, 201)
    ag = np.fmax(
        np.fmax(np.minimum(c_r, trapmf(u, 0.0, 0.0, 0.25, 0.45)), np.minimum(c_s*0.85, trimf(u, 0.30, 0.50, 0.68))),
        np.fmax(np.minimum(np.maximum(c_s, c_t*0.7), trimf(u, 0.50, 0.68, 0.85)), np.minimum(c_t, trapmf(u, 0.68, 0.82, 1.0, 1.0)))
    )
    den = np.sum(ag)
    return float(np.sum(u * ag) / den) if den > 0 else 0.0

def evaluate_applicant(row, cfg):
    bk, bu, pg = cfg["bobot_khusus"], cfg["bobot_prioritas_umum"], cfg.get("pengali_dimensi", {})
    m_kip, m_eko, m_hun, m_jrk = pg.get("kartu_kip_kks", 1.0), pg.get("c2_ekonomi", 1.0), pg.get("c3_hunian", 1.0), pg.get("jarak_kota", 1.0)
    gagal, alasan = False, []
    t_dtsen = str(row.get("Aktif DTSEN", "")).lower().strip()
    p_dtsen = bk["aktif_dtsen"] if ("aktif" in t_dtsen and "tidak" not in t_dtsen) else 0
    match = re.search(r"\d+", str(row.get("Desil DTSEN", "")))
    p_desil = 0
    if match:
        d = int(match.group())
        if str(d) in bk["desil"]: p_desil = bk["desil"][str(d)]
        elif d >= 5:
            gagal = True
            alasan.append(f"Desil {d} (Gugur Administratif)")
    p_kip = (bk["no_kip"] * m_kip) if str(row.get("No. KIP", "")).strip() not in ["-", "", "0", "nan", "None", "Tidak Diketahui"] else 0
    p_kks = (bk["no_kks"] * m_kip) if str(row.get("No. KKS", "")).strip() not in ["-", "", "0", "nan", "None", "Tidak Diketahui"] else 0
    c1 = p_dtsen + p_desil + p_kip + p_kks

    def kp(teks, ibu=False):
        t = str(teks).lower()
        if any(k in t for k in ["belum", "tidak bekerja"]): return bu["P1"]
        if ibu and "ibu rumah tangga" in t: return bu["P1"]
        if any(k in t for k in ["buruh", "harian", "pembantu"]): return bu["P2"]
        if any(k in t for k in ["tukang", "mekanik", "sopir", "penata", "ustadz"]): return bu["P3"]
        if any(k in t for k in ["pedagang", "petani", "pekebun", "nelayan"]): return bu["P4"]
        if any(k in t for k in ["guru", "perawat", "bidan", "karyawan", "honorer", "pensiunan"]): return bu["P5"]
        return bu["P6"]

    def kph(teks):
        t = str(teks).lower()
        if "tidak berpenghasilan" in t: return bu["P1"]
        elif "<" in t or "kurang" in t or ("1.000.000" in t and "–" not in t and "-" not in t): return bu["P2"]
        elif "1.000.000" in t and "2.500.000" in t: return bu["P3"]
        elif "2.500.001" in t: return bu["P4"]
        return bu["P5"]

    c2 = (kp(row.get("Pekerjaan Ayah", ""), False) + kp(row.get("Pekerjaan Ibu", ""), True) + kph(row.get("Penghasilan Ayah", "")) + kph(row.get("Penghasilan Ibu", ""))) * m_eko
    t_r = str(row.get("Kepemilikan Rumah", "")).lower()
    p_r = bu["P1"] if ("bebas sewa" in t_r or "menumpang" in t_r) else (bu["P2"] if ("kontrak" in t_r or "sewa" in t_r) else bu["P3"])
    t_l = str(row.get("Sumber Listrik", "")).lower()
    p_l = bu["P1"] if "tidak ada" in t_l else (bu["P2"] if "menumpang" in t_l else (bu["P3"] if "genset" in t_l else bu["P4"]))
    t_t = str(row.get("Luas Tanah", "")).lower()
    p_t = bu["P1"] if ("tidak memiliki" in t_t or "0 m2" in t_t) else (bu["P2"] if "< 50" in t_t else (bu["P3"] if "50-100" in t_t else bu["P4"]))
    t_b = str(row.get("Luas Bangunan", "")).lower()
    p_b = bu["P1"] if "< 21" in t_b else (bu["P2"] if ("21 - 36" in t_b or "21-36" in t_b) else (bu["P3"] if "37-60" in t_b else bu["P4"]))
    t_a = str(row.get("Sumber Air", "")).lower()
    p_a = bu["P1"] if any(w in t_a for w in ["mata air", "sungai", "hujan"]) else (bu["P2"] if "sumur gali" in t_a else bu["P3"])
    t_m = str(row.get("MCK", "")).lower()
    p_m = bu["P1"] if "berbagi" in t_m else (bu["P2"] if "diluar" in t_m else bu["P3"])
    c3 = (p_r + p_l + p_t + p_b + p_a + p_m) * m_hun

    t_p = str(row.get("Prestasi Siswa", "")).lower()
    p_p = bu["P1"] if "nasional" in t_p else (bu["P2"] if "provinsi" in t_p else (bu["P3"] if "kabupaten" in t_p else bu["P5"]))
    t_tg = str(row.get("Jumlah Tanggungan", "")).lower()
    p_tg = bu["P1"] if (">6" in t_tg or "6" in t_tg) else (bu["P2"] if "5" in t_tg else (bu["P3"] if "4" in t_tg else bu["P5"]))
    jrk = float(row.get("Jarak Pusat Kota (KM)", 10.0))
    p_jrk = (bu["P1"] if jrk > 30 else (bu["P2"] if jrk >= 21 else (bu["P3"] if jrk >= 11 else (bu["P4"] if jrk >= 5 else bu["P5"])))) * m_jrk
    c4 = p_p + p_tg + p_jrk

    skor = c1 + c2 + c3 + c4
    mc1, mc2, mc3, mc4 = hitung_batas_skor_dinamis(cfg)
    if gagal:
        idx, kat = 0.0, "GUGUR ADMINISTRATIF"
    else:
        idx = fuzzy_centroid(np.clip(c1/mc1, 0, 1), np.clip(c2/mc2, 0, 1), np.clip(c3/mc3, 0, 1), np.clip(c4/mc4, 0, 1))
        fm = cfg["fuzzy_membership"]
        if idx >= fm["sangat_layak_min"]: kat = "SANGAT LAYAK"
        elif idx >= fm["layak_min"]: kat = "LAYAK"
        elif idx >= fm["dipertimbangkan_min"]: kat = "DIPERTIMBANGKAN"
        else: kat = "KURANG LAYAK"

    return {
        "Skor_Pakar": round(skor, 2), "Indeks_Fuzzy": round(idx, 4), "Kategori_Keputusan": kat,
        "Flag_Gugur": gagal, "Keterangan": "; ".join(alasan) if alasan else "Memenuhi Syarat Administratif",
        "Detail_Poin": {"C1_Administrasi": round(c1,2), "C2_Ekonomi": round(c2,2), "C3_Hunian": round(c3,2), "C4_Jarak_Tanggungan": round(c4,2)}
    }
