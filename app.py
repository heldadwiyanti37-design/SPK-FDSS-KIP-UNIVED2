import json, sqlite3, hashlib, shutil, os
from datetime import datetime
import numpy as np, pandas as pd, plotly.express as px, streamlit as st
from fdss_engine import load_rules, evaluate_applicant

DB_FILE = "data_kip_persisten.db"
BACKUP_DIR = os.path.abspath(os.path.join("..", "05_SISTEM_UPDATE_AMAN", "backup_otomatis"))
st.set_page_config(page_title="SPK KIP Kuliah • UNIVED", page_icon="🎓", layout="wide")
st.markdown("""<style>
.hero{background:linear-gradient(125deg,#0A192F 0%,#172A45 55%,#7F1D1D 100%);padding:1.6rem 2rem;border-radius:16px;color:#F8FAFC;border-bottom:4px solid #F59E0B;margin-bottom:1.1rem}
.kpi{background:#fff;border:1px solid #E2E8F0;border-top:4px solid #172A45;border-radius:12px;padding:.9rem 1.1rem}
.kpi h2{margin:.2rem 0 0;color:#0A192F;font-size:1.6rem}
</style>""", unsafe_allow_html=True)

def hash_pwd(p): return hashlib.sha256(p.encode("utf-8")).hexdigest()
def mask_nik(nik): s=str(nik or ""); return s[:6]+"******"+s[-4:] if len(s)>=10 else "******"
def get_conn():
    c=sqlite3.connect(DB_FILE,timeout=30,check_same_thread=False); c.execute("PRAGMA journal_mode=WAL;"); return c

cfg = load_rules("rules_config.json")
st.session_state.setdefault("logged_in",False); st.session_state.setdefault("role","publik"); st.session_state.setdefault("user","Publik"); st.session_state.setdefault("no_pend",None)
st.markdown('<div class="hero"><h2>🎓 SPK KIP Kuliah Universitas Lembah Dempo</h2><p>Multi-Portal • 15 Kriteria FDSS • SQLite WAL • What-If Analysis</p></div>', unsafe_allow_html=True)

with st.sidebar:
    opts = ["1. Portal Publik"] + (["Login / Daftar"] if not st.session_state.logged_in else (["2. Portal Pendaftar"] if st.session_state.role=="pendaftar" else (["3. Portal Operator"] if st.session_state.role=="operator" else ["4. Portal Admin","3. Portal Operator"])))
    pilih = st.radio("Portal", opts)
    if st.session_state.logged_in and st.button("Logout", use_container_width=True):
        st.session_state.logged_in=False; st.session_state.role="publik"; st.rerun()

conn=get_conn(); df_p=pd.read_sql_query("SELECT * FROM calon_pendaftar",conn); df_e=pd.read_sql_query("SELECT * FROM hasil_evaluasi_fdss",conn); df_sk=pd.read_sql_query("SELECT * FROM penetapan_final ORDER BY indeks_fuzzy DESC",conn); conn.close()
df_m=df_p.merge(df_e[["no_pendaftaran","skor_pakar","indeks_fuzzy","kategori_keputusan","flag_gugur","keterangan","evaluated_at"]],on="no_pendaftaran",how="left")

if pilih=="1. Portal Publik":
    c1,c2,c3=st.columns(3)
    c1.markdown(f"<div class='kpi'><small>Total</small><h2>{len(df_m)}</h2></div>",unsafe_allow_html=True)
    c2.markdown(f"<div class='kpi'><small>Lolos Adm</small><h2>{int((df_m['flag_gugur']==0).sum()) if not df_m.empty else 0}</h2></div>",unsafe_allow_html=True)
    c3.markdown(f"<div class='kpi'><small>SK Final</small><h2>{len(df_sk)}</h2></div>",unsafe_allow_html=True)
    if not df_m.empty: st.plotly_chart(px.histogram(df_m,x="kategori_keputusan",color="kategori_keputusan"),use_container_width=True)
    cari=st.text_input("Cari No_Pendaftaran")
    if cari:
        sub=df_m[df_m["no_pendaftaran"].str.upper()==cari.strip().upper()].copy()
        if not sub.empty: sub["NIK_Masked"]=sub["nik"].apply(mask_nik); st.dataframe(sub[["no_pendaftaran","NIK_Masked","nama_siswa","prodi","indeks_fuzzy","kategori_keputusan"]],use_container_width=True,hide_index=True)
