import json, re
import numpy as np
import pandas as pd

def load_rules(config_path="rules_config.json"):
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)

def compute_dynamic_score_bounds(cfg):
    bk, bu = cfg["bobot_khusus"], cfg["bobot_prioritas_umum"]
    km_cfg = cfg.get("jarak_pusat_kota_km", {"gt_30":30,"21_30":25,"11_20":20,"5_10":15,"lt_5":10})
    s_min = float(min(bu.values())*12 + min(km_cfg.values()))
    s_max = float(
        bk["aktif_dtsen"] + bk["no_kip"] + bk["no_kks"] + max(bk["desil"].values())
        + bu["P1"]*4 + bu["P2"] + bu["P3"]*2 + bu["P4"]*3 + bu["P5"]*2 + bu["P6"]
        + max(km_cfg.values())
    )
    return s_min, max(s_max, s_min + 1.0)

def trapmf(x, a, b, c, d):
    x = np.asarray(x, dtype=float)
    y = np.zeros_like(x, dtype=float)
    if b > a:
        m = (x > a) & (x < b)
        y[m] = (x[m] - a) / (b - a)
    y[(x >= b) & (x <= c)] = 1.0
    if d > c:
        m = (x > c) & (x < d)
        y[m] = (d - x[m]) / (d - c)
    if d == c:
        y = np.where(x >= c, 1.0, y)
    return np.clip(y, 0.0, 1.0)

def trimf(x, a, b, c):
    return trapmf(x, a, b, b, c)

def centroid_defuzzify(c1, c2, c3, c4):
    u = np.linspace(0.0, 100.0, 501)
    agg = np.maximum.reduce([
        np.minimum(c1, trapmf(u,0,0,25,45)),
        np.minimum(c2, trimf(u,30,50,70)),
        np.minimum(c3, trimf(u,55,72,88)),
        np.minimum(c4, trapmf(u,75,88,100,100)),
    ])
    denom = float(np.trapezoid(agg, u))
    return 0.0 if denom == 0.0 else float(np.clip((np.trapezoid(u*agg, u)/denom)/100.0, 0.0, 1.0))

def skor_jarak_km(km, cfg):
    km_cfg = cfg.get("jarak_pusat_kota_km", {"gt_30":30,"21_30":25,"11_20":20,"5_10":15,"lt_5":10})
    km = float(pd.to_numeric(km, errors="coerce") or 15.0)
    if km > 30: return int(km_cfg["gt_30"])
    if km >= 21: return int(km_cfg["21_30"])
    if km >= 11: return int(km_cfg["11_20"])
    if km >= 5: return int(km_cfg["5_10"])
    return int(km_cfg["lt_5"])

