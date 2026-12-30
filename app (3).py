import json, sqlite3, hashlib
from datetime import datetime
import pandas as pd
import plotly.express as px
import streamlit as st
from fdss_engine import load_rules, evaluate_applicant

st.set_page_config(page_title="SPK KIP Kuliah - Universitas Lembah Dempo", page_icon="🎓", layout="wide")
st.markdown("""
<style>
    .hero-header { background: linear-gradient(135deg, #064E3B 0%, #0F4C5C 55%, #134E4A 100%); padding: 1.8rem 2.2rem; border-radius: 18px; color: #FFFFFF; margin-bottom: 1.2rem; border-left: 7px solid #F59E0B; }
    .kpi-card { background: #F0FDFA; padding: 1.1rem; border-radius: 14px; border: 1px solid #99F6E4; text-align: center; }
    .kpi-card span { font-size: 0.78rem; font-weight: 700; color: #0F766E; text-transform: uppercase; }
    .kpi-card h2 { font-size: 1.8rem; font-weight: 800; margin: 0.2rem 0 0 0; color: #064E3B; }
</style>
""", unsafe_allow_html=True)

DB_FILE = "data_kip_persisten.db"
def hash_pwd(p): return hashlib.sha256(p.encode("utf-8")).hexdigest()
def get_conn():
    conn = sqlite3.connect(DB_FILE, timeout=30, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn
def mask_nik(nik):
    s = str(nik)
    return (s[:6] + "******" + s[-4:]) if len(s) >= 12 else "****"

cfg = load_rules("rules_config.json")
if "logged_in" not in st.session_state:
    st.session_state.logged_in, st.session_state.user_role, st.session_state.nama_lengkap, st.session_state.no_pendaftaran = False, "publik", "Publik", None

st.markdown(f"""<div class="hero-header"><h1>🎓 SPK Seleksi KIP Kuliah • Universitas Lembah Dempo</h1><p>FDSS Centroid • 15 Kriteria • v{cfg['version']}</p></div>""", unsafe_allow_html=True)

nav = ["🌐 Portal Publik"] + (["🔐 Login"] if not st.session_state.logged_in else (["🎓 Pendaftar"] if st.session_state.user_role=="pendaftar" else (["📋 Operator & What-If"] if st.session_state.user_role=="operator" else ["🛡️ Admin", "📋 Operator & What-If"])))
pilihan = st.sidebar.radio("Navigasi:", nav)

if pilihan == "🌐 Portal Publik":
    conn = get_conn()
    df_p = pd.read_sql_query("SELECT p.no_pendaftaran, p.nik, p.nama_siswa, p.prodi, p.desil_dtsen, p.jarak_kota_km, e.indeks_fuzzy, e.kategori_keputusan FROM calon_pendaftar p LEFT JOIN hasil_evaluasi_fdss e ON p.no_pendaftaran=e.no_pendaftaran", conn)
    conn.close()
    c1, c2, c3 = st.columns(3)
    c1.markdown(f"<div class='kpi-card'><span>Total Pendaftar</span><h2>{len(df_p)}</h2></div>", unsafe_allow_html=True)
    c2.markdown(f"<div class='kpi-card'><span>Sangat Layak</span><h2>{(df_p['kategori_keputusan']=='SANGAT LAYAK').sum()}</h2></div>", unsafe_allow_html=True)
    c3.markdown(f"<div class='kpi-card'><span>Prodi</span><h2>{df_p['prodi'].nunique()}</h2></div>", unsafe_allow_html=True)
    st.plotly_chart(px.histogram(df_p, x="indeks_fuzzy", color="kategori_keputusan", nbins=18), use_container_width=True)
    q = st.text_input("Cek No. Pendaftaran (Privasi NIK):")
    if q:
        m = df_p[df_p["no_pendaftaran"] == q.strip()]
        if not m.empty:
            r = m.iloc[0]
            st.success(f"{r['nama_siswa']} | NIK: {mask_nik(r['nik'])} | {r['indeks_fuzzy']} ({r['kategori_keputusan']})")
elif pilihan == "🔐 Login":
    with st.form("lf"):
        u, p = st.text_input("Username"), st.text_input("Password", type="password")
        if st.form_submit_button("Masuk"):
            conn = get_conn()
            row = conn.cursor().execute("SELECT username, nama_lengkap, role, no_pendaftaran FROM users WHERE username=? AND password_hash=?", (u.strip(), hash_pwd(p))).fetchone()
            conn.close()
            if row:
                st.session_state.logged_in, (_, st.session_state.nama_lengkap, st.session_state.user_role, st.session_state.no_pendaftaran) = True, row
                st.rerun()
elif pilihan == "📋 Operator & What-If":
    conn = get_conn()
    df_op = pd.read_sql_query("SELECT p.no_pendaftaran, p.nama_siswa, p.prodi, p.jarak_kota_km, e.indeks_fuzzy FROM calon_pendaftar p JOIN hasil_evaluasi_fdss e ON p.no_pendaftaran=e.no_pendaftaran WHERE e.flag_gugur=0 ORDER BY e.indeks_fuzzy DESC", conn)
    conn.close()
    sl = st.slider("Ambang Sangat Layak:", 0.5, 0.9, float(cfg["fuzzy_membership"]["sangat_layak_min"]), 0.01)
    st.metric("Jumlah Lolos Sangat Layak", int((df_op["indeks_fuzzy"] >= sl).sum()))
    st.dataframe(df_op, use_container_width=True, hide_index=True)
elif pilihan == "🛡️ Admin":
    if st.button("Batch Re-Evaluation"):
        conn = get_conn()
        df_re = pd.read_sql_query("SELECT * FROM calon_pendaftar", conn)
        now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        for _, r in df_re.iterrows():
            mp = {"Aktif DTSEN": r["aktif_dtsen"], "Desil DTSEN": r["desil_dtsen"], "No. KIP": r["no_kip"], "No. KKS": r["no_kks"], "Pekerjaan Ayah": r["pekerjaan_ayah"], "Pekerjaan Ibu": r["pekerjaan_ibu"], "Penghasilan Ayah": r["penghasilan_ayah"], "Penghasilan Ibu": r["penghasilan_ibu"], "Kepemilikan Rumah": r["kepemilikan_rumah"], "Sumber Listrik": r["sumber_listrik"], "Luas Tanah": r["luas_tanah"], "Luas Bangunan": r["luas_bangunan"], "Sumber Air": r["sumber_air"], "MCK": r["mck"], "Prestasi Siswa": r["prestasi_siswa"], "Jumlah Tanggungan": r["jumlah_tanggungan"], "Jarak Pusat Kota (KM)": r["jarak_kota_km"]}
            res = evaluate_applicant(mp, cfg)
            conn.execute("UPDATE hasil_evaluasi_fdss SET skor_pakar=?, indeks_fuzzy=?, kategori_keputusan=?, flag_gugur=?, keterangan=?, rincian_json=?, evaluated_at=? WHERE no_pendaftaran=?", (res["Skor_Pakar"], res["Indeks_Fuzzy"], res["Kategori_Keputusan"], 1 if res["Flag_Gugur"] else 0, res["Keterangan"], json.dumps(res["Detail_Poin"]), now_s, r["no_pendaftaran"]))
        conn.commit(); conn.close()
        st.success("Selesai!")
