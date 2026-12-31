import copy, io, json, os, secrets, shutil
from datetime import datetime
import pandas as pd
import plotly.express as px
import streamlit as st
from fdss_engine import *

DB, CFG = "kip_uas.db", "rules_config.json"
BACKUP = "../05_SISTEM_UPDATE_AMAN/backup_otomatis" if os.path.isdir("../05_SISTEM_UPDATE_AMAN") else "backup_otomatis"
WARNA = {"SANGAT LAYAK": "#7A1F3D", "LAYAK": "#B4536C", "DIPERTIMBANGKAN": "#E3A018",
         "KURANG LAYAK": "#C05621", "GUGUR ADMINISTRATIF": "#9B2C2C"}

st.set_page_config(page_title="KIP Kuliah Universitas Lembah Dempo", page_icon="🎓", layout="wide")
st.markdown("""<style>
.hero{background:#7A1F3D;color:#FFF6E9;padding:28px 32px;border-radius:4px 40px 4px 4px;border-bottom:6px solid #E3A018;margin-bottom:20px}
.hero h1{font-family:Georgia,serif;color:#FFF6E9;margin:0;font-size:2rem}
[data-testid="stMetric"]{border-left:4px solid #E3A018;background:rgba(156,47,82,.08);padding:12px}
.stButton button,.stFormSubmitButton button{background:#7A1F3D;color:#fff;border:0;border-radius:4px}
[data-testid="stSidebar"]{background:#F6E7EB;color:#2B1A20}
.stApp{background:#FDF9F6;color:#2B1A20}
.stTabs [aria-selected="true"]{color:#7A1F3D;font-weight:700}
h2,h3{font-family:Georgia,serif;color:#7A1F3D}
[data-testid="stForm"]{background:#fff;border:1px solid #EBD3DA;border-top:4px solid #E3A018;border-radius:8px}
@media(max-width:640px){.hero{padding:18px}.hero h1{font-size:1.5rem}}
</style><div class="hero"><h1>Seleksi KIP Kuliah</h1>Universitas Lembah Dempo, Pagar Alam. Keputusan didukung Fuzzy Decision Support System.</div>""", unsafe_allow_html=True)

cfg = load_cfg(CFG)
db = connect(DB)
for user, role, env in [("admin", "admin", "KIP_ADMIN_PASS"), ("operator", "operator", "KIP_OPERATOR_PASS")]:
    if os.environ.get(env):
        db.execute("INSERT OR IGNORE INTO users VALUES(?,?,?,?)", (user, hash_pwd(os.environ[env]), user.title(), role))
db.commit()
if os.path.exists("data_contoh.csv") and not db.execute("SELECT 1 FROM calon_pendaftar").fetchone():
    for rec in pd.read_csv("data_contoh.csv", dtype={"NIK": str}).to_dict("records"):
        save_applicant(db, rec["No_Pendaftaran"], rec, cfg)
    db.commit()
reevaluate(db, cfg)  # otomatis jika rules_config.json berubah

def semua():
    q = """SELECT p.no_pendaftaran,p.data_json,p.status_verifikasi,h.skor,h.indeks,h.kategori,h.keterangan,h.evaluated_at
           FROM calon_pendaftar p JOIN hasil_evaluasi_fdss h USING(no_pendaftaran)"""
    d = pd.read_sql_query(q, db)
    if d.empty: return d
    info = pd.DataFrame([json.loads(x) for x in d.pop("data_json")])
    d["nama"] = info.get("Nama Siswa")
    d["prodi"] = info.get("Pilihan Prodi 1")
    d["desil"] = info.get("Desil DTSEN")
    d["penghasilan"] = info.get("Penghasilan Ayah")
    return d.sort_values(["indeks", "skor"], ascending=False)

