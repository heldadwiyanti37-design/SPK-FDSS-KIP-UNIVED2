import os, re, json, time, sqlite3, hashlib
from datetime import datetime
import pandas as pd
import plotly.express as px
import streamlit as st
from fdss_engine import load_rules, evaluate_applicant

st.set_page_config(page_title="SPK KIP Kuliah - Universitas Lembah Dempo", page_icon="🎓", layout="wide")

st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;600;700;800&display=swap');
    html, body, [class*="css"] { font-family: 'Plus Jakarta Sans', sans-serif; color: #0F172A; }
    .stApp { background-color: #F8FAFC; }
    .hero-banner {
        background: linear-gradient(120deg, #0F2942 0%, #1B436B 65%, #245A8A 100%);
        padding: 1.75rem 2.25rem; border-radius: 16px; color: #FFFFFF;
        border-bottom: 4px solid #D97706; margin-bottom: 1.25rem;
    }
    .hero-banner h1 { font-size: 1.65rem; font-weight: 800; margin: 0.25rem 0; color: #FFFFFF; }
    .hero-banner p { margin: 0; color: #E2E8F0; font-size: 0.94rem; }
    .sync-tag {
        display: inline-block; background: rgba(255,255,255,0.14);
        border: 1px solid rgba(255,255,255,0.28); color: #FDE68A;
        padding: 3px 10px; border-radius: 999px; font-size: 0.76rem; font-weight: 600;
    }
    .kpi-box {
        background: #FFFFFF; border: 1px solid #E2E8F0; border-top: 3px solid #1B436B;
        border-radius: 12px; padding: 1rem 1.15rem;
    }
    .kpi-box .label { font-size: 0.76rem; font-weight: 700; color: #475569; text-transform: uppercase; }
    .kpi-box .value { font-size: 1.7rem; font-weight: 800; color: #0F2942; margin-top: 0.2rem; }
    .kpi-box.amber { border-top-color: #D97706; }
    .kpi-box.emerald { border-top-color: #059669; }
    .role-pill { display: inline-block; padding: 4px 10px; border-radius: 8px; font-size: 0.75rem; font-weight: 700; background: #E2E8F0; color: #0F2942; }
</style>
""", unsafe_allow_html=True)

DB_FILE = "data_kip_persisten.db"
_parent_backup = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "05_SISTEM_UPDATE_AMAN", "backup_otomatis"))
BACKUP_DIR = _parent_backup if os.path.isdir(os.path.dirname(_parent_backup)) else os.path.join(os.path.dirname(os.path.abspath(__file__)), "backup_otomatis")

def hash_pwd(pwd): return hashlib.sha256(pwd.encode("utf-8")).hexdigest()

def mask_nik(nik):
    s = re.sub(r"\D", "", str(nik or ""))
    return f"{s[:4]}{'*' * (len(s) - 6)}{s[-2:]}" if len(s) >= 6 else "****"

def get_db_connection():
    conn = sqlite3.connect(DB_FILE, timeout=30, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    return conn

def init_database():
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, nama_lengkap TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('admin','operator','pendaftar')), no_pendaftaran TEXT, created_at TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS calon_pendaftar (no_pendaftaran TEXT PRIMARY KEY, nik TEXT, nama_siswa TEXT NOT NULL, asal_sekolah TEXT, prodi TEXT, aktif_dtsen TEXT, desil_dtsen TEXT, no_kip TEXT, no_kks TEXT, pekerjaan_ayah TEXT, pekerjaan_ibu TEXT, penghasilan_ayah TEXT, penghasilan_ibu TEXT, kepemilikan_rumah TEXT, sumber_listrik TEXT, luas_tanah TEXT, luas_bangunan TEXT, sumber_air TEXT, mck TEXT, prestasi_siswa TEXT, jumlah_tanggungan TEXT, jarak_kota_km REAL, status_verifikasi TEXT DEFAULT 'Menunggu Verifikasi', catatan_operator TEXT DEFAULT '', updated_at TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS hasil_evaluasi_fdss (eval_id INTEGER PRIMARY KEY AUTOINCREMENT, no_pendaftaran TEXT UNIQUE, skor_pakar REAL, indeks_fuzzy REAL, kategori_keputusan TEXT, flag_gugur INTEGER, keterangan TEXT, rincian_json TEXT, evaluated_at TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS calon_penerima (nominasi_id INTEGER PRIMARY KEY AUTOINCREMENT, no_pendaftaran TEXT UNIQUE, nama_siswa TEXT, prodi TEXT, indeks_fuzzy REAL, peringkat_prodi INTEGER, diverifikasi_oleh TEXT, tanggal_nominasi TEXT, status_rekomendasi TEXT DEFAULT 'Direkomendasikan')""")
    c.execute("""CREATE TABLE IF NOT EXISTS penetapan_final (sk_id INTEGER PRIMARY KEY AUTOINCREMENT, nomor_sk TEXT, no_pendaftaran TEXT UNIQUE, nama_siswa TEXT, asal_sekolah TEXT, prodi TEXT, indeks_fuzzy REAL, status_penetapan TEXT DEFAULT 'DITETAPKAN SEBAGAI PENERIMA KIP KULIAH', ditetapkan_oleh TEXT, tanggal_penetapan TEXT)""")
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c.execute("INSERT OR IGNORE INTO users (username, password_hash, nama_lengkap, role, no_pendaftaran, created_at) VALUES (?,?,?,'admin',NULL,?)", ("admin", hash_pwd("adminunived2026"), "Administrator Utama SPK Unived", ts))
    c.execute("INSERT OR IGNORE INTO users (username, password_hash, nama_lengkap, role, no_pendaftaran, created_at) VALUES (?,?,?,'operator',NULL,?)", ("operator", hash_pwd("unived2026"), "Operator Seleksi Kemahasiswaan", ts))
    conn.commit(); conn.close()

def backup_and_save_rules(cfg):
    os.makedirs(BACKUP_DIR, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    b_path = os.path.join(BACKUP_DIR, f"rules_config_backup_{ts}.json")
    with open(b_path, "w", encoding="utf-8") as f: json.dump(cfg, f, indent=4)
    with open("rules_config.json", "w", encoding="utf-8") as f: json.dump(cfg, f, indent=4)
    return b_path

def reevaluate_all(cfg):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db_connection()
    df_re = pd.read_sql_query("SELECT * FROM calon_pendaftar", conn)
    for _, r in df_re.iterrows():
        payload = {
            "Aktif DTSEN": r["aktif_dtsen"], "Desil DTSEN": r["desil_dtsen"], "No. KIP": r["no_kip"], "No. KKS": r["no_kks"],
            "Pekerjaan Ayah": r["pekerjaan_ayah"], "Pekerjaan Ibu": r["pekerjaan_ibu"], "Penghasilan Ayah": r["penghasilan_ayah"], "Penghasilan Ibu": r["penghasilan_ibu"],
            "Kepemilikan Rumah": r["kepemilikan_rumah"], "Sumber Listrik": r["sumber_listrik"], "Luas Tanah": r["luas_tanah"], "Luas Bangunan": r["luas_bangunan"],
            "Sumber Air": r["sumber_air"], "MCK": r["mck"], "Prestasi Siswa": r["prestasi_siswa"], "Jumlah Tanggungan": r["jumlah_tanggungan"],
            "Jarak Pusat Kota (KM)": r["jarak_kota_km"] if pd.notna(r["jarak_kota_km"]) else 15.0
        }
        res = evaluate_applicant(payload, cfg)
        conn.execute("INSERT OR REPLACE INTO hasil_evaluasi_fdss (no_pendaftaran, skor_pakar, indeks_fuzzy, kategori_keputusan, flag_gugur, keterangan, rincian_json, evaluated_at) VALUES (?,?,?,?,?,?,?,?)",
                     (r["no_pendaftaran"], res["Skor_Pakar"], res["Indeks_Fuzzy"], res["Kategori_Keputusan"], 1 if res["Flag_Gugur"] else 0, res["Keterangan"], json.dumps(res["Detail_Poin"]), ts))
    conn.commit(); conn.close()
    return len(df_re), ts

init_database()
cfg = load_rules("rules_config.json")

if "logged_in" not in st.session_state:
    st.session_state.update({"logged_in": False, "user_role": "publik", "username": "", "nama_lengkap": "Pengunjung Publik", "no_pendaftaran": None})

st.markdown(f"""
<div class="hero-banner">
    <span class="sync-tag">FDSS v{cfg.get('version', '4.0')} • SQLite WAL • {datetime.now().strftime('%d %b %Y %H:%M:%S')} WIB</span>
    <h1>SPK Seleksi KIP Kuliah — Universitas Lembah Dempo</h1>
    <p>Fuzzy Decision Support System (Trapezoidal/Triangular + Centroid) • 15 Kriteria Termasuk Jarak Pusat Kota (KM)</p>
</div>
""", unsafe_allow_html=True)

with st.sidebar:
    st.markdown(f"<span class='role-pill'>ROLE: {st.session_state.user_role.upper()}</span>", unsafe_allow_html=True)
    st.markdown(f"**{st.session_state.nama_lengkap}**")
    if st.session_state.logged_in and st.button("Logout", use_container_width=True):
        st.session_state.update({"logged_in": False, "user_role": "publik", "username": "", "nama_lengkap": "Pengunjung Publik", "no_pendaftaran": None})
        st.rerun()
    st.divider()
    nav = ["Portal Publik & Transparansi"]
    if not st.session_state.logged_in: nav.append("Login / Registrasi")
    elif st.session_state.user_role == "pendaftar": nav.append("Portal Calon Pendaftar")
    elif st.session_state.user_role == "operator": nav.append("Portal Operator Kemahasiswaan")
    elif st.session_state.user_role == "admin": nav.extend(["Portal Administrator Utama", "Portal Operator Kemahasiswaan"])
    portal = st.radio("Navigasi", nav)
    auto_refresh = st.toggle("Auto-Refresh (10s)", value=False)

if portal == "Portal Publik & Transparansi":
    conn = get_db_connection()
    df_p = pd.read_sql_query("SELECT p.*, e.skor_pakar, e.indeks_fuzzy, e.kategori_keputusan FROM calon_pendaftar p LEFT JOIN hasil_evaluasi_fdss e ON p.no_pendaftaran = e.no_pendaftaran", conn)
    df_sk = pd.read_sql_query("SELECT * FROM penetapan_final ORDER BY indeks_fuzzy DESC", conn)
    conn.close()
    c1, c2, c3, c4 = st.columns(4)
    c1.markdown(f"<div class='kpi-box'><div class='label'>Total Pendaftar</div><div class='value'>{len(df_p)}</div></div>", unsafe_allow_html=True)
    c2.markdown(f"<div class='kpi-box amber'><div class='label'>Terverifikasi</div><div class='value'>{int((df_p['status_verifikasi']=='Terverifikasi').sum()) if not df_p.empty else 0}</div></div>", unsafe_allow_html=True)
    c3.markdown(f"<div class='kpi-box emerald'><div class='label'>Ditetapkan SK</div><div class='value'>{len(df_sk)}</div></div>", unsafe_allow_html=True)
    c4.markdown(f"<div class='kpi-box'><div class='label'>Prodi</div><div class='value'>{int(df_p['prodi'].nunique()) if not df_p.empty else 0}</div></div>", unsafe_allow_html=True)
    t1, t2, t3 = st.tabs(["Penetapan Final (SK)", "Grafik", "Cek Status (Privasi NIK)"])
    with t1:
        st.dataframe(df_sk if not df_sk.empty else pd.DataFrame([{"Info": "SK belum dipublikasikan"}]), use_container_width=True, hide_index=True)
    with t2:
        if not df_p.empty:
            st.plotly_chart(px.histogram(df_p, x="kategori_keputusan", color="kategori_keputusan", title="Distribusi Keputusan FDSS"), use_container_width=True)
    with t3:
        no_cari = st.text_input("Nomor Pendaftaran", placeholder="KIP2026-0001")
        if st.button("Cek Status"):
            conn = get_db_connection()
            df_c = pd.read_sql_query("SELECT p.no_pendaftaran, p.nik, p.nama_siswa, p.prodi, p.status_verifikasi, e.indeks_fuzzy, e.kategori_keputusan, f.status_penetapan FROM calon_pendaftar p LEFT JOIN hasil_evaluasi_fdss e ON p.no_pendaftaran=e.no_pendaftaran LEFT JOIN penetapan_final f ON p.no_pendaftaran=f.no_pendaftaran WHERE p.no_pendaftaran=?", conn, params=(no_cari.strip(),))
            conn.close()
            if df_c.empty: st.warning("Tidak ditemukan.")
            else:
                r = df_c.iloc[0]
                st.write(f"**{r['nama_siswa']}** — NIK: `{mask_nik(r['nik'])}` — Prodi: {r['prodi']} — Status: **{r['kategori_keputusan']}** ({r['status_penetapan'] or 'Dalam Proses'})")

elif portal == "Login / Registrasi":
    l1, l2 = st.columns(2)
    with l1:
        with st.form("login_form"):
            u = st.text_input("Username / No. Pendaftaran")
            p = st.text_input("Password", type="password")
            if st.form_submit_button("Masuk", use_container_width=True):
                conn = get_db_connection(); cur = conn.cursor()
                cur.execute("SELECT username, nama_lengkap, role, no_pendaftaran FROM users WHERE username=? AND password_hash=?", (u.strip(), hash_pwd(p)))
                row = cur.fetchone(); conn.close()
                if row:
                    st.session_state.update({"logged_in": True, "username": row[0], "nama_lengkap": row[1], "user_role": row[2], "no_pendaftaran": row[3]})
                    st.rerun()
                else: st.error("Login gagal.")
    with l2:
        with st.form("reg_form"):
            nama = st.text_input("Nama Lengkap"); nik = st.text_input("NIK"); pwd = st.text_input("Password", type="password")
            if st.form_submit_button("Daftar", use_container_width=True) and nama.strip() and pwd.strip():
                conn = get_db_connection(); cur = conn.cursor()
                cur.execute("SELECT COUNT(*) FROM calon_pendaftar")
                no_baru = f"KIP2026-{str(cur.fetchone()[0] + 1).zfill(4)}"
                ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                cur.execute("INSERT INTO users (username, password_hash, nama_lengkap, role, no_pendaftaran, created_at) VALUES (?,?,?,'pendaftar',?,?)", (no_baru, hash_pwd(pwd), nama.strip(), no_baru, ts))
                cur.execute("INSERT INTO calon_pendaftar (no_pendaftaran, nik, nama_siswa, status_verifikasi, updated_at) VALUES (?,?,?,'Belum Melengkapi Biodata',?)", (no_baru, nik.strip(), nama.strip(), ts))
                conn.commit(); conn.close()
                st.success(f"Username Anda: **{no_baru}**")

elif portal == "Portal Calon Pendaftar":
    no_pend = st.session_state.no_pendaftaran
    with st.form("form_pendaftar"):
        c1, c2, c3 = st.columns(3)
        with c1:
            nama_s = st.text_input("Nama Lengkap", value=st.session_state.nama_lengkap); nik_s = st.text_input("NIK"); sekolah_s = st.text_input("Asal Sekolah")
            prodi_s = st.selectbox("Prodi", ["Informatika", "Sistem Informasi", "Manajemen", "Akuntansi", "Bisnis Digital"])
            dtsen_s = st.selectbox("Aktif DTSEN", ["Aktif", "Tidak Aktif"]); desil_s = st.selectbox("Desil DTSEN", ["Desil 1", "Desil 2", "Desil 3", "Desil 4", "Desil 5", "Desil 7"])
            kip_s = st.text_input("No. KIP", value="-"); kks_s = st.text_input("No. KKS", value="-")
        with c2:
            pk_ayah = st.selectbox("Pekerjaan Ayah", ["Belum / Tidak Bekerja", "Buruh Harian Lepas", "Tukang Batu", "Petani / Pekebun", "Guru", "Karyawan Swasta"])
            pk_ibu = st.selectbox("Pekerjaan Ibu", ["Ibu Rumah Tangga", "Belum / Tidak Bekerja", "Pembantu Rumah Tangga", "Penjahit", "Bidan", "Guru"])
            ph_ayah = st.selectbox("Penghasilan Ayah", ["Tidak Berpenghasilan", "< Rp 1.000.000 / bulan", "Rp 1.000.000 – Rp 2.500.000 / bulan", "Rp 2.500.001 – Rp 4.000.000 / bulan", "> Rp 4.000.000 / bulan"])
            ph_ibu = st.selectbox("Penghasilan Ibu", ["Tidak Berpenghasilan", "< Rp 1.000.000 / bulan", "Rp 1.000.000 – Rp 2.500.000 / bulan", "Rp 2.500.001 – Rp 4.000.000 / bulan", "> Rp 4.000.000 / bulan"])
            tanggungan_s = st.selectbox("Jumlah Tanggungan", [">6", "5", "4", "3", "2", "1"])
            prestasi_s = st.selectbox("Prestasi Siswa", ["Tingkat Nasional", "Tingkat Provinsi", "Tingkat Kabupaten/Kota", "Tingkat Sekolah", "Tidak Ada Prestasi"])
            jarak_s = st.slider("Jarak Pusat Kota (KM)", 1, 60, 15)
        with c3:
            rumah_s = st.selectbox("Kepemilikan Rumah", ["Bebas Sewa / Menumpang", "Kontrak / Sewa", "Milik Sendiri", "Rumah Dinas"])
            listrik_s = st.selectbox("Sumber Listrik", ["Tidak Ada Listrik", "Menumpang (Sambungan dari pihak lain)", "Genset / Mandiri", "PLN"])
            tanah_s = st.selectbox("Luas Tanah", ["Tidak Memiliki Tanah (0 M2)", "Sangat Sempit / Padat (< 50 M2)", "Sederhana / Standar Subsidi (50-100 M2)", "Menengah Luas (101-200 M2)", "Sangat Luas (> 200 M2)"])
            bangunan_s = st.selectbox("Luas Bangunan", ["Sangat Sempit / Hunian Darurat (< 21 M2)", "Kecil / Standar MBR (21 - 36 M2)", "Sederhana Menengah (37-60 M2)", "Menengah Luas (61-100 M2)", "Besar (> 100 M2)"])
            air_s = st.selectbox("Sumber Air", ["Mata Air", "Sungai / Danau / Waduk", "Air Hujan", "Sumur Gali Terlindung", "Sumur Bor / Pompa Listrik", "Leding / PDAM"])
            mck_s = st.selectbox("MCK", ["Berbagi Pakai", "Kepemilikan Sendiri Diluar", "Kepemilikan Sendiri Didalam"])
        if st.form_submit_button("Simpan & Evaluasi FDSS", use_container_width=True):
            payload = {"Aktif DTSEN": dtsen_s, "Desil DTSEN": desil_s, "No. KIP": kip_s, "No. KKS": kks_s, "Pekerjaan Ayah": pk_ayah, "Pekerjaan Ibu": pk_ibu, "Penghasilan Ayah": ph_ayah, "Penghasilan Ibu": ph_ibu, "Kepemilikan Rumah": rumah_s, "Sumber Listrik": listrik_s, "Luas Tanah": tanah_s, "Luas Bangunan": bangunan_s, "Sumber Air": air_s, "MCK": mck_s, "Prestasi Siswa": prestasi_s, "Jumlah Tanggungan": tanggungan_s, "Jarak Pusat Kota (KM)": float(jarak_s)}
            res = evaluate_applicant(payload, cfg)
            ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            conn = get_db_connection()
            conn.execute("INSERT OR REPLACE INTO calon_pendaftar VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'Menunggu Verifikasi','',?)", (no_pend, nik_s, nama_s, sekolah_s, prodi_s, dtsen_s, desil_s, kip_s, kks_s, pk_ayah, pk_ibu, ph_ayah, ph_ibu, rumah_s, listrik_s, tanah_s, bangunan_s, air_s, mck_s, prestasi_s, tanggungan_s, float(jarak_s), ts))
            conn.execute("INSERT OR REPLACE INTO hasil_evaluasi_fdss (no_pendaftaran, skor_pakar, indeks_fuzzy, kategori_keputusan, flag_gugur, keterangan, rincian_json, evaluated_at) VALUES (?,?,?,?,?,?,?,?)", (no_pend, res["Skor_Pakar"], res["Indeks_Fuzzy"], res["Kategori_Keputusan"], 1 if res["Flag_Gugur"] else 0, res["Keterangan"], json.dumps(res["Detail_Poin"]), ts))
            conn.commit(); conn.close()
            st.success(f"Indeks Fuzzy: **{res['Indeks_Fuzzy']}** ({res['Kategori_Keputusan']})")

elif portal == "Portal Operator Kemahasiswaan":
    conn = get_db_connection()
    df_op = pd.read_sql_query("SELECT p.no_pendaftaran, p.nama_siswa, p.prodi, p.desil_dtsen, p.jarak_kota_km, p.status_verifikasi, e.skor_pakar, e.indeks_fuzzy, e.kategori_keputusan, e.flag_gugur FROM calon_pendaftar p LEFT JOIN hasil_evaluasi_fdss e ON p.no_pendaftaran=e.no_pendaftaran ORDER BY e.flag_gugur ASC, e.indeks_fuzzy DESC", conn)
    conn.close()
    if not df_op.empty:
        w1, w2, w3 = st.columns(3)
        th_sl = w1.slider("Ambang Sangat Layak", 0.50, 0.95, float(cfg["fuzzy_membership"]["sangat_layak_min"]), 0.01)
        th_l = w2.slider("Ambang Layak", 0.30, 0.80, float(cfg["fuzzy_membership"]["layak_min"]), 0.01)
        th_d = w3.slider("Ambang Dipertimbangkan", 0.10, 0.60, float(cfg["fuzzy_membership"]["dipertimbangkan_min"]), 0.01)
        def sim_kat(r):
            if r["flag_gugur"] == 1: return "GUGUR ADMINISTRATIF"
            v = float(r["indeks_fuzzy"] or 0.0)
            return "SANGAT LAYAK" if v >= th_sl else ("LAYAK" if v >= th_l else ("DIPERTIMBANGKAN" if v >= th_d else "KURANG LAYAK"))
        df_sim = df_op.copy(); df_sim["Simulasi_Kategori"] = df_sim.apply(sim_kat, axis=1)
        st.info(f"What-If Lolos Kuota: **{int(df_sim['Simulasi_Kategori'].isin(['SANGAT LAYAK','LAYAK']).sum())}** kandidat.")
        st.dataframe(df_sim, use_container_width=True, hide_index=True)
        sel_id = st.selectbox("No. Pendaftaran", df_op["no_pendaftaran"].tolist())
        st_ver = st.selectbox("Status", ["Terverifikasi", "Berkas Tidak Valid", "Menunggu Verifikasi"])
        if st.button("Simpan Verifikasi & Nominasi"):
            row_s = df_op[df_op["no_pendaftaran"] == sel_id].iloc[0]; ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            conn = get_db_connection()
            conn.execute("UPDATE calon_pendaftar SET status_verifikasi=?, updated_at=? WHERE no_pendaftaran=?", (st_ver, ts, sel_id))
            if st_ver == "Terverifikasi" and row_s["flag_gugur"] == 0:
                conn.execute("INSERT OR REPLACE INTO calon_penerima (no_pendaftaran, nama_siswa, prodi, indeks_fuzzy, peringkat_prodi, diverifikasi_oleh, tanggal_nominasi, status_rekomendasi) VALUES (?,?,?,?,1,?,?,'Direkomendasikan')", (sel_id, row_s["nama_siswa"], row_s["prodi"], float(row_s["indeks_fuzzy"]), st.session_state.username, ts))
            else: conn.execute("DELETE FROM calon_penerima WHERE no_pendaftaran=?", (sel_id,))
            conn.commit(); conn.close(); st.rerun()

elif portal == "Portal Administrator Utama":
    t1, t2 = st.tabs(["Bobot & Batch Re-Evaluation", "Penetapan SK Final"])
    with t1:
        c1, c2, c3 = st.columns(3)
        b_kip = c1.number_input("Bobot No. KIP", value=int(cfg["bobot_khusus"]["no_kip"]))
        b_kks = c2.number_input("Bobot No. KKS", value=int(cfg["bobot_khusus"]["no_kks"]))
        b_j30 = c3.number_input("Bobot Jarak > 30 KM", value=int(cfg["bobot_jarak_kota_km"]["gt_30"]))
        if st.button("Backup, Simpan & Batch Re-Evaluation", use_container_width=True):
            cfg["bobot_khusus"]["no_kip"], cfg["bobot_khusus"]["no_kks"], cfg["bobot_jarak_kota_km"]["gt_30"] = b_kip, b_kks, b_j30
            cfg["last_updated"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            b_path = backup_and_save_rules(cfg)
            n_eval, ts_eval = reevaluate_all(cfg)
            st.success(f"Backup: `{b_path}` | Re-evaluasi {n_eval} data ({ts_eval}).")
    with t2:
        conn = get_db_connection()
        df_nom = pd.read_sql_query("SELECT c.no_pendaftaran, c.nama_siswa, p.asal_sekolah, c.prodi, c.indeks_fuzzy FROM calon_penerima c JOIN calon_pendaftar p ON c.no_pendaftaran=p.no_pendaftaran ORDER BY c.indeks_fuzzy DESC", conn)
        conn.close()
        no_sk = st.text_input("Nomor SK", value="SK/042/UNIVED-KIP/2026")
        kuota = st.number_input("Kuota SK", min_value=1, max_value=200, value=min(10, max(1, len(df_nom))))
        if st.button("Tetapkan SK Final", use_container_width=True) and not df_nom.empty:
            terpilih = df_nom.head(int(kuota)); ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            conn = get_db_connection(); conn.execute("DELETE FROM penetapan_final")
            for _, r in terpilih.iterrows():
                conn.execute("INSERT INTO penetapan_final (nomor_sk, no_pendaftaran, nama_siswa, asal_sekolah, prodi, indeks_fuzzy, status_penetapan, ditetapkan_oleh, tanggal_penetapan) VALUES (?,?,?,?,?,?,'DITETAPKAN SEBAGAI PENERIMA KIP KULIAH',?,?)", (no_sk, r["no_pendaftaran"], r["nama_siswa"], r["asal_sekolah"], r["prodi"], float(r["indeks_fuzzy"]), st.session_state.username, ts))
            conn.commit(); conn.close(); st.success(f"{len(terpilih)} penerima ditetapkan."); st.rerun()

if auto_refresh:
    time.sleep(10); st.rerun()
