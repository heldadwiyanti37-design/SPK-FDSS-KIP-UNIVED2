import copy, hashlib, io, json, os, shutil, sqlite3
from datetime import datetime
import pandas as pd, plotly.express as px, streamlit as st
from fdss_engine import compute_dynamic_score_bounds, evaluate_applicant, load_rules, rank_applicants_fair

st.set_page_config(page_title="Portal Resmi KIP Kuliah | UNIVED", page_icon="🎓", layout="wide")
st.markdown("""<style>
.stApp{background:linear-gradient(180deg,#f3f6fb 0%,#e9eef6 100%);}
.block-container{padding-top:1.3rem;padding-bottom:2.5rem;max-width:1280px;}
.hero-banner{background:linear-gradient(135deg,#0b1f3a 0%,#153a6b 58%,#7f1d1d 100%);color:#fff;padding:22px 26px;border-radius:16px;margin-bottom:18px;border-bottom:3px solid #f59e0b;box-shadow:0 10px 26px rgba(11,31,58,.16);}
.hero-badge{display:inline-block;background:rgba(255,255,255,.16);padding:4px 12px;border-radius:999px;font-size:11px;font-weight:700;margin-bottom:8px;}
.status-card{background:#fff;border-radius:14px;padding:20px 22px;border-left:6px solid #153a6b;box-shadow:0 6px 16px rgba(15,23,42,.06);margin:12px 0 16px 0;}
.status-lolos{border-left-color:#15803d;}.status-tunggu{border-left-color:#b45309;}.status-gugur{border-left-color:#b91c1c;}
.pill{display:inline-block;padding:4px 12px;border-radius:999px;font-size:11.5px;font-weight:700;}
.pill-lolos{background:#dcfce7;color:#166534;}.pill-tunggu{background:#fef3c7;color:#92400e;}.pill-gugur{background:#fee2e2;color:#991b1b;}
.section-note{background:#fff;border:1px solid #d5e0ee;border-radius:12px;padding:12px 16px;font-size:13px;color:#334155;margin-bottom:14px;}
div[data-testid="metric-container"]{background:#fff;border:1px solid #dde6f2;padding:14px 16px;border-radius:12px;}
.footer-note{text-align:center;color:#64748b;font-size:12px;margin-top:28px;padding-top:12px;border-top:1px solid #d5e0ee;}
</style>""", unsafe_allow_html=True)

DB_FILE = "data_kip_persisten.db"
BACKUP_DIR = os.path.join("..", "05_SISTEM_UPDATE_AMAN", "backup_otomatis") if os.path.isdir(os.path.join("..", "05_SISTEM_UPDATE_AMAN")) else "backup_otomatis"
LABEL_MAP = {"TIDAK MEMENUHI SYARAT": "GUGUR ADMINISTRATIF"}
COLOR_MAP = {"SANGAT LAYAK":"#153a6b","LAYAK":"#2563eb","DIPERTIMBANGKAN":"#d97706","KURANG LAYAK":"#64748b","GUGUR ADMINISTRATIF":"#b91c1c"}

def hash_pwd(p): return hashlib.sha256(p.encode("utf-8")).hexdigest()
def mask_nik(n): s=str(n or "").strip(); return f"{s[:4]}{'*'*(len(s)-8)}{s[-4:]}" if len(s)>=8 else "****"
def get_db(): conn=sqlite3.connect(DB_FILE,timeout=30,check_same_thread=False); conn.execute("PRAGMA journal_mode=WAL;"); return conn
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
st.session_state.setdefault("role","publik"); st.session_state.setdefault("username","publik")
st.markdown(f'<div class="hero-banner"><div class="hero-badge">UNIVERSITAS LEMBAH DEMPO • PAGAR ALAM</div><h2 style="margin:0 0 6px 0;color:#fff;">🎓 Portal Resmi Seleksi KIP Kuliah (FDSS)</h2><div style="font-size:13.5px;color:#dbe8f8;">Skor Dinamis: <b>{s_min:.0f}–{s_max:.0f}</b> • 15 Kriteria • Versi <b>{cfg.get("version","4.0.0")}</b></div></div>', unsafe_allow_html=True)

