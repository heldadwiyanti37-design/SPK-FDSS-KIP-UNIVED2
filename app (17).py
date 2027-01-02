import copy, hashlib, io, json, os, shutil, sqlite3, time
from datetime import datetime
import pandas as pd, plotly.express as px, streamlit as st
from fdss_engine import compute_dynamic_score_bounds, evaluate_applicant, load_rules, rank_applicants_fair

st.set_page_config(page_title="Portal Informasi & Transparansi Seleksi KIP Kuliah | UNIVED", page_icon="🎓", layout="wide")
st.markdown("""<style id="app_theme">
.stApp{background:radial-gradient(circle at top right,#ffe4e6 0%,#fdf2f2 48%,#f7e8e8 100%);}
.block-container{padding-top:0.85rem;padding-bottom:2.5rem;max-width:1300px;}
[data-testid="stSidebar"]{background:linear-gradient(180deg,#fff5f5 0%,#ffe4e6 100%);border-right:1px solid #fda4af;}
section[data-testid="stSidebar"]>div:first-child{padding-top:0.85rem!important;}
.sb-profile{background:#ffffff;border:1px solid #fecdd3;border-radius:16px;padding:16px 14px;margin-bottom:12px;box-shadow:0 6px 16px rgba(127,29,29,.08);text-align:center;}
.sb-avatar{width:64px;height:64px;border-radius:50%;background:linear-gradient(135deg,#7f1d1d,#dc2626);color:#fff;display:flex;align-items:center;justify-content:center;font-size:28px;margin:0 auto 10px auto;border:3px solid #ffe4e6;box-shadow:0 6px 14px rgba(153,27,27,.18);}
.sb-badge{display:inline-block;background:#450a0a;color:#fff;font-size:10px;font-weight:700;padding:4px 12px;border-radius:999px;letter-spacing:.05em;margin-bottom:6px;}
.sb-name{font-weight:800;color:#2b0b0e;font-size:13.5px;margin:2px 0 0 0;}
.sb-meta{font-size:11px;color:#7f1d1d;margin-top:10px;padding-top:8px;border-top:1px solid #fecdd3;font-weight:600;}
.sb-nav-title{font-size:12px;font-weight:800;color:#450a0a;margin:10px 0 8px 2px;letter-spacing:.04em;}
div[data-testid="stSidebar"] div[role="radiogroup"]{display:flex;flex-direction:column;gap:7px;}
div[data-testid="stSidebar"] div[role="radiogroup"]>label{background:#ffffff;border:1px solid #fecdd3;border-radius:12px;padding:9px 12px;margin:0!important;box-shadow:0 2px 6px rgba(127,29,29,.04);transition:all .15s ease;}
div[data-testid="stSidebar"] div[role="radiogroup"]>label:hover{background:#fff1f2;border-color:#f87171;transform:translateX(2px);}
div[data-testid="stSidebar"] div[role="radiogroup"]>label:has(input:checked){background:linear-gradient(135deg,#7f1d1d 0%,#b91c1c 100%);border-color:#7f1d1d;box-shadow:0 6px 14px rgba(153,27,27,.20);}
div[data-testid="stSidebar"] div[role="radiogroup"]>label:has(input:checked) *{color:#fff!important;font-weight:700!important;}
.hero-banner{background:linear-gradient(135deg,#450a0a 0%,#7f1d1d 55%,#b91c1c 100%);color:#fff;padding:22px 26px;border-radius:16px;margin-bottom:18px;border:1px solid rgba(254,205,211,.35);border-bottom:4px solid #fb7185;box-shadow:0 12px 28px rgba(127,29,29,.22);}
.hero-banner h2{margin:0 0 6px 0;color:#fff!important;font-size:clamp(1.2rem,2vw,1.75rem)!important;line-height:1.25!important;}
.hero-badge{display:inline-block;background:rgba(255,255,255,.16);border:1px solid rgba(255,255,255,.25);padding:4px 12px;border-radius:999px;font-size:11px;font-weight:700;margin-bottom:8px;}
.auth-card{background:#ffffff;border:1px solid #fecdd3;border-top:4px solid #991b1b;border-radius:16px;padding:22px 24px;box-shadow:0 8px 20px rgba(127,29,29,.08);margin-bottom:16px;}
.auth-title{margin:0 0 14px 0;font-size:1.35rem;font-weight:800;color:#450a0a;display:flex;align-items:center;gap:8px;}
.status-card{background:#fff;border-radius:14px;padding:20px 22px;border:1px solid #fecdd3;border-left:6px solid #991b1b;box-shadow:0 6px 16px rgba(127,29,29,.08);margin:12px 0 16px 0;}
.status-lolos{border-left-color:#15803d;}.status-tunggu{border-left-color:#d97706;}.status-gugur{border-left-color:#7f1d1d;}
.pill{display:inline-block;padding:4px 12px;border-radius:999px;font-size:11.5px;font-weight:700;}
.pill-lolos{background:#dcfce7;color:#166534;}.pill-tunggu{background:#fef3c7;color:#92400e;}.pill-gugur{background:#ffe4e6;color:#881337;}
.section-note{background:#fff;border:1px solid #fecdd3;border-left:4px solid #b91c1c;border-radius:12px;padding:12px 16px;font-size:13px;color:#4c0519;margin-bottom:14px;}
div[data-testid="metric-container"]{background:#fff;border:1px solid #fecdd3;border-top:4px solid #991b1b;padding:14px 16px;border-radius:14px;box-shadow:0 6px 16px rgba(127,29,29,.06);min-height:108px;}
div[data-testid="stMetricLabel"]>div{white-space:normal!important;line-height:1.25!important;color:#881337!important;font-weight:700!important;}
div[data-testid="stMetricValue"]{color:#450a0a!important;font-weight:800!important;}
.stButton>button[kind="primary"],.stFormSubmitButton>button[kind="primary"]{background:linear-gradient(135deg,#991b1b 0%,#dc2626 100%);border:none;color:#fff;border-radius:10px;font-weight:700;}
.stButton>button[kind="primary"]:hover,.stFormSubmitButton>button[kind="primary"]:hover{background:linear-gradient(135deg,#7f1d1d 0%,#b91c1c 100%);}
.stTabs [aria-selected="true"]{color:#991b1b!important;border-bottom-color:#b91c1c!important;font-weight:700!important;}
.footer-note{text-align:center;color:#881337;font-size:12px;margin-top:28px;padding-top:12px;border-top:1px solid #fecdd3;}
</style>
<style id="hdr_pink_patch">
[data-testid="stHeader"],header[data-testid="stHeader"],div[data-testid="stToolbar"],div[data-testid="stDecoration"]{background:linear-gradient(90deg,#fdf5f5 0%,#fae6e6 55%,#f7e8e8 100%)!important;border-bottom:1px solid #fecdd3!important;box-shadow:none!important;}
[data-testid="stHeader"] button,[data-testid="stHeader"] a,[data-testid="stHeader"] span,div[data-testid="stToolbar"] button,div[data-testid="stToolbar"] a,div[data-testid="stToolbar"] span{color:#450a0a!important;fill:#450a0a!important;}
[data-testid="stHeader"] svg,div[data-testid="stToolbar"] svg{color:#7f1d1d!important;fill:#7f1d1d!important;}
</style>""", unsafe_allow_html=True)

