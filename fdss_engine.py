import json, re
import numpy as np
import pandas as pd

def load_rules(config_path='rules_config.json'):
    with open(config_path,'r',encoding='utf-8') as fp: return json.load(fp)

def compute_dynamic_score_bounds(cfg):
    bk, bu = cfg['bobot_khusus'], cfg['bobot_prioritas_umum']
    km = cfg['jarak_pusat_kota_km']
    s_min = float(min(bu.values()) * 12 + min(km.values()))
    max_d = max(bk['desil'].values()) if bk.get('desil') else 0
    s_max = float(bk['aktif_dtsen'] + bk['no_kip'] + bk['no_kks'] + max_d + bu['P1']*4 + bu['P2'] + bu['P3']*2 + bu['P4']*3 + bu['P5']*2 + bu['P6'] + max(km.values()))
    return s_min, max(s_max, s_min + 1.0)


def trapmf(x, a, b, c, d):
    x = np.asarray(x, dtype=float); y = np.zeros_like(x)
    if b > a: m = (x > a) & (x < b); y[m] = (x[m] - a) / (b - a)
    y[(x >= b) & (x <= c)] = 1.0
    if d > c: m = (x > c) & (x < d); y[m] = (d - x[m]) / (d - c)
    if d == c: y = np.where(x >= c, 1.0, y)
    return np.clip(y, 0.0, 1.0)


def trimf(x, a, b, c): return trapmf(x, a, b, b, c)


def centroid_defuzzify(c1, c2, c3, c4):
    u = np.linspace(0.0, 100.0, 501)
    agg = np.maximum.reduce([
        np.minimum(c1, trapmf(u, 0, 0, 25, 45)),
        np.minimum(c2, trimf(u, 30, 50, 70)),
        np.minimum(c3, trimf(u, 55, 72, 88)),
        np.minimum(c4, trapmf(u, 75, 88, 100, 100)),
    ])
    denom = float(np.trapezoid(agg, u))
    return 0.0 if denom == 0.0 else float(np.clip((np.trapezoid(u * agg, u) / denom) / 100.0, 0.0, 1.0))


def skor_jarak_km(km_val, cfg):
    km = cfg['jarak_pusat_kota_km']; v = float(km_val)
    if v > 30: return int(km['gt_30'])
    if v >= 21: return int(km['21_30'])
    if v >= 11: return int(km['11_20'])
    if v >= 5:  return int(km['5_10'])
    return int(km['lt_5'])


def evaluate_applicant(row, cfg):
    bk, bu = cfg['bobot_khusus'], cfg['bobot_prioritas_umum']
    gugur, alasan = False, []
    aktif = str(row.get('Aktif DTSEN', '')).lower().strip()
    p_dtsen = bk['aktif_dtsen'] if ('aktif' in aktif and 'tidak' not in aktif) else 0
    m = re.search(r'\d+', str(row.get('Desil DTSEN', ''))); p_desil = 0
    if m:
        d = int(m.group())
        if str(d) in bk['desil']: p_desil = bk['desil'][str(d)]
        elif d >= 5: gugur = True; alasan.append(f"Desil {d} (GUGUR ADMINISTRATIF)")
    p_kip = bk['no_kip'] if str(row.get('No. KIP', '-')).strip() not in ['-','','0','nan','None','Tidak Diketahui','Tidak Ada'] else 0
    p_kks = bk['no_kks'] if str(row.get('No. KKS', '-')).strip() not in ['-','','0','nan','None','Tidak Diketahui','Tidak Ada'] else 0
    p_kerja = (bu['P1'] if 'belum' in str(row.get('Pekerjaan Ayah','')).lower() else bu['P4']) + (bu['P1'] if 'rumah tangga' in str(row.get('Pekerjaan Ibu','')).lower() else bu['P4'])
    p_gaji = (bu['P1'] if 'tidak berpenghasilan' in str(row.get('Penghasilan Ayah','')).lower() else bu['P4']) + (bu['P1'] if 'tidak berpenghasilan' in str(row.get('Penghasilan Ibu','')).lower() else bu['P4'])
    p_hunian = sum([
        bu['P1'] if any(w in str(row.get('Kepemilikan Rumah','')).lower() for w in ['bebas sewa','menumpang']) else bu['P3'],
        bu['P1'] if 'tidak ada' in str(row.get('Sumber Listrik','')).lower() else bu['P4'],
        bu['P1'] if '0 m2' in str(row.get('Luas Tanah','')).lower() else bu['P3'],
        bu['P1'] if '< 21' in str(row.get('Luas Bangunan','')).lower() else bu['P3'],
        bu['P1'] if any(w in str(row.get('Sumber Air','')).lower() for w in ['mata air','sungai','hujan']) else bu['P3'],
        bu['P1'] if 'berbagi' in str(row.get('MCK','')).lower() else bu['P3'],
    ])
    prest = str(row.get('Prestasi Siswa','')).lower()
    p_pres = bu['P1'] if 'nasional' in prest else (bu['P2'] if 'provinsi' in prest else bu['P5'])
    p_tang = bu['P1'] if any(k in str(row.get('Jumlah Tanggungan','')) for k in ['>6','6']) else bu['P4']
    p_km = skor_jarak_km(row.get('Jarak Pusat Kota (KM)', 15.0), cfg)
    c1, c2, c3, c4 = p_dtsen+p_desil+p_kip+p_kks, p_kerja+p_gaji, p_hunian, p_pres+p_tang+p_km
    skor = float(c1+c2+c3+c4)
    if gugur: idx_f, kat = 0.0, 'GUGUR ADMINISTRATIF'
    else:
        idx_f = centroid_defuzzify(np.clip(c1/450.0,0,1), np.clip(c2/120.0,0,1), np.clip(c3/175.0,0,1), np.clip(c4/90.0,0,1))
        fm = cfg['fuzzy_membership']
        kat = 'SANGAT LAYAK' if idx_f>=fm['sangat_layak_min'] else ('LAYAK' if idx_f>=fm['layak_min'] else ('DIPERTIMBANGKAN' if idx_f>=fm['dipertimbangkan_min'] else 'KURANG LAYAK'))
    return {"Skor_Pakar": skor, "Indeks_Fuzzy": round(idx_f,4), "Kategori_Keputusan": kat, "Flag_Gugur": gugur, "Keterangan": "; ".join(alasan) or "Memenuhi Syarat", "Detail_Poin": {"C1_DTSEN_KIP_KKS":c1,"C2_Ekonomi_Ortu":c2,"C3_Hunian_Sanitasi":c3,"C4_Prestasi_Tanggungan_Jarak":c4}}


def rank_applicants_fair(df_in):
    df = df_in.copy(); valid, invalid = df[~df['Flag_Gugur']].copy(), df[df['Flag_Gugur']].copy()
    if not valid.empty:
        valid = valid.sort_values(by=['Indeks_Fuzzy','Skor_Pakar','No_Pendaftaran'], ascending=[False,False,True])
        valid['Peringkat'] = valid['Indeks_Fuzzy'].rank(ascending=False, method='min').astype(int)
    if not invalid.empty:
        invalid['Peringkat'] = 0; invalid['Kategori_FDSS'] = 'GUGUR ADMINISTRATIF'
    return pd.concat([valid, invalid], ignore_index=True).reset_index(drop=True)
