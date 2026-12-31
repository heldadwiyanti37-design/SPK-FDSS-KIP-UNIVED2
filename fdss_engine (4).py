"""Mesin pakar 15 kriteria + FDSS (fuzzifikasi, agregasi, defuzzifikasi centroid)."""
import copy, hashlib, hmac, json, os, re, sqlite3
from datetime import datetime
import numpy as np
import pandas as pd

P = {"P1": 30, "P2": 25, "P3": 20, "P4": 15, "P5": 10, "P6": 5}
DEFAULT = {
    "version": "4.0",
    "bobot_khusus": {"aktif_dtsen": 100, "no_kip": 100, "no_kks": 100,
                     "desil": {"1": 150, "2": 100, "3": 70, "4": 30}},
    "bobot_prioritas_umum": P,
    "batas_jarak_km": {"P1": 30, "P2": 20, "P3": 10, "P4": 5},  # P1-P3: lebih dari; P4: minimal
    "pengali": {"pekerjaan": 1.0, "penghasilan": 1.0, "jarak": 1.0},
    "fuzzy_membership": {"sangat_layak_min": 0.75, "layak_min": 0.55, "dipertimbangkan_min": 0.40},
}
# tingkat prioritas yang mungkin muncul di tiap kriteria: (tingkat, jumlah orang)
TIERS = {"pekerjaan": (6, 2), "penghasilan": (5, 2), "rumah": (4, 1), "listrik": (4, 1),
         "tanah": (5, 1), "bangunan": (5, 1), "air": (4, 1), "mck": (3, 1),
         "prestasi": (5, 1), "tanggungan": (6, 1), "jarak": (5, 1)}
DIMENSI = {"C1 Administrasi & Desil": ["dtsen", "desil", "kip", "kks"],
           "C2 Ekonomi Orang Tua": ["pekerjaan", "penghasilan"],
           "C3 Hunian & Sanitasi": ["rumah", "listrik", "tanah", "bangunan", "air", "mck"],
           "C4 Beban, Prestasi, Jarak": ["tanggungan", "prestasi", "jarak"]}
KOSONG = ["", "-", "0", "nan", "none", "tidak diketahui", "tidak ada"]

def load_cfg(path="rules_config.json"):
    if not os.path.exists(path):
        save_cfg(DEFAULT, path)
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    for k, v in DEFAULT.items():
        cfg.setdefault(k, copy.deepcopy(v))
    return cfg

def save_cfg(cfg, path="rules_config.json"):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=4)

def clean(df):
    df = df.copy()
    df.columns = [" ".join(str(c).split()) for c in df.columns]
    n_kosong = int(df.isna().sum().sum())
    for c in df.columns:
        if c in ("Jarak Pusat Kota (KM)",):
            continue
        s = df[c].fillna("Tidak Diketahui").astype(str).str.replace(r"\s+", " ", regex=True).str.strip()
        s = s.replace("", "Tidak Diketahui").str.replace("provensi", "Provinsi", case=False)
        if c not in ("No_Pendaftaran", "NIK", "Nama Siswa"):
            baku = s.groupby(s.str.lower()).agg(lambda x: x.mode().iloc[0])
            s = s.str.lower().map(baku)
        df[c] = s
    return df, n_kosong

def _pekerjaan(t, ibu):
    if "belum" in t or "tidak bekerja" in t or (ibu and "ibu rumah tangga" in t):
        return 1
    grup = [(2, "buruh|harian lepas|pembantu"),
            (3, "tukang|tabib|paraji|mekanik|sopir|pandai besi|penata|seniman|ustadz|mubaligh"),
            (4, "dagang|petani|pekebun|peternak|nelayan|perikanan|industri|konstruksi|transportasi"),
            (5, "guru|perawat|bidan|karyawan|swasta|honorer|tata usaha|operator|wartawan|pensiunan")]
    return next((n for n, pola in grup if re.search(pola, t)), 6)

def _penghasilan(t):
    if "tidak berpenghasilan" in t: return 1
    if "<" in t or "kurang" in t: return 2
    if "2.500.001" in t: return 4
    if "1.000.000" in t and "2.500.000" in t: return 3
    return 5

def _cocok(t, aturan, lain):
    return next((n for n, pola in aturan if re.search(pola, t)), lain)

def _jarak(v, t):
    try: km = float(str(v).replace(",", "."))
    except ValueError: return None
    if np.isnan(km): return None
    return 1 if km > t["P1"] else 2 if km > t["P2"] else 3 if km > t["P3"] else 4 if km >= t["P4"] else 5