with st.sidebar:
    st.markdown("### 🧭 Navigasi Portal")
    menu = st.radio("Portal:", ["1. Portal Publik & Pengumuman","2. Portal Calon Pendaftar","3. Portal Operator Kemahasiswaan","4. Portal Administrator Utama"], label_visibility="collapsed")
    st.divider()
    st.caption(f"Mode aktif: **{st.session_state.role.upper()}**")
    with st.expander("🔐 Login Staf"):
        u, p = st.text_input("Username"), st.text_input("Password", type="password")
        c1, c2 = st.columns(2)
        if c1.button("Masuk", use_container_width=True):
            conn=get_db(); row=conn.execute("SELECT role FROM users WHERE username=? AND password_hash=?",(u,hash_pwd(p))).fetchone(); conn.close()
            if row: st.session_state.role, st.session_state.username = row[0], u; st.rerun()
            else: st.error("Kredensial salah.")
        if c2.button("Keluar", use_container_width=True):
            st.session_state.role, st.session_state.username = "publik", "publik"; st.rerun()

if menu.startswith("1."):
    conn=get_db()
    df_pub=pd.read_sql_query("SELECT p.no_pendaftaran AS No_Pendaftaran,p.nik,p.nama_siswa,p.asal_sekolah,p.prodi,p.desil_dtsen,p.penghasilan_ayah,p.jarak_pusat_kota_km,e.skor_pakar AS Skor_Pakar,e.indeks_fuzzy AS Indeks_Fuzzy,e.kategori_keputusan AS Kategori_Keputusan,e.flag_gugur AS Flag_Gugur,e.keterangan AS Keterangan,e.rincian_json AS Rincian_JSON FROM calon_pendaftar p LEFT JOIN hasil_evaluasi_fdss e ON p.no_pendaftaran=e.no_pendaftaran",conn)
    df_sk=pd.read_sql_query("SELECT nomor_sk,no_pendaftaran,nama_siswa,asal_sekolah,prodi,indeks_fuzzy,status_penetapan FROM penetapan_final ORDER BY indeks_fuzzy DESC",conn)
    conn.close()
    if df_pub.empty:
        st.info("Belum ada data pendaftar.")
    else:
        df_pub["Flag_Gugur"]=df_pub["Flag_Gugur"].fillna(0).astype(bool); df_pub["Skor_Pakar"]=df_pub["Skor_Pakar"].fillna(0.0); df_pub["Indeks_Fuzzy"]=df_pub["Indeks_Fuzzy"].fillna(0.0); df_pub["Kategori_Keputusan"]=df_pub["Kategori_Keputusan"].fillna("MENUNGGU").replace(LABEL_MAP)
        df_pub["NIK_Masked"]=df_pub["nik"].apply(mask_nik); df_pub=rank_applicants_fair(df_pub)
        sk_ids=set(df_sk["no_pendaftaran"].astype(str)) if not df_sk.empty else set()
        k1,k2,k3,k4=st.columns(4); k1.metric("Total Pendaftar",len(df_pub)); k2.metric("Lolos Administratif",int((~df_pub["Flag_Gugur"]).sum())); k3.metric("Sangat Layak / Layak",int(df_pub["Kategori_Keputusan"].isin(["SANGAT LAYAK","LAYAK"]).sum())); k4.metric("Ditetapkan SK Resmi",len(df_sk))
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
            g2.plotly_chart(style_chart(px.bar(df_prodi,x="prodi",y="Indeks_Fuzzy",color="prodi"),"Rata-Rata Indeks Fuzzy per Prodi"),use_container_width=True)
            g7,g8=st.columns(2,gap="medium")
            fig7=px.bar(df_pub,x="penghasilan_ayah",color="Kategori_Keputusan",color_discrete_map=COLOR_MAP,barmode="stack")
            fig7.update_xaxes(tickangle=-25,tickfont=dict(size=10))
            g7.plotly_chart(style_chart(fig7,"7. Penghasilan Ayah vs Keputusan",b_margin=110),use_container_width=True)
            fig8=px.scatter(df_pub,x="Skor_Pakar",y="Indeks_Fuzzy",color="Kategori_Keputusan",color_discrete_map=COLOR_MAP,hover_data=["No_Pendaftaran","nama_siswa","prodi"])
            g8.plotly_chart(style_chart(fig8,"8. Skor Pakar vs Indeks Fuzzy"),use_container_width=True)
            st.plotly_chart(style_chart(px.scatter(df_pub,x="jarak_pusat_kota_km",y="Indeks_Fuzzy",color="Kategori_Keputusan",color_discrete_map=COLOR_MAP,hover_data=["No_Pendaftaran","nama_siswa","prodi"]),"Sebaran Jarak Pusat Kota (KM) vs Indeks Fuzzy"),use_container_width=True)