OPSI = {
    "Pilihan Prodi 1": ["Informatika", "Sistem Informasi", "Manajemen", "Akuntansi", "Bisnis Digital"],
    "Aktif DTSEN": ["Aktif", "Tidak Aktif"],
    "Desil DTSEN": [f"Desil {i}" for i in range(1, 11)] + ["Tidak Diketahui"],
    "Pekerjaan Ayah": ["Belum / Tidak Bekerja", "Buruh Harian Lepas", "Buruh Tani / Perkebunan", "Mekanik", "Sopir", "Tukang Batu", "Pedagang", "Petani / Pekebun", "Guru", "Karyawan Swasta", "Pensiunan", "Lainnya"],
    "Pekerjaan Ibu": ["Ibu Rumah Tangga", "Belum / Tidak Bekerja", "Buruh Tani / Perkebunan", "Pembantu Rumah Tangga", "Tukang Jahit", "Pedagang", "Petani / Pekebun", "Guru", "Bidan", "Karyawan Honorer", "Lainnya"],
    "Penghasilan Ayah": ["Tidak Berpenghasilan", "< Rp 1.000.000 / bulan", "Rp 1.000.000 – Rp 2.500.000 / bulan", "Rp 2.500.001 – Rp 4.000.000 / bulan", "> Rp 4.000.000 / bulan"],
    "Kepemilikan Rumah": ["Bebas Sewa / Menumpang", "Kontrak / Sewa", "Milik Sendiri", "Rumah Dinas"],
    "Sumber Listrik": ["Tidak Ada Listrik", "Menumpang", "Genset / Mandiri", "PLN"],
    "Luas Tanah": ["Tidak Memiliki Tanah (0 M2)", "< 50 M2", "50-100 M2", "101-200 M2", "> 200 M2"],
    "Luas Bangunan": ["< 21 M2", "21 - 36 M2", "37-60 M2", "61-100 M2", "> 100 M2"],
    "Sumber Air": ["Mata Air", "Sungai / Danau / Waduk", "Air Hujan", "Sumur Gali Terlindung", "Sumur Bor / Pompa Listrik", "Leding / PDAM"],
    "MCK": ["Berbagi Pakai", "Kepemilikan Sendiri Diluar", "Kepemilikan Sendiri Didalam"],
    "Prestasi Siswa": ["Tingkat Nasional", "Tingkat Provinsi", "Tingkat Kabupaten/Kota", "Tingkat Sekolah", "Tidak Ada Prestasi"],
    "Jumlah Tanggungan": [">6", "5", "4", "3", "2", "1"],
}
OPSI["Penghasilan Ibu"] = OPSI["Penghasilan Ayah"]

