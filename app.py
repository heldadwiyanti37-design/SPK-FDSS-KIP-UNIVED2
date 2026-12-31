import os, json, shutil, sqlite3, hashlib
from datetime import datetime
import pandas as pd
import plotly.express as px
import streamlit as st
from fdss_engine import load_rules, evaluate_applicant, rank_candidates_with_tie_break, batch_reevaluate_sqlite

st.set_page_config(page_title="SPK KIP Kuliah - UNILED", page_icon="🎓", layout="wide")

st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;600;700;800&display=swap');
    html, body, [class*="css"] { font-family: 'Plus Jakarta Sans', sans-serif; }
    .hero-red {
        background: linear-gradient(135deg, #450A0A 0%, #991B1B 58%, #DC2626 100%);
        padding: 1.9rem 2.3rem; border-radius: 16px; color: #FFFFFF;
        border-left: 7px solid #FCA5A5; margin-bottom: 1.25rem;
        box-shadow: 0 12px 26px rgba(153, 27, 27, 0.24);
    }
    .kpi-red {
        background: #FFFFFF; border: 1px solid #FECACA; border-top: 4px solid #B91C1C;
        border-radius: 12px; padding: 1rem; text-align: center;
    }
    .kpi-red span { color: #7F1D1D; font-size: 0.78rem; font-weight: 700; text-transform: uppercase; }
    .kpi-red h2 { color: #111827; font-size: 1.75rem; margin: 0.2rem 0 0 0; }
    .stButton>button { background-color: #B91C1C !important; color: #FFFFFF !important; border: none !important; border-radius: 8px !important; font-weight: 600 !important; }
    .stButton>button:hover { background-color: #991B1B !important; }
</style>
""", unsafe_allow_html=True)

DB_FILE = "data_kip_persisten.db"
BACKUP_DIR = "05_SISTEM_UPDATE_AMAN/backup_otomatis" if os.path.exists("05_SISTEM_UPDATE_AMAN") else os.path.join("..", "05_SISTEM_UPDATE_AMAN", "backup_otomatis")

def sha(p): return hashlib.sha256(str(p).encode()).hexdigest()
def mask_nik(nik):
    s = str(nik or "")
    return s[:4] + "*" * max(len(s) - 6, 4) + s[-2:] if len(s) >= 6 else "****"

def conn_wal():
    c = sqlite3.connect(DB_FILE, timeout=30, check_same_thread=False)
    c.execute("PRAGMA journal_mode=WAL;")
    return c

def ensure_db():
    c = conn_wal()
    cur = c.cursor()
    cur.execute("CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE, password_hash TEXT, nama_lengkap TEXT, role TEXT, no_pendaftaran TEXT, created_at TEXT)")
    cur.execute("CREATE TABLE IF NOT EXISTS calon_pendaftar (no_pendaftaran TEXT PRIMARY KEY, nik TEXT, nama_siswa TEXT, asal_sekolah TEXT, prodi TEXT, aktif_dtsen TEXT, desil_dtsen TEXT, no_kip TEXT, no_kks TEXT, pekerjaan_ayah TEXT, pekerjaan_ibu TEXT, penghasilan_ayah TEXT, penghasilan_ibu TEXT, kepemilikan_rumah TEXT, sumber_listrik TEXT, luas_tanah TEXT, luas_bangunan TEXT, sumber_air TEXT, mck TEXT, prestasi_siswa TEXT, jumlah_tanggungan TEXT, jarak_pusat_kota_km REAL DEFAULT 15.0, status_verifikasi TEXT DEFAULT 'Menunggu Verifikasi', catatan_operator TEXT DEFAULT '', updated_at TEXT)")
    cols = [r[1].lower() for r in cur.execute("PRAGMA table_info(calon_pendaftar)").fetchall()]
    if "jarak_pusat_kota_km" not in cols:
        cur.execute("ALTER TABLE calon_pendaftar ADD COLUMN jarak_pusat_kota_km REAL DEFAULT 15.0")
    cur.execute("CREATE TABLE IF NOT EXISTS hasil_evaluasi_fdss (eval_id INTEGER PRIMARY KEY AUTOINCREMENT, no_pendaftaran TEXT UNIQUE, skor_pakar REAL, indeks_fuzzy REAL, kategori_keputusan TEXT, flag_gugur INTEGER, keterangan TEXT, rincian_json TEXT, evaluated_at TEXT)")
    cur.execute("CREATE TABLE IF NOT EXISTS calon_penerima (nominasi_id INTEGER PRIMARY KEY AUTOINCREMENT, no_pendaftaran TEXT UNIQUE, nama_siswa TEXT, prodi TEXT, indeks_fuzzy REAL, peringkat_prodi INTEGER, diverifikasi_oleh TEXT, tanggal_nominasi TEXT, status_rekomendasi TEXT)")
    cur.execute("CREATE TABLE IF NOT EXISTS penetapan_final (sk_id INTEGER PRIMARY KEY AUTOINCREMENT, nomor_sk TEXT, no_pendaftaran TEXT UNIQUE, nama_siswa TEXT, asal_sekolah TEXT, prodi TEXT, indeks_fuzzy REAL, status_penetapan TEXT, ditetapkan_oleh TEXT, tanggal_penetapan TEXT)")
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur.execute("INSERT OR IGNORE INTO users (username, password_hash, nama_lengkap, role, created_at) VALUES (?, ?, ?, 'admin', ?)", ("admin", sha("adminunived2026"), "Admin Utama UNILED", now))
    cur.execute("INSERT OR IGNORE INTO users (username, password_hash, nama_lengkap, role, created_at) VALUES (?, ?, ?, 'operator', ?)", ("operator", sha("unived2026"), "Operator Kemahasiswaan", now))
    c.commit()
    c.close()

ensure_db()
cfg = load_rules("rules_config.json")

st.session_state.setdefault("auth", {"ok": False, "role": "publik", "user": "", "nama": "Publik", "no_pend": None})
auth = st.session_state["auth"]

st.markdown(f"""
<div class="hero-red">
    <div style="font-size:0.8rem;opacity:0.92;">🔴 LIVE WAL SYNC • {datetime.now().strftime('%d %b %Y %H:%M:%S')} WIB</div>
    <h1 style="margin:0.2rem 0;">🎓 SPK KIP Kuliah — Universitas Lembah Dempo</h1>
    <p style="margin:0;">Fuzzy Decision Support System (FDSS) + Kriteria ke-15 (Jarak Pusat Kota KM) • v{cfg['version']}</p>
</div>
""", unsafe_allow_html=True)

with st.sidebar:
    st.markdown(f"**Peran:** `{auth['role'].upper()}`")
    if auth["ok"] and st.button("Logout", use_container_width=True):
        st.session_state["auth"] = {"ok": False, "role": "publik", "user": "", "nama": "Publik", "no_pend": None}
        st.rerun()
    menu = ["🌐 Publikasi Umum", "🔐 Login / Daftar"]
    if auth["ok"] and auth["role"] == "pendaftar":
        menu = ["🌐 Publikasi Umum", "🎓 Portal Calon Pendaftar"]
    elif auth["ok"] and auth["role"] == "operator":
        menu = ["🌐 Publikasi Umum", "📋 Portal Operator"]
    elif auth["ok"] and auth["role"] == "admin":
        menu = ["🌐 Publikasi Umum", "📋 Portal Operator", "🛡️ Portal Admin"]
    portal = st.radio("Navigasi", menu)

c = conn_wal()
df_p = pd.read_sql_query("SELECT * FROM calon_pendaftar", c)
df_e = pd.read_sql_query("SELECT * FROM hasil_evaluasi_fdss", c)
df_sk = pd.read_sql_query("SELECT * FROM penetapan_final ORDER BY indeks_fuzzy DESC", c)
c.close()

if portal == "🌐 Publikasi Umum":
    k1, k2, k3, k4 = st.columns(4)
    k1.markdown(f"<div class='kpi-red'><span>Total Pendaftar</span><h2>{len(df_p)}</h2></div>", unsafe_allow_html=True)
    k2.markdown(f"<div class='kpi-red'><span>Terverifikasi</span><h2>{int((df_p['status_verifikasi']=='Terverifikasi').sum()) if not df_p.empty else 0}</h2></div>", unsafe_allow_html=True)
    k3.markdown(f"<div class='kpi-red'><span>Penetapan SK</span><h2>{len(df_sk)}</h2></div>", unsafe_allow_html=True)
    k4.markdown(f"<div class='kpi-red'><span>Prodi Aktif</span><h2>{df_p['prodi'].nunique() if not df_p.empty else 0}</h2></div>", unsafe_allow_html=True)
    if not df_e.empty:
        fig = px.histogram(df_e, x="indeks_fuzzy", color="kategori_keputusan", nbins=18, title="Distribusi Indeks Fuzzy", color_discrete_sequence=["#7F1D1D", "#B91C1C", "#DC2626", "#EF4444", "#FCA5A5"])
        st.plotly_chart(fig, use_container_width=True)
    no_cari = st.text_input("Cek Status berdasarkan No_Pendaftaran (NIK dimasking):")
    if no_cari:
        m = df_p.merge(df_e, on="no_pendaftaran", how="left")
        hit = m[m["no_pendaftaran"] == no_cari.strip()]
        if hit.empty:
            st.warning("Data tidak ditemukan.")
        else:
            row = hit.iloc[0].copy()
            row["nik"] = mask_nik(row["nik"])
            st.dataframe(pd.DataFrame([row[["no_pendaftaran", "nik", "nama_siswa", "prodi", "indeks_fuzzy", "kategori_keputusan", "status_verifikasi"]]]), hide_index=True, use_container_width=True)
    if not df_sk.empty:
        st.dataframe(df_sk, hide_index=True, use_container_width=True)

elif portal == "🔐 Login / Daftar":
    col1, col2 = st.columns(2)
    with col1:
        with st.form("login"):
            u = st.text_input("Username / No_Pendaftaran")
            pw = st.text_input("Password", type="password")
            if st.form_submit_button("Masuk"):
                conn = conn_wal()
                r = conn.execute("SELECT username, nama_lengkap, role, no_pendaftaran FROM users WHERE username=? AND password_hash=?", (u.strip(), sha(pw))).fetchone()
                conn.close()
                if r:
                    st.session_state["auth"] = {"ok": True, "user": r[0], "nama": r[1], "role": r[2], "no_pend": r[3]}
                    st.rerun()
                else:
                    st.error("Kredensial tidak valid.")
    with col2:
        with st.form("reg"):
            nama = st.text_input("Nama Lengkap")
            nik = st.text_input("NIK")
            pw = st.text_input("Password Baru", type="password")
            if st.form_submit_button("Daftar Pendaftar"):
                conn = conn_wal()
                urut = conn.execute("SELECT COUNT(*) FROM calon_pendaftar").fetchone()[0] + 1
                no_pend = f"KIP2026-{str(urut).zfill(4)}"
                now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                conn.execute("INSERT INTO users (username, password_hash, nama_lengkap, role, no_pendaftaran, created_at) VALUES (?, ?, ?, 'pendaftar', ?, ?)", (no_pend, sha(pw), nama, no_pend, now))
                conn.execute("INSERT INTO calon_pendaftar (no_pendaftaran, nik, nama_siswa, prodi, desil_dtsen, aktif_dtsen, updated_at) VALUES (?, ?, ?, 'Sistem Informasi', 'Desil 2', 'Aktif', ?)", (no_pend, nik, nama, now))
                conn.commit()
                conn.close()
                st.success(f"Akun dibuat: {no_pend}")

elif portal == "🎓 Portal Calon Pendaftar":
    no_pend = auth["no_pend"]
    me_df = df_p[df_p["no_pendaftaran"] == no_pend]
    me = me_df.iloc[0] if not me_df.empty else {}
    with st.form("form_lengkapi_kip"):
        c1, c2, c3 = st.columns(3)
        nama_s = c1.text_input("Nama Lengkap", value=str(me.get("nama_siswa", auth["nama"])))
        nik_s = c2.text_input("NIK", value=str(me.get("nik") or ""))
        sekolah_s = c3.text_input("Asal Sekolah", value=str(me.get("asal_sekolah") or ""))
        prodi_s = c1.selectbox("Program Studi", ["Informatika", "Sistem Informasi", "Manajemen", "Akuntansi", "Bisnis Digital"])
        desil_s = c2.selectbox("Desil DTSEN", ["Desil 1", "Desil 2", "Desil 3", "Desil 4", "Desil 5", "Desil 7"])
        jarak_s = c3.slider("Jarak Pusat Kota (KM)", 1.0, 60.0, float(me.get("jarak_pusat_kota_km") or 15.0), 0.5)
        gaji_s = c1.selectbox("Penghasilan Ayah", ["Tidak Berpenghasilan", "< Rp 1.000.000 / bulan", "Rp 1.000.000 – Rp 2.500.000 / bulan", "> Rp 4.000.000 / bulan"])
        if st.form_submit_button("Simpan & Evaluasi FDSS"):
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            conn = conn_wal()
            conn.execute("UPDATE calon_pendaftar SET nama_siswa=?, nik=?, asal_sekolah=?, prodi=?, desil_dtsen=?, jarak_pusat_kota_km=?, penghasilan_ayah=?, updated_at=? WHERE no_pendaftaran=?", (nama_s, nik_s, sekolah_s, prodi_s, desil_s, jarak_s, gaji_s, now, no_pend))
            row = pd.read_sql_query("SELECT * FROM calon_pendaftar WHERE no_pendaftaran=?", conn, params=(no_pend,)).iloc[0]
            res = evaluate_applicant(row, cfg)
            conn.execute("INSERT OR REPLACE INTO hasil_evaluasi_fdss (no_pendaftaran, skor_pakar, indeks_fuzzy, kategori_keputusan, flag_gugur, keterangan, rincian_json, evaluated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (no_pend, res["Skor_Pakar"], res["Indeks_Fuzzy"], res["Kategori_Keputusan"], int(res["Flag_Gugur"]), res["Keterangan"], json.dumps(res["Detail_Poin"]), now))
            conn.commit()
            conn.close()
            st.success(f"Tersimpan! Indeks Fuzzy: {res['Indeks_Fuzzy']} ({res['Kategori_Keputusan']})")

elif portal == "📋 Portal Operator":
    ambang = st.slider("What-If Analysis (Ambang Minimal Indeks Fuzzy)", 0.0, 1.0, float(cfg["fuzzy_membership"]["layak_min"]), 0.02)
    merged = df_p.merge(df_e, on="no_pendaftaran", how="left")
    merged["Flag_Gugur"] = merged["flag_gugur"].fillna(1).astype(bool)
    merged["Indeks_Fuzzy"] = merged["indeks_fuzzy"].fillna(0.0)
    merged["Skor_Pakar"] = merged["skor_pakar"].fillna(0.0)
    ranked = rank_candidates_with_tie_break(merged)
    lolos = ranked[(~ranked["Flag_Gugur"]) & (ranked["Indeks_Fuzzy"] >= ambang)]
    st.info(f"Kandidat lolos pada ambang {ambang:.2f}: **{len(lolos)}** mahasiswa.")
    st.dataframe(ranked[["Peringkat", "Status_Administratif", "no_pendaftaran", "nama_siswa", "prodi", "jarak_pusat_kota_km", "indeks_fuzzy", "kategori_keputusan", "status_verifikasi"]], hide_index=True, use_container_width=True)
    if st.button("Ekspor Nominasi ke calon_penerima"):
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = conn_wal()
        for i, (_, r) in enumerate(lolos.iterrows(), start=1):
            conn.execute("INSERT OR REPLACE INTO calon_penerima (no_pendaftaran, nama_siswa, prodi, indeks_fuzzy, peringkat_prodi, diverifikasi_oleh, tanggal_nominasi, status_rekomendasi) VALUES (?, ?, ?, ?, ?, ?, ?, 'Direkomendasikan')", (r["no_pendaftaran"], r["nama_siswa"], r["prodi"], float(r["Indeks_Fuzzy"]), i, auth["user"], now))
        conn.commit()
        conn.close()
        st.success("Nominasi tersimpan.")

    st.divider()
    st.subheader("📝 Verifikasi Berkas & Catatan Lapangan")
    if not df_p.empty:
        pilihan_no = st.selectbox("Pilih No_Pendaftaran:", df_p["no_pendaftaran"].tolist())
        data_pilihan = df_p[df_p["no_pendaftaran"] == pilihan_no].iloc[0]
        opsi = ["Menunggu Verifikasi", "Terverifikasi", "Perlu Visitasi Rumah", "Ditolak Administrasi"]
        idx_o = opsi.index(data_pilihan["status_verifikasi"]) if data_pilihan["status_verifikasi"] in opsi else 0
        with st.form("form_verifikasi"):
            st_baru = st.selectbox("Status Verifikasi", opsi, index=idx_o)
            ct_baru = st.text_area("Catatan Operator / Visitasi", value=str(data_pilihan["catatan_operator"] or ""))
            if st.form_submit_button("Simpan Status Verifikasi"):
                now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                conn = conn_wal()
                conn.execute("UPDATE calon_pendaftar SET status_verifikasi=?, catatan_operator=?, updated_at=? WHERE no_pendaftaran=?", (st_baru, ct_baru.strip(), now, pilihan_no))
                conn.commit()
                conn.close()
                st.success(f"Status {pilihan_no} diperbarui menjadi **{st_baru}**.")
                st.rerun()

elif portal == "🛡️ Portal Admin":
    jarak_p1 = st.number_input("Bobot Kriteria ke-15 (>30 KM)", value=int(cfg["jarak_pusat_kota_km"]["p1_gt_30"]))
    no_sk = st.text_input("Nomor SK Rektor", value="SK/042/UNIVED-KIP/2026")
    c1, c2 = st.columns(2)
    if c1.button("Auto-Backup + Simpan Aturan + Re-Evaluate"):
        os.makedirs(BACKUP_DIR, exist_ok=True)
        shutil.copy2("rules_config.json", os.path.join(BACKUP_DIR, f"rules_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"))
        cfg["jarak_pusat_kota_km"]["p1_gt_30"] = jarak_p1
        cfg["last_updated"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open("rules_config.json", "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=4)
        total = batch_reevaluate_sqlite(DB_FILE, cfg, actor=auth["user"])
        st.success(f"Backup & re-evaluasi selesai ({total} pendaftar).")
    if c2.button("Terbitkan SK ke penetapan_final"):
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = conn_wal()
        nom = pd.read_sql_query("SELECT * FROM calon_penerima ORDER BY indeks_fuzzy DESC LIMIT 15", conn)
        for _, r in nom.iterrows():
            p = df_p[df_p["no_pendaftaran"] == r["no_pendaftaran"]]
            sekolah = p["asal_sekolah"].iloc[0] if not p.empty else "-"
            conn.execute("INSERT OR REPLACE INTO penetapan_final (nomor_sk, no_pendaftaran, nama_siswa, asal_sekolah, prodi, indeks_fuzzy, status_penetapan, ditetapkan_oleh, tanggal_penetapan) VALUES (?, ?, ?, ?, ?, ?, 'DITETAPKAN SEBAGAI PENERIMA KIP KULIAH', ?, ?)", (no_sk, r["no_pendaftaran"], r["nama_siswa"], sekolah, r["prodi"], float(r["indeks_fuzzy"]), auth["user"], now))
        conn.commit()
        conn.close()
        st.success(f"SK {no_sk} diterbitkan.")