elif menu.startswith("2."):
    st.subheader("Formulir Pendaftaran / Pembaruan Profil Real-Time")
    with st.form("form_mhs"):
        c1,c2,c3=st.columns(3)
        no_p=c1.text_input("No. Pendaftaran","KIP2027-0001"); nik=c2.text_input("NIK"); nama=c3.text_input("Nama Lengkap")
        sekolah=c1.text_input("Asal Sekolah","SMAN 1 Pagar Alam"); prodi=c2.selectbox("Prodi",["Sistem Informasi","Informatika","Manajemen","Akuntansi","Bisnis Digital"]); km=c3.number_input("Jarak Pusat Kota (KM)",1.0,60.0,15.0)
        dtsen=c1.selectbox("Aktif DTSEN",["Aktif","Tidak Aktif"]); desil=c2.selectbox("Desil DTSEN",[f"Desil {i}" for i in range(1,11)]); kip=c3.text_input("No. KIP","-"); kks=c1.text_input("No. KKS","-")
        if st.form_submit_button("Simpan & Hitung FDSS Real-Time",type="primary"):
            res=evaluate_applicant({"Aktif DTSEN":dtsen,"Desil DTSEN":desil,"No. KIP":kip,"No. KKS":kks,"Jarak Pusat Kota (KM)":km},cfg)
            now=datetime.now().strftime("%Y-%m-%d %H:%M:%S"); conn=get_db()
            conn.execute("INSERT OR REPLACE INTO calon_pendaftar (no_pendaftaran,nik,nama_siswa,asal_sekolah,prodi,aktif_dtsen,desil_dtsen,no_kip,no_kks,jarak_pusat_kota_km,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",(no_p,nik,nama,sekolah,prodi,dtsen,desil,kip,kks,km,now))
            conn.execute("INSERT OR REPLACE INTO hasil_evaluasi_fdss (no_pendaftaran,skor_pakar,indeks_fuzzy,kategori_keputusan,flag_gugur,keterangan,rincian_json,evaluated_at) VALUES (?,?,?,?,?,?,?,?)",(no_p,res["Skor_Pakar"],res["Indeks_Fuzzy"],res["Kategori_Keputusan"],int(res["Flag_Gugur"]),res["Keterangan"],json.dumps(res["Detail_Poin"]),now))
            conn.commit(); conn.close(); st.success(f"Tersimpan! Skor: {res['Skor_Pakar']:.0f} | Fuzzy: {res['Indeks_Fuzzy']:.4f} | Status: {res['Kategori_Keputusan']}")
elif menu.startswith("3."):
    if st.session_state.role not in ("operator","admin"): st.warning("Login sebagai Operator atau Admin di sidebar.")
    else:
        st.subheader("Simulasi What-If Analysis & Nominasi")
        s1,s2=st.columns(2); sim_l=s1.slider("Ambang LAYAK",0.30,0.85,float(cfg["fuzzy_membership"]["layak_min"]),0.01); sim_s=s2.slider("Ambang SANGAT LAYAK",0.50,0.95,float(cfg["fuzzy_membership"]["sangat_layak_min"]),0.01)
        conn=get_db(); df_op=pd.read_sql_query("SELECT p.no_pendaftaran AS No_Pendaftaran,p.nama_siswa,p.prodi,p.desil_dtsen,e.skor_pakar AS Skor_Pakar,e.indeks_fuzzy AS Indeks_Fuzzy,e.flag_gugur AS Flag_Gugur FROM calon_pendaftar p JOIN hasil_evaluasi_fdss e ON p.no_pendaftaran=e.no_pendaftaran",conn); conn.close()
        if not df_op.empty:
            df_op["Flag_Gugur"]=df_op["Flag_Gugur"].astype(bool)
            df_op["Simulasi_Status"]=df_op.apply(lambda r:"GUGUR ADMINISTRATIF" if r["Flag_Gugur"] else ("SANGAT LAYAK" if r["Indeks_Fuzzy"]>=sim_s else ("LAYAK" if r["Indeks_Fuzzy"]>=sim_l else "DIPERTIMBANGKAN")),axis=1)
            df_op=rank_applicants_fair(df_op); st.dataframe(df_op,use_container_width=True,hide_index=True)
            if st.button("Ekspor Nominasi ke calon_penerima",type="primary"):
                now=datetime.now().strftime("%Y-%m-%d %H:%M:%S"); conn=get_db()
                for _,r in df_op[df_op["Simulasi_Status"].isin(["LAYAK","SANGAT LAYAK"])].iterrows():
                    conn.execute("INSERT OR REPLACE INTO calon_penerima (no_pendaftaran,nama_siswa,prodi,indeks_fuzzy,peringkat_prodi,diverifikasi_oleh,tanggal_nominasi,status_rekomendasi) VALUES (?,?,?,?,?,?,?,?)",(r["No_Pendaftaran"],r["nama_siswa"],r["prodi"],float(r["Indeks_Fuzzy"]),int(r["Peringkat"]),st.session_state.username,now,"Direkomendasikan"))
                conn.commit(); conn.close(); st.success("Nominasi berhasil diekspor ke tabel calon_penerima.")