DB_FILE = "data_kip_persisten.db"
BACKUP_DIR = os.path.join("..", "05_SISTEM_UPDATE_AMAN", "backup_otomatis") if os.path.isdir(os.path.join("..", "05_SISTEM_UPDATE_AMAN")) else "backup_otomatis"
LABEL_MAP = {"TIDAK MEMENUHI SYARAT": "GUGUR ADMINISTRATIF"}
COLOR_MAP = {"SANGAT LAYAK":"#7f1d1d","LAYAK":"#b91c1c","DIPERTIMBANGKAN":"#e11d48","KURANG LAYAK":"#fb7185","GUGUR ADMINISTRATIF":"#450a0a"}

EXTRA_COLS = {
    "pekerjaan_ayah":"TEXT","penghasilan_ayah":"TEXT","kepemilikan_rumah":"TEXT",
    "sumber_listrik":"TEXT","luas_tanah":"TEXT","luas_bangunan":"TEXT",
    "sumber_air":"TEXT","mck":"TEXT","prestasi_siswa":"TEXT","jumlah_tanggungan":"TEXT",
}

def ensure_users_table(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'pendaftar',
            nama_lengkap TEXT,
            nik TEXT,
            created_at TEXT
        )
    """)
    existing = {r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
    for col, ctype in [("nama_lengkap", "TEXT"), ("nik", "TEXT"), ("created_at", "TEXT")]:
        if col not in existing:
            conn.execute(f"ALTER TABLE users ADD COLUMN {col} {ctype}")

def next_reg_number(conn):
    yr = datetime.now().strftime("%Y")
    rows = conn.execute("SELECT no_pendaftaran FROM calon_pendaftar WHERE no_pendaftaran LIKE ?", (f"KIP{yr}-%",)).fetchall()
    max_n = 0
    for (no_p,) in rows:
        tail = str(no_p).split("-")[-1]
        if tail.isdigit():
            max_n = max(max_n, int(tail))
    return f"KIP{yr}-{max_n + 1:04d}"

def hash_pwd(p): return hashlib.sha256(p.encode("utf-8")).hexdigest()
def mask_nik(n): s=str(n or "").strip(); return f"{s[:4]}{'*'*(len(s)-8)}{s[-4:]}" if len(s)>=8 else "****"
def get_db():
    conn=sqlite3.connect(DB_FILE,timeout=30,check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn
def ensure_extra_cols(conn):
    existing={row[1] for row in conn.execute("PRAGMA table_info(calon_pendaftar)").fetchall()}
    for col, ctype in EXTRA_COLS.items():
        if col not in existing:
            conn.execute(f"ALTER TABLE calon_pendaftar ADD COLUMN {col} {ctype}")
def to_xlsx(df): b=io.BytesIO(); df.to_excel(b,index=False); return b.getvalue()

def style_chart(fig, title, height=360, b_margin=95):
    fig.update_layout(
        title={"text": title, "font": {"size": 14}},
        height=height,
        margin=dict(l=40, r=18, t=56, b=b_margin),
        legend=dict(orientation="h", yanchor="top", y=-0.28, xanchor="center", x=0.5, font=dict(size=10), title_text=""),
    )
    return fig

cfg = load_rules("rules_config.json")
s_min, s_max = compute_dynamic_score_bounds(cfg)
st.session_state.setdefault("role","publik")
st.session_state.setdefault("username","publik")
st.session_state.setdefault("show_auth_page",False)

def _on_portal_change():
    st.session_state.show_auth_page = False

def _toggle_auth_page():
    st.session_state.show_auth_page = not st.session_state.get("show_auth_page", False)

sync_time = datetime.now().strftime("%d %b %Y %H:%M:%S WIB")

st.markdown(
    f'<div class="hero-banner">'
    f'<div class="hero-badge">● REAL-TIME DATABASE SYNC • Terakhir Sinkron: {sync_time}</div>'
    f'<h2>🎓 Sistem Pendukung Keputusan Seleksi KIP Kuliah</h2>'
    f'<div style="font-size:13.5px;color:#ffe4e6;">Universitas Lembah Dempo • Metode Fuzzy Decision Support System (FDSS) • Skor Dinamis: <b>{s_min:.0f}–{s_max:.0f}</b> • 15 Kriteria</div>'
    f'</div>',
    unsafe_allow_html=True,
)

with st.sidebar:
    role_now = st.session_state.role.upper()
    badge_txt = "AKSES PUBLIK" if role_now == "PUBLIK" else f"AKSES {role_now}"
    user_lbl = "Portal KIP Kuliah" if st.session_state.username == "publik" else st.session_state.username
    st.markdown(
        f'<div class="sb-profile">'
        f'<div class="sb-avatar">🎓</div>'
        f'<div class="sb-badge">{badge_txt}</div>'
        f'<div class="sb-name">{user_lbl}</div>'
        f'<div class="sb-meta">⚡ Sinkronisasi Real-Time • SQLite WAL</div>'
        f'</div>',
        unsafe_allow_html=True,
    )
    auto_ref = st.toggle("Auto-Refresh (10 Detik)", value=False)
    st.markdown('<div class="sb-nav-title">🧭 NAVIGASI 4 PORTAL</div>', unsafe_allow_html=True)
    menu = st.radio(
        "Portal:",
        ["1. Portal Publik & Pengumuman","2. Portal Calon Pendaftar","3. Portal Operator Kemahasiswaan","4. Portal Administrator Utama"],
        key="menu_portal",
        on_change=_on_portal_change,
        label_visibility="collapsed",
    )
    st.divider()
    st.button("🔑 Login / Registrasi Akun", use_container_width=True, key="btn_toggle_auth", on_click=_toggle_auth_page)
    if st.session_state.role != "publik":
        if st.button("🚪 Keluar Akun", use_container_width=True):
            st.session_state.role, st.session_state.username = "publik", "publik"
            st.session_state.show_auth_page = False
            st.rerun()

if st.session_state.get("show_auth_page", False):
    col_l, col_r = st.columns([1, 1.35], gap="large")
    with col_l:
        st.markdown('<div class="auth-card"><div class="auth-title">🔑 Masuk ke Sistem</div>', unsafe_allow_html=True)
        with st.form("form_login_page"):
            login_id = st.text_input("Username / Nomor Pendaftaran", placeholder="Contoh: KIP2027-0001 atau admin")
            login_pwd = st.text_input("Password", type="password")
            if st.form_submit_button("Masuk Sekarang", type="primary", use_container_width=True):
                conn = get_db()
                ensure_users_table(conn)
                row = conn.execute(
                    "SELECT role, username FROM users WHERE username=? AND password_hash=?",
                    (login_id.strip(), hash_pwd(login_pwd)),
                ).fetchone()
                conn.close()
                if row:
                    st.session_state.role, st.session_state.username = row[0], row[1]
                    st.session_state.show_auth_page = False
                    st.success(f"Berhasil masuk sebagai {row[1]} ({row[0].upper()}).")
                    st.rerun()
                else:
                    st.error("Username/Nomor Pendaftaran atau password salah.")
        st.markdown('</div>', unsafe_allow_html=True)

    with col_r:
        st.markdown('<div class="auth-card"><div class="auth-title">📝 Buat Akun Calon Pendaftar Baru</div>', unsafe_allow_html=True)
        with st.form("form_reg_pendaftar"):
            reg_nama = st.text_input("Nama Lengkap Sesuai Ijazah/KTP")
            reg_nik = st.text_input("NIK (16 Digit)", max_chars=16)
            reg_pwd = st.text_input("Buat Password Akun", type="password")
            if st.form_submit_button("Daftar & Dapatkan Nomor Pendaftaran", type="primary", use_container_width=True):
                nik_clean = "".join(ch for ch in reg_nik if ch.isdigit())
                if not reg_nama.strip() or len(nik_clean) != 16 or len(reg_pwd) < 4:
                    st.error("Lengkapi nama, NIK 16 digit, dan password minimal 4 karakter.")
                else:
                    conn = get_db()
                    ensure_users_table(conn)
                    ensure_extra_cols(conn)
                    dup = conn.execute("SELECT username FROM users WHERE nik=?", (nik_clean,)).fetchone()
                    if dup:
                        conn.close()
                        st.warning(f"NIK sudah terdaftar dengan nomor/username: {dup[0]}")
                    else:
                        no_daftar = next_reg_number(conn)
                        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                        conn.execute(
                            "INSERT INTO users (username, password_hash, role, nama_lengkap, nik, created_at) VALUES (?,?,?,?,?,?)",
                            (no_daftar, hash_pwd(reg_pwd), "pendaftar", reg_nama.strip(), nik_clean, now),
                        )
                        conn.execute(
                            "INSERT OR IGNORE INTO calon_pendaftar (no_pendaftaran, nik, nama_siswa, updated_at) VALUES (?,?,?,?)",
                            (no_daftar, nik_clean, reg_nama.strip(), now),
                        )
                        conn.commit()
                        conn.close()
                        st.session_state.role, st.session_state.username = "pendaftar", no_daftar
                        st.session_state.show_auth_page = False
                        st.success(f"Akun dibuat! Nomor Pendaftaran Anda: {no_daftar}")
                        st.rerun()
        st.markdown('</div>', unsafe_allow_html=True)
    st.stop()

if menu.startswith("1."):
    st.markdown("### 📢 Portal Informasi & Transparansi Seleksi KIP Kuliah")
    conn=get_db(); ensure_extra_cols(conn)
    df_pub=pd.read_sql_query("SELECT p.no_pendaftaran AS No_Pendaftaran,p.nik,p.nama_siswa,p.asal_sekolah,p.prodi,p.desil_dtsen,p.penghasilan_ayah,p.jarak_pusat_kota_km,e.skor_pakar AS Skor_Pakar,e.indeks_fuzzy AS Indeks_Fuzzy,e.kategori_keputusan AS Kategori_Keputusan,e.flag_gugur AS Flag_Gugur,e.keterangan AS Keterangan,e.rincian_json AS Rincian_JSON FROM calon_pendaftar p LEFT JOIN hasil_evaluasi_fdss e ON p.no_pendaftaran=e.no_pendaftaran",conn)
    df_sk=pd.read_sql_query("SELECT nomor_sk,no_pendaftaran,nama_siswa,asal_sekolah,prodi,indeks_fuzzy,status_penetapan FROM penetapan_final ORDER BY indeks_fuzzy DESC",conn)
    conn.close()
    if df_pub.empty:
        st.info("Belum ada data pendaftar.")
    else:
        df_pub["Flag_Gugur"]=df_pub["Flag_Gugur"].fillna(0).astype(bool); df_pub["Skor_Pakar"]=df_pub["Skor_Pakar"].fillna(0.0); df_pub["Indeks_Fuzzy"]=df_pub["Indeks_Fuzzy"].fillna(0.0); df_pub["Kategori_Keputusan"]=df_pub["Kategori_Keputusan"].fillna("MENUNGGU").replace(LABEL_MAP)
        df_pub["NIK_Masked"]=df_pub["nik"].apply(mask_nik); df_pub=rank_applicants_fair(df_pub)
        sk_ids=set(df_sk["no_pendaftaran"].astype(str)) if not df_sk.empty else set()
        k1,k2,k3,k4=st.columns(4)
        k1.metric("TOTAL PENDAFTAR MASUK",len(df_pub))
        k2.metric("BERKAS TERVERIFIKASI",int((~df_pub["Flag_Gugur"]).sum()))
        k3.metric("PENERIMA DITETAPKAN SK",len(df_sk))
        k4.metric("PROGRAM STUDI TERLIBAT",int(df_pub["prodi"].nunique()))
        t1,t2,t3=st.tabs(["🔎 Cek Status Kelulusan","📜 Daftar Resmi Penerima (SK)","📊 Visualisasi & Statistik"])
        with t1:
            st.markdown('<div class="section-note">Masukkan <b>No. Pendaftaran</b> atau <b>NIK</b> untuk mengecek status kelulusan.</div>', unsafe_allow_html=True)
            q=st.text_input("No. Pendaftaran atau NIK",placeholder="Contoh: KIP2026-0001")
            if q.strip():
                hit=df_pub[df_pub["No_Pendaftaran"].str.lower().str.contains(q.strip().lower(),na=False)|df_pub["nik"].str.lower().str.contains(q.strip().lower(),na=False)]
                for _,r in hit.iterrows():
                    is_sk,is_gugur=str(r["No_Pendaftaran"]) in sk_ids,bool(r["Flag_Gugur"])
                    cls,pcls,badge=("status-lolos","pill-lolos","DITETAPKAN SK RESMI") if is_sk else (("status-gugur","pill-gugur","GUGUR ADMINISTRATIF") if is_gugur else ("status-tunggu","pill-tunggu",f"PROSES • {r['Kategori_Keputusan']}"))
                    st.markdown(f'<div class="status-card {cls}"><span class="pill {pcls}">{badge}</span><h3 style="margin:8px 0 4px 0;">{r["nama_siswa"]} <span style="font-size:14px;color:#64748b;">({r["No_Pendaftaran"]})</span></h3><div style="font-size:13.5px;color:#475569;">NIK: <b>{r["NIK_Masked"]}</b> • Sekolah: <b>{r["asal_sekolah"]}</b> • Prodi: <b>{r["prodi"]}</b></div><div style="margin-top:10px;font-size:13.5px;">Rank: <b>#{int(r["Peringkat"]) if not is_gugur else "-"}</b> • Fuzzy: <b>{float(r["Indeks_Fuzzy"]):.4f}</b> • Skor: <b>{float(r["Skor_Pakar"]):.0f}</b> • Jarak: <b>{float(r.get("jarak_pusat_kota_km",0)):.1f} KM</b></div></div>', unsafe_allow_html=True)
        with t2:
            resmi=df_sk.copy() if not df_sk.empty else df_pub[~df_pub["Flag_Gugur"]][["Peringkat","No_Pendaftaran","nama_siswa","asal_sekolah","prodi","Indeks_Fuzzy","Kategori_Keputusan"]].copy()
            prodi_sel=st.selectbox("Filter Program Studi",["Semua Prodi"]+sorted(resmi["prodi"].dropna().unique().tolist()))
            if prodi_sel!="Semua Prodi": resmi=resmi[resmi["prodi"]==prodi_sel]
            st.dataframe(resmi,use_container_width=True,hide_index=True)
            d1,d2=st.columns(2)
            d1.download_button("⬇️ Unduh CSV",resmi.to_csv(index=False).encode("utf-8"),"Daftar_Resmi_KIP_UNIVED.csv","text/csv",use_container_width=True)
            d2.download_button("⬇️ Unduh Excel",to_xlsx(resmi),"Daftar_Resmi_KIP_UNIVED.xlsx",use_container_width=True)
        with t3:
            g1,g2=st.columns(2,gap="medium")
            cnt_df=df_pub["Kategori_Keputusan"].value_counts().reset_index(); cnt_df.columns=["Kategori_Keputusan","Jumlah"]
            g1.plotly_chart(style_chart(px.bar(cnt_df,x="Kategori_Keputusan",y="Jumlah",color="Kategori_Keputusan",color_discrete_map=COLOR_MAP),"Distribusi Kategori FDSS"),use_container_width=True)
            df_prodi=df_pub[~df_pub["Flag_Gugur"]].groupby("prodi",as_index=False)["Indeks_Fuzzy"].mean()
            g2.plotly_chart(style_chart(px.bar(df_prodi,x="prodi",y="Indeks_Fuzzy",color="prodi",color_discrete_sequence=["#7f1d1d","#991b1b","#b91c1c","#dc2626","#f87171"]),"Rata-Rata Indeks Fuzzy per Prodi"),use_container_width=True)
            g7,g8=st.columns(2,gap="medium")
            fig7=px.bar(df_pub,x="penghasilan_ayah",color="Kategori_Keputusan",color_discrete_map=COLOR_MAP,barmode="stack")
            fig7.update_xaxes(tickangle=-25,tickfont=dict(size=10))
            g7.plotly_chart(style_chart(fig7,"7. Penghasilan Ayah vs Keputusan",b_margin=110),use_container_width=True)
            fig8=px.scatter(df_pub,x="Skor_Pakar",y="Indeks_Fuzzy",color="Kategori_Keputusan",color_discrete_map=COLOR_MAP,hover_data=["No_Pendaftaran","nama_siswa","prodi"])
            g8.plotly_chart(style_chart(fig8,"8. Skor Pakar vs Indeks Fuzzy"),use_container_width=True)
            st.plotly_chart(style_chart(px.scatter(df_pub,x="jarak_pusat_kota_km",y="Indeks_Fuzzy",color="Kategori_Keputusan",color_discrete_map=COLOR_MAP,hover_data=["No_Pendaftaran","nama_siswa","prodi"]),"Sebaran Jarak Pusat Kota (KM) vs Indeks Fuzzy"),use_container_width=True)
elif menu.startswith("2."):
    st.subheader("Formulir Pendaftaran / Pembaruan Profil Real-Time (15 Kriteria UAS)")
    with st.form("form_mhs"):
        st.markdown("**Identitas & Lokasi**")
        c1,c2,c3=st.columns(3)
        no_p=c1.text_input("No. Pendaftaran","KIP2027-0001"); nik=c2.text_input("NIK"); nama=c3.text_input("Nama Lengkap")
        sekolah=c1.text_input("Asal Sekolah","SMAN 1 Pagar Alam"); prodi=c2.selectbox("Prodi",["Sistem Informasi","Informatika","Manajemen","Akuntansi","Bisnis Digital"]); km=c3.number_input("Jarak Pusat Kota (KM)",1.0,60.0,15.0)
        st.markdown("**Status Sosial & Bantuan (DTSEN / KIP / KKS)**")
        dtsen=c1.selectbox("Aktif DTSEN",["Aktif","Tidak Aktif"]); desil=c2.selectbox("Desil DTSEN",[f"Desil {i}" for i in range(1,11)]); kip=c3.text_input("No. KIP","-"); kks=c1.text_input("No. KKS","-")
        if desil.split()[-1].isdigit() and int(desil.split()[-1]) >= 5:
            st.warning("Peringatan UAS: Desil >= 5 akan ditandai GUGUR ADMINISTRATIF saat evaluasi.")
        st.markdown("**Kondisi Ekonomi, Hunian, Sanitasi & Prestasi**")
        pk_ayah=c2.selectbox("Pekerjaan Ayah",["Belum/Tidak Bekerja","Petani","Buruh Harian Lepas","Wiraswasta","Karyawan Swasta","PNS/TNI/Polri"])
        gh_ayah=c3.selectbox("Penghasilan Ayah",["Tidak Berpenghasilan","< Rp 500.000","Rp 500.000 - Rp 1.000.000","Rp 1.000.000 - Rp 2.000.000","> Rp 2.000.000"])
        rumah=c1.selectbox("Kepemilikan Rumah",["Menumpang","Milik Sendiri","Kontrak/Sewa"])
        listrik=c2.selectbox("Sumber Listrik",["Tidak Ada","PLN 450VA","PLN 900VA","PLN >= 1300VA"])
        tanah=c3.selectbox("Luas Tanah",["0 m2","< 50 m2","50 - 100 m2","> 100 m2"])
        bangunan=c1.selectbox("Luas Bangunan",["< 21 m2","21 - 50 m2","51 - 100 m2","> 100 m2"])
        air=c2.selectbox("Sumber Air",["Mata Air","Sungai","Sumur Gali","PDAM"])
        mck=c3.selectbox("MCK",["Berbagi","Sendiri"])
        prestasi=c1.selectbox("Prestasi Siswa",["Tidak Ada","Tingkat Sekolah","Kabupaten/Kota","Provinsi","Nasional"])
        tanggungan=c2.selectbox("Jumlah Tanggungan",["1 - 2","3 - 4","5 - 6",">6"])
        if st.form_submit_button("Simpan & Hitung FDSS Real-Time",type="primary"):
            payload = {
                "Aktif DTSEN":dtsen,"Desil DTSEN":desil,"No. KIP":kip,"No. KKS":kks,
                "Pekerjaan Ayah":pk_ayah,"Penghasilan Ayah":gh_ayah,"Kepemilikan Rumah":rumah,
                "Sumber Listrik":listrik,"Luas Tanah":tanah,"Luas Bangunan":bangunan,
                "Sumber Air":air,"MCK":mck,"Prestasi Siswa":prestasi,"Jumlah Tanggungan":tanggungan,
                "Jarak Pusat Kota (KM)":km,
            }
            res=evaluate_applicant(payload,cfg)
            now=datetime.now().strftime("%Y-%m-%d %H:%M:%S"); conn=get_db(); ensure_extra_cols(conn)
            conn.execute(
                "INSERT OR REPLACE INTO calon_pendaftar (no_pendaftaran,nik,nama_siswa,asal_sekolah,prodi,aktif_dtsen,desil_dtsen,no_kip,no_kks,jarak_pusat_kota_km,pekerjaan_ayah,penghasilan_ayah,kepemilikan_rumah,sumber_listrik,luas_tanah,luas_bangunan,sumber_air,mck,prestasi_siswa,jumlah_tanggungan,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (no_p,nik,nama,sekolah,prodi,dtsen,desil,kip,kks,km,pk_ayah,gh_ayah,rumah,listrik,tanah,bangunan,air,mck,prestasi,tanggungan,now),
            )
            conn.execute(
                "INSERT OR REPLACE INTO hasil_evaluasi_fdss (no_pendaftaran,skor_pakar,indeks_fuzzy,kategori_keputusan,flag_gugur,keterangan,rincian_json,evaluated_at) VALUES (?,?,?,?,?,?,?,?)",
                (no_p,res["Skor_Pakar"],res["Indeks_Fuzzy"],res["Kategori_Keputusan"],int(res["Flag_Gugur"]),res["Keterangan"],json.dumps(res["Detail_Poin"]),now),
            )
            conn.commit(); conn.close()
            st.success(f"Tersimpan! Skor: {res['Skor_Pakar']:.0f} | Fuzzy: {res['Indeks_Fuzzy']:.4f} | Status: {res['Kategori_Keputusan']}")
            st.caption(f"Keterangan: {res['Keterangan']} | C1-C4: {res['Detail_Poin']}")
elif menu.startswith("3."):
    if st.session_state.role not in ("operator", "admin"):
        st.warning("Silakan masuk melalui tombol Login / Registrasi Akun di sidebar.")
    else:
        st.markdown("### 🧑‍💼 Portal Operator Kemahasiswaan (Verifikasi & What-If Analysis)")
        s1, s2, s3 = st.columns(3)
        sim_l = s1.slider("Ambang LAYAK", 0.30, 0.85, float(cfg["fuzzy_membership"]["layak_min"]), 0.01)
        sim_s = s2.slider("Ambang SANGAT LAYAK", 0.50, 0.95, float(cfg["fuzzy_membership"]["sangat_layak_min"]), 0.01)
        prodi_op = s3.selectbox("Filter Program Studi", ["Semua Prodi", "Sistem Informasi", "Informatika", "Manajemen", "Akuntansi", "Bisnis Digital"])

        conn = get_db()
        df_op = pd.read_sql_query(
            "SELECT p.no_pendaftaran AS No_Pendaftaran, p.nama_siswa, p.asal_sekolah, p.prodi, p.desil_dtsen, "
            "e.skor_pakar AS Skor_Pakar, e.indeks_fuzzy AS Indeks_Fuzzy, e.flag_gugur AS Flag_Gugur, e.keterangan AS Keterangan "
            "FROM calon_pendaftar p LEFT JOIN hasil_evaluasi_fdss e ON p.no_pendaftaran=e.no_pendaftaran",
            conn,
        )
        conn.close()

        if df_op.empty:
            st.info("Belum ada data pendaftar untuk diverifikasi.")
        else:
            df_op["Flag_Gugur"] = df_op["Flag_Gugur"].fillna(0).astype(bool)
            df_op["Skor_Pakar"] = df_op["Skor_Pakar"].fillna(0.0)
            df_op["Indeks_Fuzzy"] = df_op["Indeks_Fuzzy"].fillna(0.0)
            df_op["Simulasi_Status"] = df_op.apply(
                lambda r: "GUGUR ADMINISTRATIF" if r["Flag_Gugur"]
                else ("SANGAT LAYAK" if r["Indeks_Fuzzy"] >= sim_s else ("LAYAK" if r["Indeks_Fuzzy"] >= sim_l else "DIPERTIMBANGKAN")),
                axis=1,
            )
            df_op = rank_applicants_fair(df_op)
            if prodi_op != "Semua Prodi":
                df_op = df_op[df_op["prodi"] == prodi_op]

            k1, k2, k3 = st.columns(3)
            k1.metric("TOTAL TAMPIL", len(df_op))
            k2.metric("NOMINASI LAYAK / SANGAT LAYAK", int(df_op["Simulasi_Status"].isin(["LAYAK", "SANGAT LAYAK"]).sum()))
            k3.metric("GUGUR ADMINISTRATIF", int(df_op["Flag_Gugur"].sum()))

            st.dataframe(df_op, use_container_width=True, hide_index=True)

            c_btn1, c_btn2 = st.columns(2)
            if c_btn1.button("Ekspor Nominasi ke calon_penerima", type="primary", use_container_width=True):
                now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                conn = get_db()
                nom_df = df_op[(~df_op["Flag_Gugur"]) & (df_op["Simulasi_Status"].isin(["LAYAK", "SANGAT LAYAK"]))]
                for _, r in nom_df.iterrows():
                    conn.execute(
                        "INSERT OR REPLACE INTO calon_penerima (no_pendaftaran,nama_siswa,prodi,indeks_fuzzy,peringkat_prodi,diverifikasi_oleh,tanggal_nominasi,status_rekomendasi) VALUES (?,?,?,?,?,?,?,?)",
                        (r["No_Pendaftaran"], r["nama_siswa"], r["prodi"], float(r["Indeks_Fuzzy"]), int(r["Peringkat"]), st.session_state.username, now, "Direkomendasikan"),
                    )
                conn.commit()
                conn.close()
                st.success(f"{len(nom_df)} nominasi berhasil diekspor ke tabel calon_penerima.")
            c_btn2.download_button(
                "⬇️ Unduh Rekap Verifikasi (CSV)",
                df_op.to_csv(index=False).encode("utf-8"),
                "Rekap_Verifikasi_Operator_KIP.csv",
                "text/csv",
                use_container_width=True,
            )
else:
    if st.session_state.role != "admin":
        st.warning("Silakan masuk sebagai Admin melalui tombol Login / Registrasi Akun di sidebar.")
    else:
        st.markdown("### 🛡️ Portal Administrator Utama (FDSS & Tata Kelola SK)")
        tab_cfg, tab_sk, tab_audit = st.tabs([
            "⚙️ Bobot, Backup & Re-Evaluasi",
            "📜 Penetapan SK Final",
            "🗂️ Audit Data & Backup",
        ])

        with tab_cfg:
            st.markdown("**Bobot Khusus & Jarak**")
            c1, c2, c3, c4 = st.columns(4)
            b_dtsen = c1.number_input("Bobot Aktif DTSEN", value=int(cfg["bobot_khusus"].get("aktif_dtsen", 100)))
            b_kip = c2.number_input("Bobot No. KIP", value=int(cfg["bobot_khusus"]["no_kip"]))
            b_kks = c3.number_input("Bobot No. KKS", value=int(cfg["bobot_khusus"]["no_kks"]))
            b_km30 = c4.number_input("Bobot Jarak > 30 KM", value=int(cfg["jarak_pusat_kota_km"]["gt_30"]))

            st.markdown("**Ambang Membership Fuzzy (Non-Veto Desil 1–4)**")
            fm = cfg.get("fuzzy_membership", {"dipertimbangkan_min": 0.45, "layak_min": 0.65, "sangat_layak_min": 0.80})
            m1, m2, m3 = st.columns(3)
            m_dipertimbangkan = m1.number_input("Min DIPERTIMBANGKAN", 0.0, 1.0, float(fm.get("dipertimbangkan_min", 0.45)), 0.01)
            m_layak = m2.number_input("Min LAYAK", 0.0, 1.0, float(fm.get("layak_min", 0.65)), 0.01)
            m_sangat = m3.number_input("Min SANGAT LAYAK", 0.0, 1.0, float(fm.get("sangat_layak_min", 0.80)), 0.01)

            if st.button("Backup & Batch Re-Evaluation", type="primary"):
                os.makedirs(BACKUP_DIR, exist_ok=True)
                ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                if os.path.exists("rules_config.json"):
                    shutil.copy2("rules_config.json", os.path.join(BACKUP_DIR, f"rules_{ts}.json"))
                cfg_new = copy.deepcopy(cfg)
                cfg_new["bobot_khusus"]["aktif_dtsen"] = int(b_dtsen)
                cfg_new["bobot_khusus"]["no_kip"] = int(b_kip)
                cfg_new["bobot_khusus"]["no_kks"] = int(b_kks)
                cfg_new["jarak_pusat_kota_km"]["gt_30"] = int(b_km30)
                cfg_new["fuzzy_membership"] = {
                    "dipertimbangkan_min": float(m_dipertimbangkan),
                    "layak_min": float(m_layak),
                    "sangat_layak_min": float(m_sangat),
                }
                with open("rules_config.json", "w", encoding="utf-8") as f:
                    json.dump(cfg_new, f, indent=2)

                conn = get_db()
                ensure_extra_cols(conn)
                df_p = pd.read_sql_query("SELECT * FROM calon_pendaftar", conn)
                eval_now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                for _, r in df_p.iterrows():
                    payload = {
                        "Aktif DTSEN": r.get("aktif_dtsen", ""),
                        "Desil DTSEN": r.get("desil_dtsen", ""),
                        "No. KIP": r.get("no_kip", ""),
                        "No. KKS": r.get("no_kks", ""),
                        "Pekerjaan Ayah": r.get("pekerjaan_ayah", ""),
                        "Penghasilan Ayah": r.get("penghasilan_ayah", ""),
                        "Kepemilikan Rumah": r.get("kepemilikan_rumah", ""),
                        "Sumber Listrik": r.get("sumber_listrik", ""),
                        "Luas Tanah": r.get("luas_tanah", ""),
                        "Luas Bangunan": r.get("luas_bangunan", ""),
                        "Sumber Air": r.get("sumber_air", ""),
                        "MCK": r.get("mck", ""),
                        "Prestasi Siswa": r.get("prestasi_siswa", ""),
                        "Jumlah Tanggungan": r.get("jumlah_tanggungan", ""),
                        "Jarak Pusat Kota (KM)": r.get("jarak_pusat_kota_km", 15.0),
                    }
                    res = evaluate_applicant(payload, cfg_new)
                    conn.execute(
                        "INSERT OR REPLACE INTO hasil_evaluasi_fdss (no_pendaftaran,skor_pakar,indeks_fuzzy,kategori_keputusan,flag_gugur,keterangan,rincian_json,evaluated_at) VALUES (?,?,?,?,?,?,?,?)",
                        (r["no_pendaftaran"], res["Skor_Pakar"], res["Indeks_Fuzzy"], res["Kategori_Keputusan"], int(res["Flag_Gugur"]), res["Keterangan"], json.dumps(res["Detail_Poin"]), eval_now),
                    )
                conn.commit()
                conn.close()
                st.success(f"Backup rules_{ts}.json tersimpan & {len(df_p)} pendaftar dievaluasi ulang.")

        with tab_sk:
            no_sk = st.text_input("Nomor SK", "SK/001/UNIVED-KIP/2027")
            kuota = st.number_input("Kuota Penerima", 1, 500, 15)
            if st.button("Terbitkan SK Final", type="primary"):
                conn = get_db()
                df_nom = pd.read_sql_query(
                    "SELECT c.no_pendaftaran,c.nama_siswa,p.asal_sekolah,c.prodi,c.indeks_fuzzy FROM calon_penerima c JOIN calon_pendaftar p ON c.no_pendaftaran=p.no_pendaftaran LEFT JOIN hasil_evaluasi_fdss e ON c.no_pendaftaran=e.no_pendaftaran WHERE COALESCE(e.flag_gugur,0)=0 ORDER BY c.indeks_fuzzy DESC LIMIT ?",
                    conn,
                    params=(int(kuota),),
                )
                conn.execute("DELETE FROM penetapan_final")
                now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                for _, r in df_nom.iterrows():
                    conn.execute(
                        "INSERT INTO penetapan_final (nomor_sk,no_pendaftaran,nama_siswa,asal_sekolah,prodi,indeks_fuzzy,status_penetapan,ditetapkan_oleh,tanggal_penetapan) VALUES (?,?,?,?,?,?,'DITETAPKAN SEBAGAI PENERIMA KIP KULIAH',?,?)",
                        (no_sk, r["no_pendaftaran"], r["nama_siswa"], r["asal_sekolah"], r["prodi"], float(r["indeks_fuzzy"]), st.session_state.username, now),
                    )
                conn.commit()
                conn.close()
                st.success(f"SK {no_sk} terbit untuk {len(df_nom)} penerima (non-veto).")
            conn = get_db()
            df_sk_adm = pd.read_sql_query("SELECT * FROM penetapan_final ORDER BY indeks_fuzzy DESC", conn)
            conn.close()
            if not df_sk_adm.empty:
                st.dataframe(df_sk_adm, use_container_width=True, hide_index=True)
                d1, d2 = st.columns(2)
                d1.download_button("⬇️ Unduh SK CSV", df_sk_adm.to_csv(index=False).encode("utf-8"), "SK_Final_KIP_UNIVED.csv", "text/csv", use_container_width=True)
                d2.download_button("⬇️ Unduh SK Excel", to_xlsx(df_sk_adm), "SK_Final_KIP_UNIVED.xlsx", use_container_width=True)

        with tab_audit:
            conn = get_db()
            ensure_users_table(conn)
            df_users = pd.read_sql_query("SELECT username, role, nama_lengkap, nik, created_at FROM users ORDER BY role, username", conn)
            conn.close()
            st.markdown("**Daftar Akun Terdaftar**")
            st.dataframe(df_users, use_container_width=True, hide_index=True)
            backups = sorted(os.listdir(BACKUP_DIR), reverse=True) if os.path.isdir(BACKUP_DIR) else []
            st.markdown("**Riwayat Backup Aturan**")
            st.write(backups[:15] if backups else "Belum ada file backup.")
st.markdown('<div class="footer-note">SPK KIP Kuliah Universitas Lembah Dempo • FDSS (15 Kriteria) • SQLite WAL</div>', unsafe_allow_html=True)
if auto_ref:
    time.sleep(10)
    st.rerun()