def evaluate_applicant(row, cfg):
    bk, bu = cfg["bobot_khusus"], cfg["bobot_prioritas_umum"]
    gagal, alasan = False, []
    t_d = str(row.get("Aktif DTSEN","")).lower().strip()
    p_dtsen = bk["aktif_dtsen"] if ("aktif" in t_d and "tidak" not in t_d) else 0
    m = re.search(r"\d+", str(row.get("Desil DTSEN","")))
    p_desil = 0
    if m:
        d = int(m.group())
        if str(d) in bk["desil"]:
            p_desil = bk["desil"][str(d)]
        elif d >= 5:
            gagal = True
            alasan.append(f"Desil {d} (Gugur Administratif)")
    empty_vals = {"-","","0","nan","None","Tidak Diketahui","Tidak Ada"}
    p_kip = bk["no_kip"] if str(row.get("No. KIP","")).strip() not in empty_vals else 0
    p_kks = bk["no_kks"] if str(row.get("No. KKS","")).strip() not in empty_vals else 0
    p_pk = bu["P1"] if "belum" in str(row.get("Pekerjaan Ayah","")).lower() else bu["P4"]
    p_gh = bu["P1"] if "tidak berpenghasilan" in str(row.get("Penghasilan Ayah","")).lower() else bu["P3"]
    p_rumah = bu["P1"] if "menumpang" in str(row.get("Kepemilikan Rumah","")).lower() else bu["P3"]
    p_listrik = bu["P1"] if "tidak ada" in str(row.get("Sumber Listrik","")).lower() else bu["P4"]
    p_tanah = bu["P1"] if "0 m2" in str(row.get("Luas Tanah","")).lower() else bu["P3"]
    p_bang = bu["P1"] if "< 21" in str(row.get("Luas Bangunan","")).lower() else bu["P3"]
    p_air = bu["P1"] if any(w in str(row.get("Sumber Air","")).lower() for w in ["mata air","sungai"]) else bu["P3"]
    p_mck = bu["P1"] if "berbagi" in str(row.get("MCK","")).lower() else bu["P3"]
    p_pres = bu["P1"] if "nasional" in str(row.get("Prestasi Siswa","")).lower() else bu["P5"]
    p_tang = bu["P1"] if any(k in str(row.get("Jumlah Tanggungan","")) for k in [">6","6"]) else bu["P4"]
    km = float(pd.to_numeric(row.get("Jarak Pusat Kota (KM)",15.0), errors="coerce") or 15.0)
    p_km = skor_jarak_km(km, cfg)
    skor = p_dtsen+p_desil+p_kip+p_kks+p_pk+p_gh+p_rumah+p_listrik+p_tanah+p_bang+p_air+p_mck+p_pres+p_tang+p_km
    c1 = float(np.clip((p_dtsen+p_desil+p_kip+p_kks)/450.0, 0.0, 1.0))
    c2 = float(np.clip((p_pk+p_gh)/60.0, 0.0, 1.0))
    c3 = float(np.clip((p_rumah+p_listrik+p_tanah+p_bang+p_air+p_mck)/175.0, 0.0, 1.0))
    c4 = float(np.clip((p_pres+p_tang+p_km)/90.0, 0.0, 1.0))
    if gagal:
        idx_f, kat = 0.0, "GUGUR ADMINISTRATIF"
    else:
        idx_f = centroid_defuzzify(c1, c2, c3, c4)
        fm = cfg["fuzzy_membership"]
        kat = (
            "SANGAT LAYAK" if idx_f >= fm["sangat_layak_min"] else
            "LAYAK" if idx_f >= fm["layak_min"] else
            "DIPERTIMBANGKAN" if idx_f >= fm["dipertimbangkan_min"] else "KURANG LAYAK"
        )
    return {
        "Skor_Pakar": float(skor), "Indeks_Fuzzy": round(idx_f, 4), "Kategori_Keputusan": kat,
        "Flag_Gugur": gagal, "Keterangan": "; ".join(alasan) if alasan else "Memenuhi Syarat Administratif",
        "Detail_Poin": {
            "C1_DTSEN_KIP_KKS": p_dtsen+p_desil+p_kip+p_kks,
            "C2_Ekonomi_Ortu": p_pk+p_gh,
            "C3_Hunian_Sanitasi": p_rumah+p_listrik+p_tanah+p_bang+p_air+p_mck,
            "C4_Prestasi_Tanggungan_Jarak": p_pres+p_tang+p_km,
        },
    }

def rank_applicants_fair(df_in):
    df = df_in.copy()
    valid, invalid = df[~df["Flag_Gugur"]].copy(), df[df["Flag_Gugur"]].copy()
    if not valid.empty:
        valid = valid.sort_values(by=["Indeks_Fuzzy","Skor_Pakar","No_Pendaftaran"], ascending=[False,False,True])
        valid["Peringkat"] = valid["Indeks_Fuzzy"].rank(ascending=False, method="min").astype(int)
    if not invalid.empty:
        invalid["Peringkat"] = 0
        if "Kategori_Keputusan" in invalid.columns: invalid["Kategori_Keputusan"] = "GUGUR ADMINISTRATIF"
        if "Kategori_FDSS" in invalid.columns: invalid["Kategori_FDSS"] = "GUGUR ADMINISTRATIF"
    return pd.concat([valid, invalid], ignore_index=True).sort_values(by=["Flag_Gugur","Peringkat","Indeks_Fuzzy"], ascending=[True,True,False]).reset_index(drop=True)