elif pilih=="Login / Daftar":
    with st.form("lg"):
        u=st.text_input("Username"); pw=st.text_input("Password",type="password")
        if st.form_submit_button("Masuk"):
            conn=get_conn(); row=conn.execute("SELECT username,role,no_pendaftaran FROM users WHERE username=? AND password_hash=?",(u.strip(),hash_pwd(pw))).fetchone(); conn.close()
            if row: st.session_state.logged_in=True; st.session_state.user,st.session_state.role,st.session_state.no_pend=row; st.rerun()
            else: st.error("Gagal login.")
elif pilih=="2. Portal Pendaftar":
    with st.form("pf"):
        dtsen=st.selectbox("DTSEN",["Aktif","Tidak Aktif"]); desil=st.selectbox("Desil",["Desil 1","Desil 2","Desil 3","Desil 4","Desil 5","Desil 7"]); km=st.number_input("Jarak KM",1.0,60.0,15.0)
        if st.form_submit_button("Evaluasi"):
            res=evaluate_applicant({"Aktif DTSEN":dtsen,"Desil DTSEN":desil,"No. KIP":"-","No. KKS":"-","Pekerjaan Ayah":"Petani","Pekerjaan Ibu":"IRT","Penghasilan Ayah":"< Rp 1.000.000","Penghasilan Ibu":"Tidak Berpenghasilan","Kepemilikan Rumah":"Milik Sendiri","Sumber Listrik":"PLN","Luas Tanah":"0 M2","Luas Bangunan":"< 21 M2","Sumber Air":"PDAM","MCK":"Sendiri","Prestasi Siswa":"Tidak Ada","Jumlah Tanggungan":"3","Jarak Pusat Kota (KM)":km},cfg)
            st.success(f"{res['Kategori_Keputusan']} ({res['Indeks_Fuzzy']})")
elif pilih=="3. Portal Operator":
    sl=st.slider("Sangat Layak",0.65,0.95,float(cfg["fuzzy_membership"]["sangat_layak_min"]),0.01)
    sim=df_m.copy(); sim["Sim"]=np.where(sim["indeks_fuzzy"]>=sl,"SANGAT LAYAK","NON-SL")
    st.write(sim["Sim"].value_counts().to_dict()); st.dataframe(sim[["no_pendaftaran","nama_siswa","indeks_fuzzy","Sim","status_verifikasi"]],use_container_width=True,hide_index=True)
elif pilih=="4. Portal Admin":
    b_kip=st.number_input("Bobot No. KIP",value=int(cfg["bobot_khusus"]["no_kip"]))
    if st.button("Auto-Backup + Simpan + Batch Re-Evaluation"):
        os.makedirs(BACKUP_DIR,exist_ok=True)
        if os.path.exists(DB_FILE): shutil.copy2(DB_FILE,os.path.join(BACKUP_DIR,f"backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"))
        cfg["bobot_khusus"]["no_kip"]=int(b_kip); now=datetime.now().strftime("%Y-%m-%d %H:%M:%S"); cfg["last_updated"]=now
        with open("rules_config.json","w",encoding="utf-8") as f: json.dump(cfg,f,indent=4)
        conn=get_conn()
        for _,r in df_p.iterrows():
            res=evaluate_applicant({"Aktif DTSEN":r["aktif_dtsen"],"Desil DTSEN":r["desil_dtsen"],"No. KIP":r["no_kip"],"No. KKS":r["no_kks"],"Pekerjaan Ayah":r["pekerjaan_ayah"],"Pekerjaan Ibu":r["pekerjaan_ibu"],"Penghasilan Ayah":r["penghasilan_ayah"],"Penghasilan Ibu":r["penghasilan_ibu"],"Kepemilikan Rumah":r["kepemilikan_rumah"],"Sumber Listrik":r["sumber_listrik"],"Luas Tanah":r["luas_tanah"],"Luas Bangunan":r["luas_bangunan"],"Sumber Air":r["sumber_air"],"MCK":r["mck"],"Prestasi Siswa":r["prestasi_siswa"],"Jumlah Tanggungan":r["jumlah_tanggungan"],"Jarak Pusat Kota (KM)":r["jarak_km"]},cfg)
            conn.execute("UPDATE hasil_evaluasi_fdss SET skor_pakar=?,indeks_fuzzy=?,kategori_keputusan=?,flag_gugur=?,keterangan=?,rincian_json=?,evaluated_at=? WHERE no_pendaftaran=?",(res["Skor_Pakar"],res["Indeks_Fuzzy"],res["Kategori_Keputusan"],int(res["Flag_Gugur"]),res["Keterangan"],json.dumps(res["Detail_Poin"]),now,r["no_pendaftaran"]))
        conn.commit(); conn.close(); st.success("Selesai.")