def publik():
    d = semua()
    if d.empty:
        return st.info("Belum ada data pendaftar. Operator dapat mengimpor Excel setelah masuk.")
    if os.path.exists("data_contoh.csv"):
        st.caption("Mode demo: data yang tampil adalah simulasi.")
    sk = pd.read_sql_query("SELECT nomor_sk,no_pendaftaran,nama,indeks,tanggal FROM penetapan_final ORDER BY indeks DESC", db)
    for kol, (label, nilai) in zip(st.columns(4), [("Pendaftar", len(d)), ("Terverifikasi", int((d.status_verifikasi == "Terverifikasi").sum())),
                                   ("Layak dan sangat layak", int(d.kategori.isin(["LAYAK", "SANGAT LAYAK"]).sum())), ("Ditetapkan SK", len(sk))]):
        kol.metric(label, nilai)
    t1, t2, t3, t4 = st.tabs(["Cek status", "Pengumuman", "Analitik", "Cara mendaftar"])
    with t1:
        no = st.text_input("Nomor pendaftaran", placeholder="KIP2026-0001")
        if no:
            r = d[d.no_pendaftaran == no.strip().upper()]
            if r.empty:
                st.error("Nomor tidak ditemukan. Periksa kembali penulisannya.")
            else:
                ada = sk[sk.no_pendaftaran == r.iloc[0].no_pendaftaran]
                st.success(f"{r.iloc[0]['nama']} ({r.iloc[0]['prodi']}): " + (f"ditetapkan dalam {ada.iloc[0].nomor_sk}" if len(ada) else "dalam proses seleksi"))
    with t2:
        if sk.empty: st.info("SK penerima belum diterbitkan.")
        else: st.dataframe(sk, hide_index=True, use_container_width=True)
    with t3:
        W = dict(color="kategori", color_discrete_map=WARNA)
        grafik = [
            px.bar(d.kategori.value_counts().reset_index(), x="count", y="kategori", title="Keputusan FDSS", **W),
            px.pie(d, names="prodi", hole=.5, title="Pendaftar per prodi"),
            px.histogram(d, x="desil", title="Sebaran desil DTSEN"),
            px.histogram(d, x="indeks", nbins=20, title="Distribusi indeks fuzzy", **W),
            px.box(d, x="desil", y="skor", title="Skor pakar per desil"),
            px.histogram(d, x="penghasilan", title="Penghasilan ayah dan keputusan", **W),
            px.scatter(d, x="skor", y="indeks", title="Skor pakar dan indeks fuzzy", **W),
            px.line(pd.DataFrame({n: trap(Z, *s) for n, s in zip(["Rendah", "Sedang", "Tinggi"], SET)}, index=Z), title="Fungsi keanggotaan fuzzy"),
        ]
        top = d.prodi.mode().iloc[0]
        ket = [f"{int(d.kategori.isin(['LAYAK','SANGAT LAYAK']).sum())} dari {len(d)} pendaftar berkategori layak atau sangat layak.",
               f"Peminat terbanyak: {top}.",
               f"{int((d.kategori=='GUGUR ADMINISTRATIF').sum())} pendaftar gugur karena berada di desil 5 sampai 10.",
               f"Rata-rata indeks {d.indeks.mean():.3f}, median {d.indeks.median():.3f}.",
               "Sebaran skor pakar di tiap kelompok desil.",
               "Komposisi keputusan menurut penghasilan ayah.",
               "Indeks dihitung lewat kurva fuzzy, sehingga hubungannya dengan skor tidak harus lurus.",
               "Himpunan rendah, sedang, dan tinggi yang dipakai untuk fuzzifikasi."]
        for i, g in enumerate(grafik):
            if i % 2 == 0: kolom = st.columns(2)
            kolom[i % 2].plotly_chart(g, use_container_width=True)
            kolom[i % 2].caption(ket[i])
    with t4:
        st.markdown("""
1. Buka **Masuk / Daftar**, buat akun, lalu catat nomor pendaftaran Anda.
2. Lengkapi data ekonomi, hunian, prestasi, dan jarak.
3. Operator memverifikasi berkas, bila perlu dengan kunjungan rumah.
4. Penerima diumumkan melalui SK pada tab Pengumuman.

Desil 5 sampai 10 tidak memenuhi syarat administratif.""")

