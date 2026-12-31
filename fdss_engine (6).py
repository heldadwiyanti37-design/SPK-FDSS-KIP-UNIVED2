import re, json
import numpy as np

def load_rules(path="rules_config.json"):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def _trapmf(x, a, b, c, d):
    x = np.asarray(x, dtype=float)
    y = np.zeros_like(x)
    idx1 = (x > a) & (x < b)
    y[idx1] = (x[idx1] - a) / max(b - a, 1e-9)
    y[(x >= b) & (x <= c)] = 1.0
    idx2 = (x > c) & (x < d)
    y[idx2] = (d - x[idx2]) / max(d - c, 1e-9)
    return np.clip(y, 0.0, 1.0)

def _centroid_defuzz(mu_rendah, mu_sedang, mu_tinggi):
    u = np.linspace(0.0, 1.0, 201)
    agg = np.maximum.reduce([
        np.minimum(mu_rendah, _trapmf(u, -0.1, 0.0, 0.25, 0.45)),
        np.minimum(mu_sedang, _trapmf(u, 0.30, 0.45, 0.60, 0.75)),
        np.minimum(mu_tinggi, _trapmf(u, 0.65, 0.80, 1.0, 1.1))
    ])
    return float((u * agg).sum() / agg.sum()) if agg.sum() > 0 else 0.0

def dynamic_score_bounds(cfg):
    bk, bu = cfg["bobot_khusus"], cfg["bobot_prioritas_umum"]
    fe, fw = cfg.get("bobot_faktor_ekonomi", 1.0), cfg.get("bobot_jarak_wilayah", 1.0)
    s_min = float(bk["desil"].get("4", 30) + (bu["P6"]*2 + bu["P5"]*2)*fe + (bu["P4"]*3 + bu["P5"]*2 + bu["P3"]) + bu["P5"] + bu["P6"] + bu["P5"]*fw)
    s_max = float(bk["aktif_dtsen"] + bk["no_kip"] + bk["no_kks"] + bk["desil"].get("1", 150) + (bu["P1"]*4)*fe + (bu["P1"]*6) + bu["P1"]*2 + bu["P1"]*fw)
    return s_min, max(s_max, s_min + 1.0)