def poin(row, cfg):
    g = lambda k: " ".join(str(row.get(k, "")).split()).lower()
    bk, bu, kali = cfg["bobot_khusus"], cfg["bobot_prioritas_umum"], cfg["pengali"]
    B = lambda n: bu[f"P{n}"]
    m = re.search(r"\d+", g("Desil DTSEN"))
    desil = int(m.group()) if m else None
    x = {"dtsen": bk["aktif_dtsen"] if g("Aktif DTSEN") == "aktif" else 0,
         "desil": bk["desil"].get(str(desil), 0),
         "kip": 0 if g("No. KIP") in KOSONG else bk["no_kip"],
         "kks": 0 if g("No. KKS") in KOSONG else bk["no_kks"]}
    x["pekerjaan"] = (B(_pekerjaan(g("Pekerjaan Ayah"), False)) + B(_pekerjaan(g("Pekerjaan Ibu"), True))) * kali["pekerjaan"]
    x["penghasilan"] = (B(_penghasilan(g("Penghasilan Ayah"))) + B(_penghasilan(g("Penghasilan Ibu")))) * kali["penghasilan"]
    x["rumah"] = B(_cocok(g("Kepemilikan Rumah"), [(1, "bebas sewa|menumpang"), (2, "kontrak|sewa"), (3, "milik sendiri")], 4))
    x["listrik"] = B(_cocok(g("Sumber Listrik"), [(1, "tidak ada"), (2, "menumpang"), (3, "genset|mandiri")], 4))
    # perbaikan bug baseline: "0 m2" juga cocok dengan "100 m2" dan "200 m2"
    x["tanah"] = B(_cocok(g("Luas Tanah"), [(1, r"tidak memiliki|\(0 m2|^0 m2"), (2, "< 50|sempit"), (3, "50-100|sederhana"), (4, "101-200|menengah")], 5))
    x["bangunan"] = B(_cocok(g("Luas Bangunan"), [(1, "< 21|sangat sempit|darurat"), (2, "21 - 36|21-36|kecil"), (3, "37-60|sederhana"), (4, "61-100|menengah")], 5))
    x["air"] = B(_cocok(g("Sumber Air"), [(1, "mata air|sungai|danau|waduk|hujan"), (2, "sumur gali|terlindung"), (3, "bor|pompa|isi ulang")], 4))
    x["mck"] = B(_cocok(g("MCK"), [(1, "berbagi"), (2, "diluar|di luar")], 3))
    x["prestasi"] = B(_cocok(g("Prestasi Siswa"), [(1, "nasional"), (2, "provinsi|provensi"), (3, "kabupaten|kota"), (4, "tingkat sekolah")], 5))
    t = re.search(r"\d+", g("Jumlah Tanggungan"))
    n = int(t.group()) if t else 1
    x["tanggungan"] = B(1 if n >= 6 else {5: 2, 4: 3, 3: 4, 2: 5}.get(n, 6))
    j = _jarak(row.get("Jarak Pusat Kota (KM)"), cfg["batas_jarak_km"])
    x["jarak"] = 0 if j is None else B(j) * kali["jarak"]
    return x, desil

def batas(cfg):
    """(min, max) poin tiap kriteria, dibaca langsung dari cfg."""
    bk, bu = cfg["bobot_khusus"], cfg["bobot_prioritas_umum"]
    b = {"dtsen": (0, bk["aktif_dtsen"]), "kip": (0, bk["no_kip"]), "kks": (0, bk["no_kks"]),
         "desil": (min(bk["desil"].values()), max(bk["desil"].values()))}
    for k, (tingkat, orang) in TIERS.items():
        v = [bu[f"P{i}"] for i in range(1, tingkat + 1)]
        f = orang * cfg["pengali"].get(k, 1.0)
        b[k] = (min(v) * f, max(v) * f)
    return b

def trap(x, a, b, c, d):
    x = np.asarray(x, float)
    naik = np.ones_like(x) if a == b else (x - a) / (b - a)
    turun = np.ones_like(x) if c == d else (d - x) / (d - c)
    return np.clip(np.minimum(naik, turun), 0, 1)

SET = [(0, 0, .2, .45), (.25, .5, .5, .75), (.55, .8, 1, 1)]  # rendah, sedang (segitiga), tinggi
Z = np.linspace(0, 1, 1001)

def _centroid(mu):
    return float((Z * mu).sum() / mu.sum())

LO, HI = _centroid(trap(Z, *SET[0])), _centroid(trap(Z, *SET[2]))

