import os, json, shutil, sqlite3, hashlib
from datetime import datetime
import pandas as pd
import streamlit as st
import plotly.express as px
from fdss_engine import load_rules, evaluate_applicant

st.set_page_config(page_title="SPK KIP Kuliah - UNILED", page_icon="🎓", layout="wide")
BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE, "data_kip_persisten.db")
CFG_PATH = os.path.join(BASE, "rules_config.json")
BAK_DIR = os.path.join(BASE, "backup_otomatis")
os.makedirs(BAK_DIR, exist_ok=True)

def mask_nik(nik):
    s = str(nik or "")
    return s[:4] + "********" + s[-4:] if len(s) >= 8 else "****"

def verify_pwd(pw, stored):
    if "$" not in (stored or ""): return False
    salt, digest = stored.split("$", 1)
    return hashlib.sha256(f"{salt}:{pw}".encode()).hexdigest() == digest

def conn_wal():
    c = sqlite3.connect(DB_PATH)
    c.execute("PRAGMA journal_mode=WAL;")
    return c

def login_gate(roles, key):
    if st.session_state.get(key):
        if st.sidebar.button("Logout", key=f"lo_{key}"):
            del st.session_state[key]; st.rerun()
        return True
    with st.form(f"f_{key}"):
        u = st.text_input("Username")
        p = st.text_input("Password", type="password")
        if st.form_submit_button("Masuk"):
            c = conn_wal()
            row = c.execute("SELECT password_hash, role, nama_lengkap FROM users WHERE username=?", (u.strip(),)).fetchone()
            c.close()
            if row and verify_pwd(p, row[0]) and row[1] in roles:
                st.session_state[key] = {"role": row[1], "nama": row[2]}; st.rerun()
            st.error("Login gagal.")
    return False

cfg = load_rules(CFG_PATH)
c = conn_wal()
df = pd.read_sql_query("""
    SELECT p.*, h.skor_pakar, h.indeks_fuzzy, h.kategori_keputusan, h.flag_gugur, h.peringkat, h.keterangan
    FROM calon_pendaftar p JOIN hasil_evaluasi_fdss h ON p.no_pendaftaran=h.no_pendaftaran
    ORDER BY h.flag_gugur ASC, h.peringkat ASC
""", c)
c.close()

st.markdown('<div style="background:linear-gradient(90deg,#7F1D1D,#DC2626);color:#fff;padding:1.1rem 1.5rem;border-radius:10px;"><h3>🎓 SPK KIP Kuliah — Universitas Lembah Dempo (FDSS 15 Kriteria)</h3></div>', unsafe_allow_html=True)
portal = st.sidebar.radio("Pilih Portal:", ["1. Publik", "2. Calon Pendaftar", "3. Operator", "4. Administrator"])

if portal == "1. Publik":
    k1, k2, k3 = st.columns(3)
    k1.metric("Total Pendaftar", len(df))
    k2.metric("Sangat Layak", int((df["kategori_keputusan"] == "SANGAT LAYAK").sum()))
    k3.metric("Gugur Administratif", int((df["flag_gugur"] == 1).sum()))
    st.plotly_chart(px.histogram(df, x="kategori_keputusan", color="kategori_keputusan", title="Distribusi Keputusan FDSS"), use_container_width=True)
    no_cari = st.text_input("Cari Status Berdasarkan No. Pendaftaran")
    view = df.copy()
    view["NIK_Masked"] = view["nik"].apply(mask_nik)
    if no_cari.strip():
        view = view[view["no_pendaftaran"].str.contains(no_cari.strip(), case=False, na=False)]
    st.dataframe(view[["peringkat","no_pendaftaran","nama_siswa","NIK_Masked","prodi","indeks_fuzzy","kategori_keputusan"]], use_container_width=True)

elif portal == "2. Calon Pendaftar":
    with st.form("form_daftar"):
        no_p = st.text_input("No. Pendaftaran", f"KIP2026-{len(df)+1:04d}")
        nama = st.text_input("Nama Siswa", "Mahasiswa Baru")
        prodi = st.selectbox("Prodi", ["Informatika","Sistem Informasi","Manajemen","Akuntansi","Bisnis Digital"])
        desil = st.selectbox("Desil DTSEN", ["Desil 1","Desil 2","Desil 3","Desil 4","Desil 5","Desil 7"])
        jarak = st.slider("Jarak Pusat Kota (KM)", 1.0, 60.0, 18.0)
        if st.form_submit_button("Hitung Real-Time & Simpan"):
            rec = {"Aktif DTSEN":"Aktif","Desil DTSEN":desil,"No. KIP":"-","No. KKS":"-",
                   "Pekerjaan Ayah":"Petani / Pekebun","Pekerjaan Ibu":"Ibu Rumah Tangga",
                   "Penghasilan Ayah":"< Rp 1.000.000 / bulan","Penghasilan Ibu":"Tidak Berpenghasilan",
                   "Kepemilikan Rumah":"Milik Sendiri","Sumber Listrik":"PLN","Luas Tanah":"Sederhana (50-100 M2)",
                   "Luas Bangunan":"Sederhana (37-60 M2)","Sumber Air":"Sumur Gali Terlindung","MCK":"Berbagi Pakai",
                   "Prestasi Siswa":"Tidak Ada Prestasi","Jumlah Tanggungan":"4","Jarak Pusat Kota (KM)":jarak}
            skor, idx_f, kat, veto, ket, rincian = evaluate_applicant(rec, cfg)
            now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            c = conn_wal()
            c.execute("INSERT OR REPLACE INTO calon_pendaftar VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?, '', ?)",
                      (no_p,"1672010000000000",nama,"Mandiri",prodi,"Aktif",desil,"-","-","Petani / Pekebun","Ibu Rumah Tangga","< Rp 1.000.000 / bulan","Tidak Berpenghasilan","Milik Sendiri","PLN","Sederhana (50-100 M2)","Sederhana (37-60 M2)","Sumur Gali Terlindung","Berbagi Pakai","Tidak Ada Prestasi","4",jarak,"Menunggu Verifikasi",now_s))
            c.execute("INSERT OR REPLACE INTO hasil_evaluasi_fdss (no_pendaftaran,skor_pakar,indeks_fuzzy,kategori_keputusan,flag_gugur,peringkat,keterangan,rincian_json,evaluated_at) VALUES (?,?,?,?,?,0,?,?,?)",
                      (no_p,skor,idx_f,kat,veto,ket,rincian,now_s))
            c.commit(); c.close()
            st.success(f"Tersimpan! Kategori: {kat} (Indeks Fuzzy: {idx_f})")