def evaluate_applicant(row, cfg):
    bk, bu = cfg["bobot_khusus"], cfg["bobot_prioritas_umum"]
    fe, fw = cfg.get("bobot_faktor_ekonomi", 1.0), cfg.get("bobot_jarak_wilayah", 1.0)
    veto_set = set(cfg.get("veto_desil", [5, 6, 7, 8, 9, 10]))
    gagal_mutlak, alasan = False, []

    t_dtsen = str(row.get("Aktif DTSEN", "")).lower()
    p_dtsen = bk["aktif_dtsen"] if ("aktif" in t_dtsen and "tidak" not in t_dtsen) else 0
    m = re.search(r"\d+", str(row.get("Desil DTSEN", "")))
    p_desil = 0
    if m:
        d = int(m.group())
        if str(d) in bk["desil"]: p_desil = bk["desil"][str(d)]
        elif d in veto_set:
            gagal_mutlak = True
            alasan.append(f"Desil {d} (Veto Desil 5-10)")
    p_kip = bk["no_kip"] if str(row.get("No. KIP", "")).strip() not in ["-", "", "0", "Tidak Diketahui", "Tidak Ada"] else 0
    p_kks = bk["no_kks"] if str(row.get("No. KKS", "")).strip() not in ["-", "", "0", "Tidak Diketahui", "Tidak Ada"] else 0
    c1 = p_dtsen + p_desil + p_kip + p_kks

    def _kerja(t, is_ibu=False):
        t = str(t).lower()
        if any(k in t for k in ["belum", "tidak bekerja"]) or (is_ibu and "ibu rumah tangga" in t): return bu["P1"]
        if any(k in t for k in ["buruh", "harian lepas", "pembantu"]): return bu["P2"]
        if any(k in t for k in ["tukang", "mekanik", "sopir", "penata", "seniman", "ustadz"]): return bu["P3"]
        if any(k in t for k in ["pedagang", "petani", "pekebun", "nelayan"]): return bu["P4"]
        if any(k in t for k in ["guru", "karyawan", "swasta", "honorer", "pensiunan"]): return bu["P5"]
        return bu["P6"]

    def _gaji(t):
        t = str(t).lower()
        if "tidak berpenghasilan" in t: return bu["P1"]
        if "<" in t or ("1.000.000" in t and "2.500" not in t): return bu["P2"]
        if "1.000.000" in t and "2.500.000" in t: return bu["P3"]
        if "2.500.001" in t: return bu["P4"]
        return bu["P5"]

    c2 = (_kerja(row.get("Pekerjaan Ayah", ""), False) + _kerja(row.get("Pekerjaan Ibu", ""), True)
          + _gaji(row.get("Penghasilan Ayah", "")) + _gaji(row.get("Penghasilan Ibu", ""))) * fe

    tr = str(row.get("Kepemilikan Rumah", "")).lower()
    p_rm = bu["P1"] if ("menumpang" in tr or "bebas sewa" in tr) else (bu["P2"] if ("kontrak" in tr or "sewa" in tr) else bu["P3"])
    tl = str(row.get("Sumber Listrik", "")).lower()
    p_ls = bu["P1"] if "tidak ada" in tl else (bu["P2"] if "menumpang" in tl else bu["P4"])
    tt = str(row.get("Luas Tanah", "")).lower()
    p_tn = bu["P1"] if ("0 m2" in tt or "tidak memiliki" in tt) else (bu["P2"] if "< 50" in tt else bu["P3"])
    tb = str(row.get("Luas Bangunan", "")).lower()
    p_bg = bu["P1"] if ("< 21" in tb or "darurat" in tb) else (bu["P2"] if "21" in tb else bu["P3"])
    ta = str(row.get("Sumber Air", "")).lower()
    p_ar = bu["P1"] if any(w in ta for w in ["mata air", "sungai", "hujan"]) else (bu["P2"] if "sumur gali" in ta else bu["P4"])
    tm = str(row.get("MCK", "")).lower()
    p_mk = bu["P1"] if "berbagi" in tm else (bu["P2"] if "diluar" in tm else bu["P3"])
    c3 = p_rm + p_ls + p_tn + p_bg + p_ar + p_mk

    tp = str(row.get("Prestasi Siswa", "")).lower()
    p_pr = bu["P1"] if "nasional" in tp else (bu["P2"] if "provinsi" in tp else (bu["P3"] if "kabupaten" in tp else bu["P5"]))
    tg = str(row.get("Jumlah Tanggungan", "")).strip()
    p_tg = bu["P1"] if (">6" in tg or "6" in tg) else (bu["P2"] if "5" in tg else (bu["P3"] if "4" in tg else bu["P5"]))
    km = float(row.get("Jarak Pusat Kota (KM)", 10.0))
    p_jk = (bu["P1"] if km > 30 else (bu["P2"] if km >= 21 else (bu["P3"] if km >= 11 else (bu["P4"] if km >= 5 else bu["P5"])))) * fw
    c4 = p_pr + p_tg + p_jk

    skor = float(c1 + c2 + c3 + c4)
    s_min, s_max = dynamic_score_bounds(cfg)
    n1 = np.clip(c1 / max(bk["aktif_dtsen"] + bk["no_kip"] + bk["no_kks"] + bk["desil"].get("1", 150), 1.0), 0.0, 1.0)
    n2 = np.clip(c2 / max(bu["P1"] * 4 * fe, 1.0), 0.0, 1.0)
    n3 = np.clip(c3 / max(bu["P1"] * 6, 1.0), 0.0, 1.0)
    n4 = np.clip(c4 / max(bu["P1"] * (2 + fw), 1.0), 0.0, 1.0)

    if gagal_mutlak:
        idx_fuzzy, kat = 0.0, "GUGUR ADMINISTRATIF"
    else:
        mu_t = float(0.35 * n1 + 0.25 * n2 + 0.20 * n3 + 0.20 * n4)
        mu_s = float(np.clip(1.0 - abs(mu_t - 0.55) * 2.0, 0.0, 1.0))
        mu_r = float(np.clip(1.0 - mu_t * 1.4, 0.0, 1.0))
        idx_fuzzy = round(_centroid_defuzz(mu_r, mu_s, mu_t), 4)
        fm = cfg["fuzzy_membership"]
        if idx_fuzzy >= fm["sangat_layak_min"]: kat = "SANGAT LAYAK"
        elif idx_fuzzy >= fm["layak_min"]: kat = "LAYAK"
        elif idx_fuzzy >= fm["dipertimbangkan_min"]: kat = "DIPERTIMBANGKAN"
        else: kat = "KURANG LAYAK"

    rincian = json.dumps({
        "C1_Admin_DTSEN": round(c1, 1), "C2_Ekonomi": round(c2, 1),
        "C3_Hunian_Sanitasi": round(c3, 1), "C4_Beban_Prestasi_Jarak": round(c4, 1),
        "SKOR_MIN": round(s_min, 1), "SKOR_MAX": round(s_max, 1)
    })
    return skor, idx_fuzzy, kat, int(gagal_mutlak), ("; ".join(alasan) if alasan else "Memenuhi Syarat Administratif"), rincian