else:
    if st.session_state.role!="admin": st.warning("Login sebagai Admin di sidebar.")
    else:
        st.subheader("Editor Bobot, Auto-Backup, Batch Re-Evaluation & SK Final")
        c1,c2,c3=st.columns(3); b_kip=c1.number_input("Bobot No. KIP",value=int(cfg["bobot_khusus"]["no_kip"])); b_kks=c2.number_input("Bobot No. KKS",value=int(cfg["bobot_khusus"]["no_kks"])); b_km30=c3.number_input("Bobot Jarak > 30 KM",value=int(cfg["jarak_pusat_kota_km"]["gt_30"]))
        if st.button("Backup & Batch Re-Evaluation"):
            os.makedirs(BACKUP_DIR,exist_ok=True); ts=datetime.now().strftime("%Y%m%d_%H%M%S")
            if os.path.exists("rules_config.json"): shutil.copy2("rules_config.json",os.path.join(BACKUP_DIR,f"rules_{ts}.json"))
            cfg_new=copy.deepcopy(cfg); cfg_new["bobot_khusus"]["no_kip"],cfg_new["bobot_khusus"]["no_kks"]=int(b_kip),int(b_kks); cfg_new["jarak_pusat_kota_km"]["gt_30"]=int(b_km30)
            with open("rules_config.json","w",encoding="utf-8") as f: json.dump(cfg_new,f,indent=2)
            conn=get_db(); df_p=pd.read_sql_query("SELECT * FROM calon_pendaftar",conn)
            for _,r in df_p.iterrows():
                res=evaluate_applicant({"Aktif DTSEN":r["aktif_dtsen"],"Desil DTSEN":r["desil_dtsen"],"No. KIP":r["no_kip"],"No. KKS":r["no_kks"],"Jarak Pusat Kota (KM)":r.get("jarak_pusat_kota_km",15.0)},cfg_new)
                conn.execute("INSERT OR REPLACE INTO hasil_evaluasi_fdss (no_pendaftaran,skor_pakar,indeks_fuzzy,kategori_keputusan,flag_gugur,keterangan,rincian_json,evaluated_at) VALUES (?,?,?,?,?,?,?,?)",(r["no_pendaftaran"],res["Skor_Pakar"],res["Indeks_Fuzzy"],res["Kategori_Keputusan"],int(res["Flag_Gugur"]),res["Keterangan"],json.dumps(res["Detail_Poin"]),datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
            conn.commit(); conn.close(); st.success("Backup & Batch Re-Evaluation selesai.")
        no_sk=st.text_input("Nomor SK","SK/001/UNIVED-KIP/2027"); kuota=st.number_input("Kuota Penerima",1,500,15)
        if st.button("Terbitkan SK Final",type="primary"):
            conn=get_db(); df_nom=pd.read_sql_query("SELECT c.no_pendaftaran,c.nama_siswa,p.asal_sekolah,c.prodi,c.indeks_fuzzy FROM calon_penerima c JOIN calon_pendaftar p ON c.no_pendaftaran=p.no_pendaftaran ORDER BY c.indeks_fuzzy DESC LIMIT ?",conn,params=(int(kuota),))
            conn.execute("DELETE FROM penetapan_final"); now=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            for _,r in df_nom.iterrows(): conn.execute("INSERT INTO penetapan_final (nomor_sk,no_pendaftaran,nama_siswa,asal_sekolah,prodi,indeks_fuzzy,status_penetapan,ditetapkan_oleh,tanggal_penetapan) VALUES (?,?,?,?,?,?,'DITETAPKAN SEBAGAI PENERIMA KIP KULIAH',?,?)",(no_sk,r["no_pendaftaran"],r["nama_siswa"],r["asal_sekolah"],r["prodi"],float(r["indeks_fuzzy"]),st.session_state.username,now))
            conn.commit(); conn.close(); st.success(f"SK {no_sk} terbit untuk {len(df_nom)} penerima.")
st.markdown('<div class="footer-note">SPK KIP Kuliah Universitas Lembah Dempo • FDSS (15 Kriteria) • SQLite WAL</div>', unsafe_allow_html=True)