elif portal == "3. Operator":
    if login_gate(["operator","admin"], "auth_op"):
        ambang = st.slider("Simulasi What-If: Ambang Batas Sangat Layak", 0.50, 0.95, float(cfg["fuzzy_membership"]["sangat_layak_min"]), 0.01)
        lolos = df[(df["flag_gugur"] == 0) & (df["indeks_fuzzy"] >= ambang)]
        st.info(f"Jumlah mahasiswa lolos kuota (non-veto & Indeks Fuzzy >= {ambang:.2f}): **{len(lolos)}**")
        if st.button("Ekspor Nominasi ke Tabel calon_penerima"):
            now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            c = conn_wal()
            for _, r in lolos.iterrows():
                c.execute("INSERT OR REPLACE INTO calon_penerima (no_pendaftaran,nama_siswa,prodi,indeks_fuzzy,peringkat_prodi,diverifikasi_oleh,tanggal_nominasi,status_rekomendasi) VALUES (?,?,?,?,?,?,?,'Direkomendasikan')",
                          (r["no_pendaftaran"],r["nama_siswa"],r["prodi"],float(r["indeks_fuzzy"]),int(r["peringkat"]),"operator",now_s))
            c.commit(); c.close()
            st.success("Nominasi berhasil disimpan.")
        st.dataframe(df, use_container_width=True)

elif portal == "4. Administrator":
    if login_gate(["admin"], "auth_adm"):
        p1_baru = st.number_input("Bobot P1", 10, 100, int(cfg["bobot_prioritas_umum"]["P1"]))
        no_sk = st.text_input("Nomor SK Final", "SK/042/UNIVED-KIP/2026")
        if st.button("Auto-Backup, Simpan Bobot & Batch Re-Evaluation"):
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            shutil.copy2(CFG_PATH, os.path.join(BAK_DIR, f"{ts}_rules_config.json"))
            shutil.copy2(DB_PATH, os.path.join(BAK_DIR, f"{ts}_data_kip_persisten.db"))
            cfg["bobot_prioritas_umum"]["P1"] = int(p1_baru)
            cfg["last_updated"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            with open(CFG_PATH, "w", encoding="utf-8") as f: json.dump(cfg, f, indent=2)
            c = conn_wal()
            raw = pd.read_sql_query("SELECT * FROM calon_pendaftar", c)
            for _, r in raw.iterrows():
                rec = {"Aktif DTSEN":r["aktif_dtsen"],"Desil DTSEN":r["desil_dtsen"],"No. KIP":r["no_kip"],"No. KKS":r["no_kks"],
                       "Pekerjaan Ayah":r["pekerjaan_ayah"],"Pekerjaan Ibu":r["pekerjaan_ibu"],"Penghasilan Ayah":r["penghasilan_ayah"],
                       "Penghasilan Ibu":r["penghasilan_ibu"],"Kepemilikan Rumah":r["kepemilikan_rumah"],"Sumber Listrik":r["sumber_listrik"],
                       "Luas Tanah":r["luas_tanah"],"Luas Bangunan":r["luas_bangunan"],"Sumber Air":r["sumber_air"],"MCK":r["mck"],
                       "Prestasi Siswa":r["prestasi_siswa"],"Jumlah Tanggungan":r["jumlah_tanggungan"],"Jarak Pusat Kota (KM)":r["jarak_pusat_kota_km"]}
                skor, idx_f, kat, veto, ket, rincian = evaluate_applicant(rec, cfg)
                c.execute("UPDATE hasil_evaluasi_fdss SET skor_pakar=?,indeks_fuzzy=?,kategori_keputusan=?,flag_gugur=?,keterangan=?,rincian_json=?,evaluated_at=? WHERE no_pendaftaran=?",
                          (skor,idx_f,kat,veto,ket,rincian,cfg["last_updated"],r["no_pendaftaran"]))
            c.commit(); c.close()
            st.success("Auto-backup & Batch Re-Evaluation selesai."); st.rerun()
        if st.button("Terbitkan SK Final (Top 10 Non-Veto)"):
            top = df[df["flag_gugur"] == 0].head(10)
            now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            c = conn_wal()
            for _, r in top.iterrows():
                c.execute("INSERT OR REPLACE INTO penetapan_final VALUES (NULL,?,?,?,?,?,?,'DITETAPKAN SEBAGAI PENERIMA KIP KULIAH','admin',?)",
                          (no_sk,r["no_pendaftaran"],r["nama_siswa"],r["asal_sekolah"],r["prodi"],float(r["indeks_fuzzy"]),now_s))
            c.commit(); c.close()
            st.success("SK Final berhasil diterbitkan.")