def pendaftar(no):
    row = db.execute("SELECT data_json FROM calon_pendaftar WHERE no_pendaftaran=?", (no,)).fetchone()
    lama = json.loads(row[0]) if row else {}
    hasil = db.execute("SELECT indeks,kategori,evaluated_at FROM hasil_evaluasi_fdss WHERE no_pendaftaran=?", (no,)).fetchone()
    st.subheader(f"Akun {no}")
    if hasil:
        a, b = st.columns(2)
        a.metric("Indeks kelayakan", hasil[0])
        b.metric("Kategori", hasil[1])
        st.progress(float(hasil[0]))
        sk = db.execute("SELECT nomor_sk FROM penetapan_final WHERE no_pendaftaran=?", (no,)).fetchone()
        if sk: st.success(f"Selamat, Anda ditetapkan dalam {sk[0]}.")
    with st.form("biodata"):
        data = {k: st.text_input(k, str(lama.get(k, ""))) for k in ["Nama Siswa", "NIK", "Asal Sekolah", "No. KIP", "No. KKS"]}
        cols = st.columns(2)
        for i, (k, v) in enumerate(OPSI.items()):
            data[k] = cols[i % 2].selectbox(k, v, index=v.index(lama[k]) if lama.get(k) in v else 0)
        data["Jarak Pusat Kota (KM)"] = st.number_input("Jarak Pusat Kota (KM)", 1.0, 60.0, min(60.0, max(1.0, float(lama.get("Jarak Pusat Kota (KM)", 5)))))
        if st.form_submit_button("Simpan dan hitung kelayakan"):
            r = save_applicant(db, no, data, cfg)
            db.commit()
            st.success(f"Tersimpan. Indeks {r['Indeks_Fuzzy']} ({r['Kategori']})")
            st.plotly_chart(px.line_polar(r=list(r["Dimensi"].values()), theta=list(r["Dimensi"]), line_close=True, range_r=[0, 1]))

def operator(user):
    d = semua()
    t1, t2, t3, t4 = st.tabs(["Verifikasi", "Simulasi What-If", "Impor Excel", "Sensitivitas dan SAW"])
    with t1:
        if not d.empty:
            ok = d.kategori != "GUGUR ADMINISTRATIF"
            d["peringkat"] = ((d.indeks * 10000).round() * 100000 + d.skor)[ok].rank(ascending=False, method="min")
        st.dataframe(d, hide_index=True)
        if not d.empty:
            no = st.selectbox("Nomor pendaftaran", d.no_pendaftaran)
            status = st.selectbox("Keputusan", ["Terverifikasi", "Berkas Tidak Valid", "Menunggu Verifikasi"])
            if st.button("Simpan verifikasi"):
                data = json.loads(db.execute("SELECT data_json FROM calon_pendaftar WHERE no_pendaftaran=?", (no,)).fetchone()[0])
                r = save_applicant(db, no, data, cfg, status)
                if status == "Terverifikasi" and not r["Flag_Gugur"]:
                    db.execute("INSERT OR REPLACE INTO calon_penerima VALUES(?,?,?,?,?)", (no, data.get("Nama Siswa"), r["Indeks_Fuzzy"], user, now()))
                db.commit()
                st.rerun()
    with t2:
        if not d.empty:
            fm = cfg["fuzzy_membership"]
            batas_lolos = st.slider("Ambang lolos (indeks)", 0.0, 1.0, float(fm["layak_min"]))
            sl = st.slider("Ambang sangat layak", 0.0, 1.0, float(fm["sangat_layak_min"]))
            dp = st.slider("Ambang dipertimbangkan", 0.0, 1.0, float(fm["dipertimbangkan_min"]))
            kuota = st.number_input("Kuota", 1, 500, 20)
            lolos = d[(d.kategori != "GUGUR ADMINISTRATIF") & (d.indeks >= batas_lolos)]
            a, b = st.columns(2)
            a.metric("Memenuhi ambang", len(lolos), len(lolos) - int(((d.kategori != "GUGUR ADMINISTRATIF") & (d.indeks >= fm["layak_min"])).sum()))
            b.metric("Masuk kuota", min(len(lolos), kuota))
            v = d[d.kategori != "GUGUR ADMINISTRATIF"].indeks
            st.write(f"Sangat layak: {(v >= sl).sum()}, layak: {((v >= batas_lolos) & (v < sl)).sum()}, dipertimbangkan: {((v >= dp) & (v < batas_lolos)).sum()}, kurang layak: {(v < dp).sum()}")
            if st.button("Ekspor nominasi ke calon_penerima"):
                nom = lolos[lolos.status_verifikasi == "Terverifikasi"].head(kuota)
                db.execute("DELETE FROM calon_penerima")
                for r in nom.itertuples():
                    db.execute("INSERT INTO calon_penerima VALUES(?,?,?,?,?)", (r.no_pendaftaran, r.nama, r.indeks, user, now()))
                db.commit()
                st.success(f"{len(nom)} kandidat terverifikasi diekspor")
            st.plotly_chart(px.histogram(d, x="indeks", nbins=25, color_discrete_sequence=["#9C2F52"]).add_vline(x=batas_lolos, line_color="#C05621"), use_container_width=True)
    with t3:
        f = st.file_uploader("File .xlsx", type="xlsx")
        if f and st.button("Impor data"):
            df, _ = clean(pd.read_excel(f, dtype={"NIK": str}))
            for rec in df.to_dict("records"):
                save_applicant(db, rec["No_Pendaftaran"], rec, cfg)
            db.commit()
            st.success(f"{len(df)} baris diimpor")

    with t4:
        baris = [json.loads(x[0]) for x in db.execute("SELECT data_json FROM calon_pendaftar")]
        if len(baris) > 1:
            data = pd.DataFrame(baris)
            s2, s3 = copy.deepcopy(cfg), copy.deepcopy(cfg)
            s2["pengali"].update(pekerjaan=1.5, penghasilan=1.5)
            for k in ["no_kip", "no_kks"]: s2["bobot_khusus"][k] *= 0.7
            s3["pengali"]["jarak"] = 2.0
            sk = {"S1 Baseline": rank_df(data, cfg), "S2 Ekonomi": rank_df(data, s2), "S3 Pelosok": rank_df(data, s3)}
            dasar = sk["S1 Baseline"]
            ok = dasar[~dasar.Flag_Gugur].index
            r = pd.DataFrame({k: v.loc[ok, "Peringkat"].astype(float) for k, v in sk.items()})
            X = pd.DataFrame(list(dasar.loc[ok, "Poin"]), index=ok)
            w = pd.Series({k: v[1] for k, v in batas(cfg).items()})
            r["SAW"] = (X / X.max().replace(0, 1) * (w[X.columns] / w.sum())).sum(axis=1).rank(ascending=False, method="min")
            st.write("Korelasi peringkat Spearman")
            st.dataframe(r.rank().corr().round(4))
            r.insert(0, "Nama", data.loc[ok].get("Nama Siswa"))
            top = r.sort_values("S1 Baseline").head(10)
            st.write("Peringkat Top-10 baseline di tiap skenario dan SAW")
            st.dataframe(top, hide_index=True)
            st.plotly_chart(px.line(top.melt("Nama", var_name="Skenario", value_name="Peringkat"), x="Skenario", y="Peringkat", color="Nama", markers=True).update_yaxes(autorange="reversed"), use_container_width=True)

