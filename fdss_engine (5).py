import json
import re
import sqlite3
from datetime import datetime
import numpy as np
import pandas as pd


def load_rules(config_path="rules_config.json") -> dict:
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)


def compute_dynamic_bounds(cfg: dict) -> tuple[float, float]:
    bk = cfg["bobot_khusus"]
    bu = cfg["bobot_prioritas_umum"]
    jk = cfg.get("jarak_pusat_kota_km", {"p1_gt_30": 30, "p5_lt_5": 10})
    desil_vals = [float(v) for v in bk.get("desil", {}).values()]
    p_vals = [float(v) for v in bu.values()]
    skor_min = (min(desil_vals) if desil_vals else 0.0) + 12 * min(p_vals) + float(jk.get("p5_lt_5", 10))
    skor_max = (
        float(bk["aktif_dtsen"])
        + (max(desil_vals) if desil_vals else 0.0)
        + float(bk["no_kip"])
        + float(bk["no_kks"])
        + 12 * max(p_vals)
        + float(jk.get("p1_gt_30", 30))
    )
    return float(skor_min), float(skor_max)


def profile_and_clean_df(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    out = df.copy()
    nan_counts = out.isna().sum().to_dict()
    for col in out.select_dtypes(include=["object", "string"]).columns:
        out[col] = (
            out[col]
            .astype("string")
            .str.replace(r"\s+", " ", regex=True)
            .str.strip()
            .replace({"": pd.NA, "nan": pd.NA, "None": pd.NA, "provensi": "Provinsi", "Provensi": "Provinsi"})
            .fillna("Tidak Diketahui")
        )
    if "Jarak Pusat Kota (KM)" not in out.columns:
        out["Jarak Pusat Kota (KM)"] = 15.0
    out["Jarak Pusat Kota (KM)"] = pd.to_numeric(out["Jarak Pusat Kota (KM)"], errors="coerce").fillna(15.0).clip(1.0, 60.0)
    return out, {
        "rows": int(len(out)),
        "nan_total": int(sum(nan_counts.values())),
        "nan_per_col": nan_counts,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def _trapmf(x, a, b, c, d):
    y = np.zeros_like(x, dtype=float)
    if b > a:
        m = (x > a) & (x < b)
        y[m] = (x[m] - a) / (b - a)
    y[(x >= b) & (x <= c)] = 1.0
    if d > c:
        m = (x > c) & (x < d)
        y[m] = (d - x[m]) / (d - c)
    if d == c:
        y[x >= c] = 1.0
    return np.clip(y, 0.0, 1.0)


def _trimf(x, a, b, c):
    return _trapmf(x, a, b, b, c)


def _score_jarak(km: float, cfg: dict) -> float:
    jk = cfg.get("jarak_pusat_kota_km", {})
    if km > 30:
        return float(jk.get("p1_gt_30", 30))
    if km >= 21:
        return float(jk.get("p2_21_30", 25))
    if km >= 11:
        return float(jk.get("p3_11_20", 20))
    if km >= 5:
        return float(jk.get("p4_5_10", 15))
    return float(jk.get("p5_lt_5", 10))


def evaluate_applicant(row, cfg: dict, mult: dict | None = None) -> dict:
    mult = mult or {"penghasilan_mult": 1.0, "kip_kks_mult": 1.0, "jarak_mult": 1.0}
    bk, bu = cfg["bobot_khusus"], cfg["bobot_prioritas_umum"]
    gagal, alasan = False, []

    def g(k1, k2, default=""):
        if k1 in row and pd.notna(row[k1]):
            return row[k1]
        if k2 in row and pd.notna(row[k2]):
            return row[k2]
        return default

    t_dtsen = str(g("Aktif DTSEN", "aktif_dtsen")).lower().strip()
    c1 = float(bk["aktif_dtsen"]) if ("aktif" in t_dtsen and "tidak" not in t_dtsen) else 0.0
    m = re.search(r"\d+", str(g("Desil DTSEN", "desil_dtsen")))
    d_score = 0.0
    if m:
        d = int(m.group())
        if str(d) in bk["desil"]:
            d_score = float(bk["desil"][str(d)])
        elif d >= 5:
            gagal = True
            alasan.append(f"Desil {d} (Veto 5-10)")

    kip = float(bk["no_kip"]) * mult["kip_kks_mult"] if str(g("No. KIP", "no_kip")).strip() not in ["-", "", "0", "nan", "None", "Tidak Diketahui"] else 0.0
    kks = float(bk["no_kks"]) * mult["kip_kks_mult"] if str(g("No. KKS", "no_kks")).strip() not in ["-", "", "0", "nan", "None", "Tidak Diketahui"] else 0.0
    c1_tot = c1 + d_score + kip + kks

    def kerja_pts(v, is_ibu=False):
        s = str(v).lower().strip()
        if "belum" in s or "tidak bekerja" in s or (is_ibu and "ibu rumah tangga" in s):
            return bu["P1"]
        if any(k in s for k in ["buruh", "harian lepas", "pembantu"]):
            return bu["P2"]
        if any(k in s for k in ["tukang", "mekanik", "sopir", "penata", "seniman", "ustadz"]):
            return bu["P3"]
        if any(k in s for k in ["pedagang", "petani", "pekebun", "nelayan"]):
            return bu["P4"]
        if any(k in s for k in ["guru", "bidan", "karyawan", "honorer", "pensiunan"]):
            return bu["P5"]
        return bu["P6"]

    def gaji_pts(v):
        s = str(v).lower().strip()
        if "tidak berpenghasilan" in s:
            return bu["P1"]
        if "<" in s or "kurang" in s:
            return bu["P2"]
        if "1.000.000" in s and "2.500.000" in s:
            return bu["P3"]
        if "2.500.001" in s:
            return bu["P4"]
        return bu["P5"]

    c2_tot = float(
        (kerja_pts(g("Pekerjaan Ayah", "pekerjaan_ayah"), False)
         + kerja_pts(g("Pekerjaan Ibu", "pekerjaan_ibu"), True)
         + gaji_pts(g("Penghasilan Ayah", "penghasilan_ayah"))
         + gaji_pts(g("Penghasilan Ibu", "penghasilan_ibu"))) * mult["penghasilan_mult"]
    )

    rumah_s = str(g("Kepemilikan Rumah", "kepemilikan_rumah")).lower()
    rumah = bu["P1"] if ("menumpang" in rumah_s or "bebas sewa" in rumah_s) else (bu["P2"] if ("kontrak" in rumah_s or "sewa" in rumah_s) else bu["P3"])
    listrik_s = str(g("Sumber Listrik", "sumber_listrik")).lower()
    listrik = bu["P1"] if "tidak ada" in listrik_s else (bu["P2"] if "menumpang" in listrik_s else bu["P4"])
    tanah_s = str(g("Luas Tanah", "luas_tanah")).lower()
    tanah = bu["P1"] if "0 m2" in tanah_s else (bu["P2"] if "< 50" in tanah_s else bu["P3"])
    bang_s = str(g("Luas Bangunan", "luas_bangunan")).lower()
    bang = bu["P1"] if "< 21" in bang_s else (bu["P2"] if "21" in bang_s and "36" in bang_s else bu["P3"])
    air_s = str(g("Sumber Air", "sumber_air")).lower()
    air = bu["P1"] if any(w in air_s for w in ["mata air", "sungai", "hujan"]) else (bu["P2"] if "sumur gali" in air_s else bu["P4"])
    mck_s = str(g("MCK", "mck")).lower()
    mck = bu["P1"] if "berbagi" in mck_s else (bu["P2"] if "diluar" in mck_s else bu["P3"])
    c3_tot = float(rumah + listrik + tanah + bang + air + mck)

    pres_s = str(g("Prestasi Siswa", "prestasi_siswa")).lower()
    pres = bu["P1"] if "nasional" in pres_s else (bu["P2"] if "prov" in pres_s else (bu["P3"] if "kabupaten" in pres_s or "kota" in pres_s else bu["P4"]))
    tang_s = str(g("Jumlah Tanggungan", "jumlah_tanggungan"))
    tang = bu["P1"] if "6" in tang_s else (bu["P2"] if "5" in tang_s else (bu["P3"] if "4" in tang_s else bu["P4"]))
    km_raw = g("Jarak Pusat Kota (KM)", "jarak_pusat_kota_km", 15.0)
    km_val = float(pd.to_numeric(km_raw, errors="coerce") if not isinstance(km_raw, (int, float)) else km_raw or 15.0)
    jarak = _score_jarak(km_val, cfg) * mult["jarak_mult"]
    c4_tot = float(pres + tang + jarak)

    skor = c1_tot + c2_tot + c3_tot + c4_tot
    s_min, s_max = compute_dynamic_bounds(cfg)
    detail = {
        "C1_DTSEN": round(c1_tot, 2),
        "C2_Ekonomi": round(c2_tot, 2),
        "C3_Hunian": round(c3_tot, 2),
        "C4_Tanggungan_Prestasi_Jarak": round(c4_tot, 2),
    }

    if gagal:
        idx_fuzzy, kat = 0.0, "TIDAK MEMENUHI SYARAT"
    else:
        u = np.linspace(0.0, 1.0, 201)
        f1 = float(np.clip(c1_tot / max(float(bk["aktif_dtsen"]) + 150.0 + (float(bk["no_kip"]) + float(bk["no_kks"])) * max(mult["kip_kks_mult"], 1.0), 1.0), 0.0, 1.0))
        f2 = float(np.clip(c2_tot / max(4 * float(bu["P1"]) * max(mult["penghasilan_mult"], 1.0), 1.0), 0.0, 1.0))
        f3 = float(np.clip(c3_tot / max(6 * float(bu["P1"]), 1.0), 0.0, 1.0))
        f4 = float(np.clip(c4_tot / max(2 * float(bu["P1"]) + 30.0 * max(mult["jarak_mult"], 1.0), 1.0), 0.0, 1.0))
        agg = np.maximum.reduce([
            np.minimum(min(f1, np.mean([f2, f3, f4])), _trapmf(u, 0.70, 0.82, 1.0, 1.0)),
            np.minimum(min(np.mean([f1, f2]), np.mean([f3, f4])), _trimf(u, 0.50, 0.68, 0.84)),
            np.minimum(min(0.85, np.mean([f1, f2, f3, f4])), _trimf(u, 0.30, 0.48, 0.65)),
        ])
        centroid = float(np.sum(u * agg) / np.sum(agg)) if np.sum(agg) > 1e-12 else 0.0
        lin = float(np.clip((skor - s_min) / max(s_max - s_min, 1e-6), 0.0, 1.0))
        idx_fuzzy = round(0.7 * centroid + 0.3 * lin, 4)
        fm = cfg["fuzzy_membership"]
        kat = (
            "SANGAT LAYAK" if idx_fuzzy >= fm["sangat_layak_min"]
            else ("LAYAK" if idx_fuzzy >= fm["layak_min"]
            else ("DIPERTIMBANGKAN" if idx_fuzzy >= fm["dipertimbangkan_min"] else "KURANG LAYAK"))
        )

    return {
        "Skor_Pakar": round(skor, 2),
        "Indeks_Fuzzy": idx_fuzzy,
        "Kategori_Keputusan": kat,
        "Flag_Gugur": gagal,
        "Keterangan": "; ".join(alasan) if alasan else "Memenuhi Syarat Administratif",
        "Detail_Poin": detail,
    }


def rank_candidates_with_tie_break(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["Status_Administratif"] = np.where(out["Flag_Gugur"], "GUGUR ADMINISTRATIF", "VALID")
    out["Peringkat"] = 0
    valid_idx = out.index[~out["Flag_Gugur"].astype(bool)]
    if len(valid_idx) > 0:
        keys = list(zip(out.loc[valid_idx, "Indeks_Fuzzy"], out.loc[valid_idx, "Skor_Pakar"]))
        out.loc[valid_idx, "Peringkat"] = pd.Series(keys, index=valid_idx).rank(method="min", ascending=False).astype(int)
    return out.sort_values(by=["Flag_Gugur", "Peringkat", "Indeks_Fuzzy", "Skor_Pakar"], ascending=[True, True, False, False]).reset_index(drop=True)


def compute_saw_scores(df: pd.DataFrame) -> pd.Series:
    s = pd.to_numeric(df["Skor_Pakar"], errors="coerce").fillna(0.0)
    j = pd.to_numeric(df.get("Jarak Pusat Kota (KM)", 0.0), errors="coerce").fillna(0.0)
    saw = np.where(df["Flag_Gugur"], 0.0, 0.85 * (s / max(float(s.max()), 1e-6)) + 0.15 * (j / max(float(j.max()), 1e-6)))
    return pd.Series(np.round(saw, 4), index=df.index)


def batch_reevaluate_sqlite(db_path: str, cfg: dict, actor: str = "admin") -> int:
    conn = sqlite3.connect(db_path, timeout=30)
    conn.execute("PRAGMA journal_mode=WAL;")
    df_p = pd.read_sql_query("SELECT * FROM calon_pendaftar", conn)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur = conn.cursor()
    for _, row in df_p.iterrows():
        res = evaluate_applicant(row, cfg)
        cur.execute(
            """
            INSERT OR REPLACE INTO hasil_evaluasi_fdss
            (no_pendaftaran, skor_pakar, indeks_fuzzy, kategori_keputusan, flag_gugur, keterangan, rincian_json, evaluated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (row["no_pendaftaran"], res["Skor_Pakar"], res["Indeks_Fuzzy"], res["Kategori_Keputusan"], int(res["Flag_Gugur"]), f"{res['Keterangan']} [{actor}]", json.dumps(res["Detail_Poin"]), now_str),
        )
    conn.commit()
    conn.close()
    return len(df_p)
