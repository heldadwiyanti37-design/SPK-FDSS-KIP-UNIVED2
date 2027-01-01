import os, io, json, shutil, sqlite3, hashlib
from datetime import datetime
import pandas as pd
import plotly.express as px
import streamlit as st
from fdss_engine import load_rules, evaluate_applicant

st.set_page_config(page_title="SPK KIP Kuliah Unived", page_icon="🎓", layout="wide")
st.markdown("<style>.hero{background:linear-gradient(125deg,#0f172a,#1d4ed8);color:#fff;padding:1.3rem 1.7rem;border-radius:14px;border-left:6px solid #f59e0b;margin-bottom:1rem;}.kpi{background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:.9rem 1rem;}.kpi h2{margin:.2rem 0 0;color:#0f172a;}</style>", unsafe_allow_html=True)

DB_FILE = "data_kip_persisten.db"
BACKUP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "05_SISTEM_UPDATE_AMAN", "backup_otomatis"))

def hash_pwd(p): return hashlib.sha256(p.encode("utf-8")).hexdigest()
def mask_nik(n): s = str(n or "").strip(); return s[:4] + "********" + s[-4:] if len(s) >= 8 else "****"
def get_db_connection():
    conn = sqlite3.connect(DB_FILE, timeout=30, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL;"); conn.execute("PRAGMA synchronous=NORMAL;"); return conn

def init_database():
    conn = get_db_connection(); c = conn.cursor()
    c.execute("CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, nama_lengkap TEXT NOT NULL, role TEXT NOT NULL, no_pendaftaran TEXT, created_at TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS calon_pendaftar (no_pendaftaran TEXT PRIMARY KEY, nik TEXT, nama_siswa TEXT NOT NULL, asal_sekolah TEXT, prodi TEXT, aktif_dtsen TEXT, desil_dtsen TEXT, no_kip TEXT, no_kks TEXT, pekerjaan_ayah TEXT, pekerjaan_ibu TEXT, penghasilan_ayah TEXT, penghasilan_ibu TEXT, kepemilikan_rumah TEXT, sumber_listrik TEXT, luas_tanah TEXT, luas_bangunan TEXT, sumber_air TEXT, mck TEXT, prestasi_siswa TEXT, jumlah_tanggungan TEXT, jarak_pusat_kota_km REAL DEFAULT 15.0, status_verifikasi TEXT DEFAULT 'Menunggu Verifikasi', catatan_operator TEXT DEFAULT '', updated_at TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS hasil_evaluasi_fdss (eval_id INTEGER PRIMARY KEY AUTOINCREMENT, no_pendaftaran TEXT UNIQUE, skor_pakar REAL, indeks_fuzzy REAL, kategori_keputusan TEXT, flag_gugur INTEGER, keterangan TEXT, rincian_json TEXT, evaluated_at TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS calon_penerima (nominasi_id INTEGER PRIMARY KEY AUTOINCREMENT, no_pendaftaran TEXT UNIQUE, nama_siswa TEXT, prodi TEXT, indeks_fuzzy REAL, peringkat_prodi INTEGER, diverifikasi_oleh TEXT, tanggal_nominasi TEXT, status_rekomendasi TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS penetapan_final (sk_id INTEGER PRIMARY KEY AUTOINCREMENT, nomor_sk TEXT, no_pendaftaran TEXT UNIQUE, nama_siswa TEXT, asal_sekolah TEXT, prodi TEXT, indeks_fuzzy REAL, status_penetapan TEXT, ditetapkan_oleh TEXT, tanggal_penetapan TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS audit_trail_evaluasi (audit_id INTEGER PRIMARY KEY AUTOINCREMENT, config_version TEXT, total_record INTEGER, triggered_by TEXT, catatan TEXT, logged_at TEXT)")
    cols = [col[1] for col in c.execute("PRAGMA table_info(calon_pendaftar)").fetchall()]
    if "jarak_pusat_kota_km" not in cols:
        c.execute("ALTER TABLE calon_pendaftar ADD COLUMN jarak_pusat_kota_km REAL DEFAULT 15.0")
    now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c.execute("INSERT OR IGNORE INTO users (username,password_hash,nama_lengkap,role,created_at) VALUES (?,?,?,'admin',?)", ("admin", hash_pwd("adminunived2026"), "Admin Unived", now_s))
    c.execute("INSERT OR IGNORE INTO users (username,password_hash,nama_lengkap,role,created_at) VALUES (?,?,?,'operator',?)", ("operator", hash_pwd("unived2026"), "Operator Unived", now_s))
    conn.commit(); conn.close()

init_database()
cfg = load_rules("rules_config.json")
st.session_state.setdefault("logged_in", False); st.session_state.setdefault("user_role", "publik")
st.session_state.setdefault("username", ""); st.session_state.setdefault("nama_lengkap", "Pengunjung Publik"); st.session_state.setdefault("no_pendaftaran", None)

st.markdown(f"<div class='hero'><h2 style='margin:0;'>🎓 SPK KIP Kuliah • Universitas Lembah Dempo</h2><small>FDSS 15 Kriteria • SQLite WAL • {datetime.now().strftime('%d %b %Y %H:%M:%S')} WIB</small></div>", unsafe_allow_html=True)

with st.sidebar:
    st.markdown(f"**{st.session_state.nama_lengkap}** (`{st.session_state.user_role.upper()}`)")
    if st.session_state.logged_in and st.button("Logout", use_container_width=True):
        st.session_state.logged_in = False; st.session_state.user_role = "publik"; st.rerun()
    nav_options = ["🌐 Publikasi Umum"] + (["🔐 Login / Daftar"] if not st.session_state.logged_in else (["🎓 Portal Pendaftar"] if st.session_state.user_role == "pendaftar" else (["📋 Portal Operator"] if st.session_state.user_role == "operator" else ["🛡️ Portal Admin", "📋 Portal Operator"])))
    selected_portal = st.radio("Navigasi:", nav_options)
    if st.button("🔄 Refresh", use_container_width=True): st.rerun()

conn = get_db_connection()
df_p = pd.read_sql_query("SELECT * FROM calon_pendaftar", conn)
df_e = pd.read_sql_query("SELECT * FROM hasil_evaluasi_fdss", conn)
df_sk = pd.read_sql_query("SELECT * FROM penetapan_final ORDER BY indeks_fuzzy DESC", conn)
conn.close()
df_j = df_p.merge(df_e, on="no_pendaftaran", how="left")

if selected_portal == "🌐 Publikasi Umum":
    c1, c2, c3 = st.columns(3)
    c1.markdown(f"<div class='kpi'><small>Total Pendaftar</small><h2>{len(df_j)}</h2></div>", unsafe_allow_html=True)
    c2.markdown(f"<div class='kpi'><small>Lolos Veto</small><h2>{int((df_j['flag_gugur']==0).sum()) if not df_j.empty else 0}</h2></div>", unsafe_allow_html=True)
    c3.markdown(f"<div class='kpi'><small>SK Final</small><h2>{len(df_sk)}</h2></div>", unsafe_allow_html=True)
    if not df_j.empty:
        st.plotly_chart(px.histogram(df_j, x="kategori_keputusan", color="kategori_keputusan", title="Distribusi FDSS"), use_container_width=True)
    no_q = st.text_input("Cek No_Pendaftaran:", "KIP2026-0001")
    hit = df_j[df_j["no_pendaftaran"] == no_q.strip()]
    if not hit.empty:
        r = hit.iloc[0].copy(); r["nik"] = mask_nik(r["nik"])
        st.dataframe(pd.DataFrame([r[["no_pendaftaran", "nik", "nama_siswa", "prodi", "jarak_pusat_kota_km", "indeks_fuzzy", "kategori_keputusan"]]]), use_container_width=True, hide_index=True)
    if not df_sk.empty: st.dataframe(df_sk, use_container_width=True, hide_index=True)

elif selected_portal == "🔐 Login / Daftar":
    l1, l2 = st.columns(2)
    with l1:
        with st.form("login"):
            u = st.text_input("Username / No Pendaftaran"); p = st.text_input("Password", type="password")
            if st.form_submit_button("Masuk", use_container_width=True):
                c = get_db_connection()
                row = c.execute("SELECT username,nama_lengkap,role,no_pendaftaran FROM users WHERE username=? AND password_hash=?", (u.strip(), hash_pwd(p))).fetchone()
                c.close()
                if row:
                    st.session_state.logged_in = True; st.session_state.username, st.session_state.nama_lengkap, st.session_state.user_role, st.session_state.no_pendaftaran = row; st.rerun()
                else: st.error("Login gagal.")
    with l2:
        with st.form("reg"):
            nama = st.text_input("Nama Lengkap"); nik = st.text_input("NIK"); jarak = st.number_input("Jarak Pusat Kota (KM)", 0.0, 200.0, 15.0, 0.5); pwd = st.text_input("Password", type="password")
            if st.form_submit_button("Daftar", use_container_width=True) and nama.strip() and pwd.strip():
                c = get_db_connection()
                no_baru = f"KIP2026-{str(c.execute('SELECT COUNT(*) FROM calon_pendaftar').fetchone()[0] + 1).zfill(4)}"
                now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                c.execute("INSERT INTO users (username,password_hash,nama_lengkap,role,no_pendaftaran,created_at) VALUES (?,?,?,'pendaftar',?,?)", (no_baru, hash_pwd(pwd), nama.strip(), no_baru, now_s))
                c.execute("INSERT INTO calon_pendaftar (no_pendaftaran,nik,nama_siswa,jarak_pusat_kota_km,status_verifikasi,updated_at) VALUES (?,?,?,?,'Belum Melengkapi Biodata',?)", (no_baru, nik.strip(), nama.strip(), float(jarak), now_s))
                c.commit(); c.close(); st.success(f"No Pendaftaran: **{no_baru}**")

elif selected_portal == "🎓 Portal Pendaftar":
    no_p = st.session_state.no_pendaftaran
    me_df = df_p[df_p["no_pendaftaran"] == no_p]
    me = me_df.iloc[0] if not me_df.empty else {}
    with st.form("mhs"):
        nama = st.text_input("Nama", value=str(me.get("nama_siswa", no_p)))
        prodi = st.selectbox("Prodi", ["Informatika", "Sistem Informasi", "Manajemen", "Akuntansi", "Bisnis Digital"])
        dtsen = st.selectbox("DTSEN", ["Aktif", "Tidak Aktif"]); desil = st.selectbox("Desil", ["Desil 1", "Desil 2", "Desil 3", "Desil 4", "Desil 5", "Desil 7"])
        jarak = st.number_input("Jarak Pusat Kota (KM)", 0.0, 200.0, float(me.get("jarak_pusat_kota_km") or 15.0), 0.5)
        if st.form_submit_button("Simpan & Evaluasi", use_container_width=True):
            res = evaluate_applicant({"Aktif DTSEN": dtsen, "Desil DTSEN": desil, "Jarak Pusat Kota (KM)": float(jarak)}, cfg)
            now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            c = get_db_connection()
            c.execute("INSERT OR REPLACE INTO calon_pendaftar (no_pendaftaran,nama_siswa,prodi,aktif_dtsen,desil_dtsen,jarak_pusat_kota_km,status_verifikasi,updated_at) VALUES (?,?,?,?,?,?,'Menunggu Verifikasi',?)", (no_p, nama, prodi, dtsen, desil, float(jarak), now_s))
            c.execute("INSERT OR REPLACE INTO hasil_evaluasi_fdss (no_pendaftaran,skor_pakar,indeks_fuzzy,kategori_keputusan,flag_gugur,keterangan,rincian_json,evaluated_at) VALUES (?,?,?,?,?,?,?,?)", (no_p, res["Skor_Pakar"], res["Indeks_Fuzzy"], res["Kategori_Keputusan"], int(res["Flag_Gugur"]), res["Keterangan"], json.dumps(res["Detail_Poin"]), now_s))
            c.commit(); c.close(); st.success(f"Indeks Fuzzy: {res['Indeks_Fuzzy']} ({res['Kategori_Keputusan']})")

elif selected_portal == "📋 Portal Operator":
    amb = st.slider("What-If Ambang Layak (μ):", 0.10, 0.95, float(cfg["fuzzy_membership"]["layak_min"]), 0.05)
    lolos = df_j[(df_j["flag_gugur"] == 0) & (df_j["indeks_fuzzy"] >= amb)]
    st.info(f"Estimasi lolos: **{len(lolos)}** pendaftar.")
    st.dataframe(df_j[["no_pendaftaran", "nama_siswa", "prodi", "desil_dtsen", "jarak_pusat_kota_km", "indeks_fuzzy", "kategori_keputusan"]].sort_values("indeks_fuzzy", ascending=False), use_container_width=True, hide_index=True)
    if st.button("Simpan Top-15 Nominasi", use_container_width=True):
        now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        c = get_db_connection()
        for rank_i, (_, r) in enumerate(lolos.sort_values("indeks_fuzzy", ascending=False).head(15).iterrows(), start=1):
            c.execute("INSERT OR REPLACE INTO calon_penerima (no_pendaftaran,nama_siswa,prodi,indeks_fuzzy,peringkat_prodi,diverifikasi_oleh,tanggal_nominasi,status_rekomendasi) VALUES (?,?,?,?,?,'operator',?,'Direkomendasikan')", (r["no_pendaftaran"], r["nama_siswa"], r["prodi"], float(r["indeks_fuzzy"]), rank_i, now_s))
        c.commit(); c.close(); st.success("Nominasi tersimpan.")

else:
    c1, c2, c3 = st.columns(3)
    b_dtsen = c1.number_input("Bobot Aktif DTSEN", value=int(cfg["bobot_khusus"]["aktif_dtsen"]))
    no_sk = c2.text_input("Nomor SK", "SK/042/UNIVED-KIP/2026"); kuota = c3.number_input("Kuota SK", 1, 200, 10)
    if st.button("🛡️ Auto-Backup & Batch Re-Evaluation", use_container_width=True):
        os.makedirs(BACKUP_DIR, exist_ok=True)
        if os.path.exists(DB_FILE): shutil.copy2(DB_FILE, os.path.join(BACKUP_DIR, f"bak_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"))
        cfg["bobot_khusus"]["aktif_dtsen"] = int(b_dtsen); now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S"); cfg["last_updated"] = now_s
        with open("rules_config.json", "w", encoding="utf-8") as f: json.dump(cfg, f, indent=4)
        c = get_db_connection()
        for _, r in df_p.iterrows():
            res = evaluate_applicant(dict(r), cfg)
            c.execute("UPDATE hasil_evaluasi_fdss SET skor_pakar=?,indeks_fuzzy=?,kategori_keputusan=?,flag_gugur=?,keterangan=?,rincian_json=?,evaluated_at=? WHERE no_pendaftaran=?", (res["Skor_Pakar"], res["Indeks_Fuzzy"], res["Kategori_Keputusan"], int(res["Flag_Gugur"]), res["Keterangan"], json.dumps(res["Detail_Poin"]), now_s, r["no_pendaftaran"]))
        c.execute("INSERT INTO audit_trail_evaluasi (config_version,total_record,triggered_by,catatan,logged_at) VALUES (?,?,?,?,?)", (cfg["version"], len(df_p), st.session_state.username or "admin", "Batch Re-Evaluation", now_s))
        c.commit(); c.close(); st.success("Re-evaluation & audit trail selesai.")
    if st.button("🏅 Terbitkan SK Final", use_container_width=True):
        c = get_db_connection()
        nom = pd.read_sql_query("SELECT * FROM calon_penerima ORDER BY indeks_fuzzy DESC LIMIT ?", c, params=(int(kuota),))
        now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        for _, r in nom.iterrows():
            p_row = df_p[df_p["no_pendaftaran"] == r["no_pendaftaran"]]
            sek = p_row.iloc[0]["asal_sekolah"] if not p_row.empty else "-"
            c.execute("INSERT OR REPLACE INTO penetapan_final (nomor_sk,no_pendaftaran,nama_siswa,asal_sekolah,prodi,indeks_fuzzy,status_penetapan,ditetapkan_oleh,tanggal_penetapan) VALUES (?,?,?,?,?,?,'DITETAPKAN SEBAGAI PENERIMA KIP KULIAH','admin',?)", (no_sk, r["no_pendaftaran"], r["nama_siswa"], sek, r["prodi"], float(r["indeks_fuzzy"]), now_s))
        c.commit(); c.close(); st.success("SK Final tersimpan.")
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        df_j.to_excel(w, index=False, sheet_name="Pendaftar_FDSS"); df_sk.to_excel(w, index=False, sheet_name="SK_Final")
    st.download_button("📥 Unduh Excel", data=buf.getvalue(), file_name="Laporan_KIP_Unived.xlsx", use_container_width=True)