def admin():
    t1, t2, t3 = st.tabs(["Editor bobot", "Penerbitan SK", "Cadangan"])
    with t1:
        baru = copy.deepcopy(cfg)
        bk = baru["bobot_khusus"]
        for k in ["aktif_dtsen", "no_kip", "no_kks"]:
            bk[k] = st.number_input(k, 0, 500, int(bk[k]))
        for k in bk["desil"]:
            bk["desil"][k] = st.number_input(f"Desil {k}", 0, 500, int(bk["desil"][k]))
        for k in baru["batas_jarak_km"]:
            baru["batas_jarak_km"][k] = st.number_input(f"Batas jarak {k} (km)", 0, 60, int(baru["batas_jarak_km"][k]))
        for k in baru["bobot_prioritas_umum"]:
            baru["bobot_prioritas_umum"][k] = st.number_input(k, 0, 200, int(baru["bobot_prioritas_umum"][k]))
        for k, v in baru["fuzzy_membership"].items():
            baru["fuzzy_membership"][k] = st.slider(k, 0.0, 1.0, float(v))
        if st.button("Simpan, cadangkan, dan evaluasi ulang"):
            os.makedirs(BACKUP, exist_ok=True)
            stempel = datetime.now().strftime("%Y%m%d_%H%M%S")
            db.commit(); db.execute("PRAGMA wal_checkpoint(FULL)")
            shutil.copy2(DB, f"{BACKUP}/db_{stempel}.db")
            shutil.copy2(CFG, f"{BACKUP}/rules_{stempel}.json")
            save_cfg(baru, CFG)
            st.success(f"{reevaluate(db, baru, True)} data dievaluasi ulang pada {now()}")
        if st.button("Batch re-evaluation"):
            st.success(f"{reevaluate(db, cfg, True)} data dievaluasi ulang")
    with t2:
        nomor = st.text_input("Nomor SK", "SK/042/UNIVED-KIP/2026")
        kuota = st.number_input("Kuota penerima", 1, 500, 10)
        cal = pd.read_sql_query("SELECT * FROM calon_penerima ORDER BY indeks DESC", db)
        st.dataframe(cal, hide_index=True)
        if st.button("Terbitkan SK") and not cal.empty:
            db.execute("DELETE FROM penetapan_final")
            for r in cal.head(kuota).itertuples():
                db.execute("INSERT INTO penetapan_final VALUES(?,?,?,?,?)", (r.no_pendaftaran, nomor, r.nama, r.indeks, now()))
            db.commit()
            st.success("SK diterbitkan")
    with t3:
        st.dataframe(pd.read_sql_query("SELECT username,nama,role FROM users", db), hide_index=True)
        with st.form("staf"):
            st.write("Tambah akun staf")
            un, nl = st.text_input("Username baru"), st.text_input("Nama")
            rl, pw = st.selectbox("Peran", ["operator", "admin"]), st.text_input("Password (min. 8)", type="password")
            if st.form_submit_button("Tambah") and un.strip() and len(pw) >= 8:
                db.execute("INSERT OR IGNORE INTO users VALUES(?,?,?,?)", (un.strip(), hash_pwd(pw), nl, rl))
                db.commit()
                st.success("Akun ditambahkan")
        buf = io.BytesIO()
        semua().to_excel(buf, index=False)
        st.download_button("Unduh laporan Excel", buf.getvalue(), "laporan_kip.xlsx")