def evaluate(row, cfg):
    x, desil = poin(row, cfg)
    b = batas(cfg)
    derajat, bobot, dim = [], [], {}
    for nama, ks in DIMENSI.items():
        lo, hi = sum(b[k][0] for k in ks), sum(b[k][1] for k in ks)
        u = float(np.clip((sum(x[k] for k in ks) - lo) / ((hi - lo) or 1), 0, 1))
        dim[nama] = round(u, 4)
        derajat.append([float(trap(u, *s)) for s in SET])
        bobot.append(hi)
    aktivasi = np.average(derajat, axis=0, weights=bobot)
    mu = np.max([np.minimum(a, trap(Z, *s)) for a, s in zip(aktivasi, SET)], axis=0)
    idx = float(np.clip((_centroid(mu) - LO) / (HI - LO), 0, 1))
    gugur = desil is not None and desil >= 5
    fm = cfg["fuzzy_membership"]
    if gugur: idx, kat = 0.0, "GUGUR ADMINISTRATIF"
    elif idx >= fm["sangat_layak_min"]: kat = "SANGAT LAYAK"
    elif idx >= fm["layak_min"]: kat = "LAYAK"
    elif idx >= fm["dipertimbangkan_min"]: kat = "DIPERTIMBANGKAN"
    else: kat = "KURANG LAYAK"
    ket = f"Desil {desil} tidak memenuhi syarat" if gugur else ("Desil perlu diverifikasi" if desil is None else "Memenuhi syarat")
    return {"Skor_Pakar": sum(x.values()), "Indeks_Fuzzy": round(idx, 4), "Kategori": kat,
            "Flag_Gugur": gugur, "Keterangan": ket, "Poin": x, "Dimensi": dim}

def rank_df(df, cfg):
    hasil = pd.DataFrame([evaluate(r, cfg) for r in df.to_dict("records")], index=df.index)
    out = df.join(hasil)
    ok = ~out["Flag_Gugur"]
    kunci = (out["Indeks_Fuzzy"] * 10000).round() * 100000 + out["Skor_Pakar"]
    out["Peringkat"] = kunci[ok].rank(ascending=False, method="min").reindex(out.index).astype("Int64")
    return out.sort_values(["Flag_Gugur", "Peringkat"])

# ---------- Database SQLite (5 tabel, WAL) ----------
def connect(db):
    c = sqlite3.connect(db, timeout=30)
    c.execute("PRAGMA journal_mode=WAL")
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(username TEXT PRIMARY KEY, password_hash TEXT, nama TEXT, role TEXT);
    CREATE TABLE IF NOT EXISTS calon_pendaftar(no_pendaftaran TEXT PRIMARY KEY, data_json TEXT, status_verifikasi TEXT, updated_at TEXT);
    CREATE TABLE IF NOT EXISTS hasil_evaluasi_fdss(no_pendaftaran TEXT PRIMARY KEY, skor REAL, indeks REAL, kategori TEXT, keterangan TEXT, cfg_hash TEXT, evaluated_at TEXT);
    CREATE TABLE IF NOT EXISTS calon_penerima(no_pendaftaran TEXT PRIMARY KEY, nama TEXT, indeks REAL, oleh TEXT, tanggal TEXT);
    CREATE TABLE IF NOT EXISTS penetapan_final(no_pendaftaran TEXT PRIMARY KEY, nomor_sk TEXT, nama TEXT, indeks REAL, tanggal TEXT);
    """)
    return c

now = lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S")
cfg_hash = lambda cfg: hashlib.md5(json.dumps(cfg, sort_keys=True).encode()).hexdigest()

def save_applicant(c, no, data, cfg, status="Menunggu Verifikasi"):
    r = evaluate(data, cfg)
    c.execute("INSERT OR REPLACE INTO calon_pendaftar VALUES(?,?,?,?)", (no, json.dumps(data, default=str), status, now()))
    c.execute("INSERT OR REPLACE INTO hasil_evaluasi_fdss VALUES(?,?,?,?,?,?,?)",
              (no, r["Skor_Pakar"], r["Indeks_Fuzzy"], r["Kategori"], r["Keterangan"], cfg_hash(cfg), now()))
    if r["Flag_Gugur"] or status != "Terverifikasi":
        c.execute("DELETE FROM calon_penerima WHERE no_pendaftaran=?", (no,))
    return r

def reevaluate(c, cfg, force=False):
    basi = c.execute("SELECT p.no_pendaftaran,p.data_json,p.status_verifikasi FROM calon_pendaftar p JOIN hasil_evaluasi_fdss h USING(no_pendaftaran) WHERE ? OR h.cfg_hash<>?",
                     (force, cfg_hash(cfg))).fetchall()
    for no, data, status in basi:
        r = save_applicant(c, no, json.loads(data), cfg, status)
        c.execute("UPDATE calon_penerima SET indeks=? WHERE no_pendaftaran=?", (r["Indeks_Fuzzy"], no))
    c.commit()
    return len(basi)

def hash_pwd(p, salt=None):
    salt = salt or os.urandom(16)
    return salt.hex() + "$" + hashlib.pbkdf2_hmac("sha256", p.encode(), salt, 200_000).hex()

def verify_pwd(p, h):
    return hmac.compare_digest(hash_pwd(p, bytes.fromhex(h.split("$")[0])), h)
