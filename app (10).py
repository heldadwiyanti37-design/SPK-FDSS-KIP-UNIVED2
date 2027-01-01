import copy
import hashlib
import json
import os
import shutil
import sqlite3
from datetime import datetime

import pandas as pd
import plotly.express as px
import streamlit as st

from fdss_engine import (
    compute_dynamic_score_bounds,
    evaluate_applicant,
    load_rules,
    rank_applicants_fair,
)

st.set_page_config(page_title="SPK KIP Kuliah - Universitas Lembah Dempo", page_icon="🎓", layout="wide")

DB_FILE = "data_kip_persisten.db"
BACKUP_DIR = os.path.join("..", "05_SISTEM_UPDATE_AMAN", "backup_otomatis")

def hash_pwd(pwd):
    return hashlib.sha256(pwd.encode("utf-8")).hexdigest()

def mask_nik(nik):
    s = str(nik)
    return f"{s[:4]}{'*' * max(0, len(s) - 8)}{s[-4:]}" if len(s) >= 8 else "****"

def get_db():
    conn = sqlite3.connect(DB_FILE, timeout=30, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
        nama_lengkap TEXT NOT NULL, role TEXT NOT NULL,
        no_pendaftaran TEXT, created_at TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS calon_pendaftar (
        no_pendaftaran TEXT PRIMARY KEY, nik TEXT, nama_siswa TEXT NOT NULL,
        asal_sekolah TEXT, prodi TEXT, aktif_dtsen TEXT, desil_dtsen TEXT,
        no_kip TEXT, no_kks TEXT, pekerjaan_ayah TEXT, pekerjaan_ibu TEXT,
        penghasilan_ayah TEXT, penghasilan_ibu TEXT, kepemilikan_rumah TEXT,
        sumber_listrik TEXT, luas_tanah TEXT, luas_bangunan TEXT, sumber_air TEXT,
        mck TEXT, prestasi_siswa TEXT, jumlah_tanggungan TEXT,
        jarak_pusat_kota_km REAL DEFAULT 15.0,
        status_verifikasi TEXT DEFAULT 'Menunggu Verifikasi',
        catatan_operator TEXT DEFAULT '', updated_at TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS hasil_evaluasi_fdss (
        eval_id INTEGER PRIMARY KEY AUTOINCREMENT, no_pendaftaran TEXT UNIQUE,
        skor_pakar REAL, indeks_fuzzy REAL, kategori_keputusan TEXT,
        flag_gugur INTEGER, keterangan TEXT, rincian_json TEXT, evaluated_at TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS calon_penerima (
        nominasi_id INTEGER PRIMARY KEY AUTOINCREMENT, no_pendaftaran TEXT UNIQUE,
        nama_siswa TEXT, prodi TEXT, indeks_fuzzy REAL, peringkat_prodi INTEGER,
        diverifikasi_oleh TEXT, tanggal_nominasi TEXT, status_rekomendasi TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS penetapan_final (
        sk_id INTEGER PRIMARY KEY AUTOINCREMENT, nomor_sk TEXT,
        no_pendaftaran TEXT UNIQUE, nama_siswa TEXT, asal_sekolah TEXT,
        prodi TEXT, indeks_fuzzy REAL, status_penetapan TEXT,
        ditetapkan_oleh TEXT, tanggal_penetapan TEXT)""")
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c.execute("INSERT OR IGNORE INTO users (username, password_hash, nama_lengkap, role, no_pendaftaran, created_at) VALUES (?, ?, ?, 'admin', NULL, ?)",
              ("admin", hash_pwd("adminunived2026"), "Administrator Utama", now_str))
    c.execute("INSERT OR IGNORE INTO users (username, password_hash, nama_lengkap, role, no_pendaftaran, created_at) VALUES (?, ?, ?, 'operator', NULL, ?)",
              ("operator", hash_pwd("unived2026"), "Operator Kemahasiswaan", now_str))
    conn.commit()
    conn.close()

def batch_reevaluate(cfg_dict):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db()
    df_p = pd.read_sql_query("SELECT * FROM calon_pendaftar", conn)
    for _, r in df_p.iterrows():
        payload = {
            "Aktif DTSEN": r["aktif_dtsen"], "Desil DTSEN": r["desil_dtsen"],
            "No. KIP": r["no_kip"], "No. KKS": r["no_kks"],
            "Pekerjaan Ayah": r["pekerjaan_ayah"], "Pekerjaan Ibu": r["pekerjaan_ibu"],
            "Penghasilan Ayah": r["penghasilan_ayah"], "Penghasilan Ibu": r["penghasilan_ibu"],
            "Kepemilikan Rumah": r["kepemilikan_rumah"], "Sumber Listrik": r["sumber_listrik"],
            "Luas Tanah": r["luas_tanah"], "Luas Bangunan": r["luas_bangunan"],
            "Sumber Air": r["sumber_air"], "MCK": r["mck"],
            "Prestasi Siswa": r["prestasi_siswa"], "Jumlah Tanggungan": r["jumlah_tanggungan"],
            "Jarak Pusat Kota (KM)": r["jarak_pusat_kota_km"] if "jarak_pusat_kota_km" in r else 15.0,
        }
        res = evaluate_applicant(payload, cfg_dict)
        conn.execute("""INSERT OR REPLACE INTO hasil_evaluasi_fdss
            (no_pendaftaran, skor_pakar, indeks_fuzzy, kategori_keputusan, flag_gugur, keterangan, rincian_json, evaluated_at)
            VALUES (?,?,?,?,?,?,?,?)""",
            (r["no_pendaftaran"], res["Skor_Pakar"], res["Indeks_Fuzzy"], res["Kategori_Keputusan"],
             1 if res["Flag_Gugur"] else 0, res["Keterangan"], json.dumps(res["Detail_Poin"]), ts))
    conn.commit()
    conn.close()
    return ts

init_db()
cfg = load_rules("rules_config.json")
s_min, s_max = compute_dynamic_score_bounds(cfg)

if "role" not in st.session_state:
    st.session_state.role = "publik"
    st.session_state.username = "publik"

st.title("🎓 SPK KIP Kuliah Universitas Lembah Dempo (FDSS v4.0)")
st.caption(f"Rentang Skor Dinamis: [{s_min:.0f}, {s_max:.0f}] | 15 Kriteria | SQLite WAL Aktif")

with st.sidebar:
    menu = st.radio("Pilih Portal:", [
        "1. Portal Publik & Transparansi",
        "2. Portal Calon Pendaftar",
        "3. Portal Operator Kemahasiswaan",
        "4. Portal Administrator Utama",
    ])
    st.divider()
    with st.expander("🔐 Login Staf (Operator / Admin)"):
        u_in = st.text_input("Username")
        p_in = st.text_input("Password", type="password")
        if st.button("Masuk"):
            conn = get_db()
            row = conn.execute("SELECT role FROM users WHERE username=? AND password_hash=?", (u_in, hash_pwd(p_in))).fetchone()
            conn.close()
            if row:
                st.session_state.role = row[0]
                st.session_state.username = u_in
                st.success(f"Login sebagai {row[0].upper()}")
            else:
                st.error("Username / password salah.")

# PORTAL 1: PUBLIK & TRANSPARANSI
if menu.startswith("1."):
    conn = get_db()
    df_pub = pd.read_sql_query("""
        SELECT p.no_pendaftaran AS No_Pendaftaran, p.nik, p.nama_siswa, p.prodi, p.desil_dtsen,
               e.skor_pakar AS Skor_Pakar, e.indeks_fuzzy AS Indeks_Fuzzy,
               e.kategori_keputusan AS Kategori_Keputusan, e.flag_gugur AS Flag_Gugur
        FROM calon_pendaftar p
        LEFT JOIN hasil_evaluasi_fdss e ON p.no_pendaftaran = e.no_pendaftaran
    """, conn)
    df_sk = pd.read_sql_query("SELECT nomor_sk, no_pendaftaran, nama_siswa, prodi, indeks_fuzzy, status_penetapan FROM penetapan_final ORDER BY indeks_fuzzy DESC", conn)
    conn.close()

    if not df_pub.empty:
        df_pub["Flag_Gugur"] = df_pub["Flag_Gugur"].fillna(0).astype(bool)
        df_pub["NIK_Masked"] = df_pub["nik"].apply(mask_nik)
        df_pub = rank_applicants_fair(df_pub)
        c1, c2, c3 = st.columns(3)
        c1.metric("Total Pendaftar", len(df_pub))
        c2.metric("Lolos Administratif", int((~df_pub["Flag_Gugur"]).sum()))
        c3.metric("Ditetapkan SK", len(df_sk))
        st.plotly_chart(px.histogram(df_pub, x="Kategori_Keputusan", color="Kategori_Keputusan", title="Distribusi Keputusan FDSS"), use_container_width=True)
        q = st.text_input("Cari Status Berdasarkan No_Pendaftaran:")
        if q:
            hit = df_pub[df_pub["No_Pendaftaran"].str.contains(q.strip(), case=False, na=False)]
            st.dataframe(hit[["Peringkat", "No_Pendaftaran", "NIK_Masked", "nama_siswa", "prodi", "Indeks_Fuzzy", "Kategori_Keputusan"]], use_container_width=True, hide_index=True)
    else:
        st.info("Belum ada data pendaftar.")

# PORTAL 2: CALON PENDAFTAR
elif menu.startswith("2."):
    st.subheader("Formulir Pendaftaran / Pembaruan Profil Real-Time")
    with st.form("form_mhs"):
        col1, col2, col3 = st.columns(3)
        with col1:
            no_p = st.text_input("No. Pendaftaran", value="KIP2027-0001")
            nik = st.text_input("NIK")
            nama = st.text_input("Nama Lengkap")
            sekolah = st.text_input("Asal Sekolah")
            prodi = st.selectbox("Prodi", ["Sistem Informasi", "Informatika", "Manajemen", "Akuntansi", "Bisnis Digital"])
            jarak_km = st.number_input("Jarak Pusat Kota Pagar Alam (KM)", 1.0, 60.0, 15.0)
        with col2:
            dtsen = st.selectbox("Aktif DTSEN", ["Aktif", "Tidak Aktif"])
            desil = st.selectbox("Desil DTSEN", [f"Desil {i}" for i in range(1, 11)])
            kip = st.text_input("No. KIP ('-' jika tidak ada)", value="-")
            kks = st.text_input("No. KKS ('-' jika tidak ada)", value="-")
            pk_a = st.text_input("Pekerjaan Ayah", value="Petani / Pekebun")
            pk_i = st.text_input("Pekerjaan Ibu", value="Ibu Rumah Tangga")
        with col3:
            ph_a = st.selectbox("Penghasilan Ayah", ["Tidak Berpenghasilan", "< Rp 1.000.000 / bulan", "Rp 1.000.000 – Rp 2.500.000 / bulan", "Rp 2.500.001 – Rp 4.000.000 / bulan", "> Rp 4.000.000 / bulan"])
            ph_i = st.selectbox("Penghasilan Ibu", ["Tidak Berpenghasilan", "< Rp 1.000.000 / bulan", "Rp 1.000.000 – Rp 2.500.000 / bulan", "Rp 2.500.001 – Rp 4.000.000 / bulan", "> Rp 4.000.000 / bulan"])
            rumah = st.selectbox("Kepemilikan Rumah", ["Bebas Sewa / Menumpang", "Kontrak / Sewa", "Milik Sendiri", "Rumah Dinas"])
            listrik = st.selectbox("Sumber Listrik", ["Tidak Ada Listrik", "Menumpang", "Genset / Mandiri", "PLN"])
            tanah = st.selectbox("Luas Tanah", ["Tidak Memiliki Tanah (0 M2)", "< 50 M2", "50-100 M2", "101-200 M2", "> 200 M2"])
            bangunan = st.selectbox("Luas Bangunan", ["< 21 M2", "21 - 36 M2", "37-60 M2", "61-100 M2", "> 100 M2"])
            air = st.selectbox("Sumber Air", ["Mata Air", "Sumur Gali Terlindung", "Sumur Bor / Pompa Listrik", "Leding / PDAM"])
            mck = st.selectbox("MCK", ["Berbagi Pakai", "Kepemilikan Sendiri Diluar", "Kepemilikan Sendiri Didalam"])
            prestasi = st.selectbox("Prestasi", ["Tingkat Nasional", "Tingkat Provinsi", "Tingkat Kabupaten/Kota", "Tingkat Sekolah", "Tidak Ada Prestasi"])
            tanggungan = st.selectbox("Jumlah Tanggungan", [">6", "5", "4", "3", "2", "1"])

        if st.form_submit_button("Simpan & Hitung FDSS Real-Time"):
            payload = {
                "Aktif DTSEN": dtsen, "Desil DTSEN": desil, "No. KIP": kip, "No. KKS": kks,
                "Pekerjaan Ayah": pk_a, "Pekerjaan Ibu": pk_i, "Penghasilan Ayah": ph_a, "Penghasilan Ibu": ph_i,
                "Kepemilikan Rumah": rumah, "Sumber Listrik": listrik, "Luas Tanah": tanah, "Luas Bangunan": bangunan,
                "Sumber Air": air, "MCK": mck, "Prestasi Siswa": prestasi, "Jumlah Tanggungan": tanggungan,
                "Jarak Pusat Kota (KM)": jarak_km,
            }
            res = evaluate_applicant(payload, cfg)
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            conn = get_db()
            conn.execute("""INSERT OR REPLACE INTO calon_pendaftar VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                         (no_p, nik, nama, sekolah, prodi, dtsen, desil, kip, kks, pk_a, pk_i, ph_a, ph_i,
                          rumah, listrik, tanah, bangunan, air, mck, prestasi, tanggungan, jarak_km, "Menunggu Verifikasi", "", now_str))
            conn.execute("""INSERT OR REPLACE INTO hasil_evaluasi_fdss
                (no_pendaftaran, skor_pakar, indeks_fuzzy, kategori_keputusan, flag_gugur, keterangan, rincian_json, evaluated_at)
                VALUES (?,?,?,?,?,?,?,?)""",
                (no_p, res["Skor_Pakar"], res["Indeks_Fuzzy"], res["Kategori_Keputusan"],
                 1 if res["Flag_Gugur"] else 0, res["Keterangan"], json.dumps(res["Detail_Poin"]), now_str))
            conn.commit()
            conn.close()
            st.success(f"Tersimpan! Skor: {res['Skor_Pakar']} | Indeks Fuzzy: {res['Indeks_Fuzzy']} | Status: {res['Kategori_Keputusan']}")

# PORTAL 3: OPERATOR KEMAHASISWAAN & WHAT-IF ANALYSIS
elif menu.startswith("3."):
    if st.session_state.role not in ("operator", "admin"):
        st.warning("Silakan login sebagai Operator atau Admin di sidebar.")
    else:
        st.subheader("Simulasi What-If Analysis & Nominasi")
        sim_layak = st.slider("Ambang Minimum LAYAK", 0.30, 0.85, float(cfg["fuzzy_membership"]["layak_min"]), 0.01)
        sim_sangat = st.slider("Ambang Minimum SANGAT LAYAK", 0.50, 0.95, float(cfg["fuzzy_membership"]["sangat_layak_min"]), 0.01)
        conn = get_db()
        df_op = pd.read_sql_query("""
            SELECT p.no_pendaftaran AS No_Pendaftaran, p.nama_siswa, p.prodi, p.desil_dtsen,
                   e.skor_pakar AS Skor_Pakar, e.indeks_fuzzy AS Indeks_Fuzzy, e.flag_gugur AS Flag_Gugur
            FROM calon_pendaftar p JOIN hasil_evaluasi_fdss e ON p.no_pendaftaran = e.no_pendaftaran
        """, conn)
        conn.close()
        if not df_op.empty:
            df_op["Flag_Gugur"] = df_op["Flag_Gugur"].astype(bool)
            df_op["Simulasi_Status"] = df_op.apply(
                lambda r: "GUGUR ADMINISTRATIF" if r["Flag_Gugur"]
                else ("SANGAT LAYAK" if r["Indeks_Fuzzy"] >= sim_sangat
                      else ("LAYAK" if r["Indeks_Fuzzy"] >= sim_layak else "DIPERTIMBANGKAN / KURANG")), axis=1
            )
            st.metric("Lolos Kuota (LAYAK + SANGAT LAYAK)", int(df_op["Simulasi_Status"].isin(["LAYAK", "SANGAT LAYAK"]).sum()))
            df_op = rank_applicants_fair(df_op)
            st.dataframe(df_op, use_container_width=True, hide_index=True)

            if st.button("Ekspor Nominasi ke Tabel calon_penerima"):
                now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                conn = get_db()
                for _, r in df_op[df_op["Simulasi_Status"].isin(["LAYAK", "SANGAT LAYAK"])].iterrows():
                    conn.execute("""INSERT OR REPLACE INTO calon_penerima
                        (no_pendaftaran, nama_siswa, prodi, indeks_fuzzy, peringkat_prodi, diverifikasi_oleh, tanggal_nominasi, status_rekomendasi)
                        VALUES (?,?,?,?,?,?,?,?)""",
                        (r["No_Pendaftaran"], r["nama_siswa"], r["prodi"], float(r["Indeks_Fuzzy"]), int(r["Peringkat"]),
                         st.session_state.username, now_str, "Direkomendasikan"))
                conn.commit()
                conn.close()
                st.success("Nominasi berhasil diekspor ke tabel calon_penerima.")

# PORTAL 4: ADMINISTRATOR UTAMA
else:
    if st.session_state.role != "admin":
        st.warning("Silakan login sebagai Admin di sidebar.")
    else:
        st.subheader("Editor Bobot, Auto-Backup, Batch Re-Evaluation & SK Final")
        c1, c2, c3 = st.columns(3)
        b_kip = c1.number_input("Bobot No. KIP", value=int(cfg["bobot_khusus"]["no_kip"]))
        b_kks = c2.number_input("Bobot No. KKS", value=int(cfg["bobot_khusus"]["no_kks"]))
        b_km30 = c3.number_input("Bobot Jarak > 30 KM", value=int(cfg["jarak_pusat_kota_km"]["gt_30"]))

        if st.button("Backup rules_config & Batch Re-Evaluation"):
            os.makedirs(BACKUP_DIR, exist_ok=True)
            ts_file = datetime.now().strftime("%Y%m%d_%H%M%S")
            if os.path.exists("rules_config.json"):
                shutil.copy2("rules_config.json", os.path.join(BACKUP_DIR, f"rules_config_{ts_file}.json"))
            cfg_new = copy.deepcopy(cfg)
            cfg_new["bobot_khusus"]["no_kip"] = int(b_kip)
            cfg_new["bobot_khusus"]["no_kks"] = int(b_kks)
            cfg_new["jarak_pusat_kota_km"]["gt_30"] = int(b_km30)
            cfg_new["last_updated"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            with open("rules_config.json", "w", encoding="utf-8") as f:
                json.dump(cfg_new, f, indent=2)
            ts_done = batch_reevaluate(cfg_new)
            st.success(f"Backup selesai & Batch Re-Evaluation tuntas pada {ts_done}.")

        st.divider()
        no_sk = st.text_input("Nomor SK Penetapan Final", value="SK/001/UNIVED-KIP/2027")
        kuota = st.number_input("Kuota Penerima", 1, 500, 10)
        if st.button("Terbitkan SK ke Tabel penetapan_final"):
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            conn = get_db()
            df_nom = pd.read_sql_query("""
                SELECT c.no_pendaftaran, c.nama_siswa, p.asal_sekolah, c.prodi, c.indeks_fuzzy
                FROM calon_penerima c JOIN calon_pendaftar p ON c.no_pendaftaran = p.no_pendaftaran
                ORDER BY c.indeks_fuzzy DESC LIMIT ?
            """, conn, params=(int(kuota),))
            conn.execute("DELETE FROM penetapan_final")
            for _, r in df_nom.iterrows():
                conn.execute("""INSERT INTO penetapan_final
                    (nomor_sk, no_pendaftaran, nama_siswa, asal_sekolah, prodi, indeks_fuzzy, status_penetapan, ditetapkan_oleh, tanggal_penetapan)
                    VALUES (?,?,?,?,?,?,?,?,?)""",
                    (no_sk, r["no_pendaftaran"], r["nama_siswa"], r["asal_sekolah"], r["prodi"],
                     float(r["indeks_fuzzy"]), "DITETAPKAN", st.session_state.username, now_str))
            conn.commit()
            conn.close()
            st.success(f"SK {no_sk} berhasil diterbitkan untuk {len(df_nom)} penerima.")