u = st.session_state.get("user")
menu = ["Publik"] + ({"pendaftar": ["Calon Pendaftar"], "operator": ["Operator"], "admin": ["Administrator", "Operator"]}[u[1]] if u else ["Masuk / Daftar"])
pilih = st.sidebar.radio("Portal", menu)
if u and st.sidebar.button("Keluar"):
    del st.session_state.user
    st.rerun()

if pilih == "Publik": publik()
elif pilih == "Calon Pendaftar": pendaftar(u[0])
elif pilih == "Operator": operator(u[0])
elif pilih == "Administrator": admin()
else:
    a, b = st.columns(2)
    with a.form("masuk"):
        nama, pw = st.text_input("Username"), st.text_input("Password", type="password")
        if st.form_submit_button("Masuk"):
            r = db.execute("SELECT password_hash,role FROM users WHERE username=?", (nama.strip(),)).fetchone()
            if r and verify_pwd(pw, r[0]):
                st.session_state.user = (nama.strip(), r[1])
                st.rerun()
            st.error("Username atau password salah.")
    with b.form("daftar"):
        nm, pw2 = st.text_input("Nama lengkap"), st.text_input("Password baru (min. 8 karakter)", type="password")
        if st.form_submit_button("Buat akun pendaftar"):
            if nm.strip() and len(pw2) >= 8:
                no = f"KIP2026-{secrets.token_hex(3).upper()}"
                db.execute("INSERT INTO users VALUES(?,?,?,'pendaftar')", (no, hash_pwd(pw2), nm.strip()))
                db.commit()
                st.success(f"Akun dibuat. Username Anda: {no}")
            else:
                st.error("Isi nama dan password minimal 8 karakter.")
