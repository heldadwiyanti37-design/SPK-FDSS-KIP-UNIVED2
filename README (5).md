# SPK Seleksi KIP Kuliah — Universitas Lembah Dempo (FDSS v4.0)

**Penyusun:** Helda Dwi Yanti (NPM: 2431056, SI 5B)
**Mata Kuliah:** Sistem Pendukung Keputusan (MPP215205) — UAS Capstone Project

## Arsitektur Sistem
- `UAS_Capstone_FDSS_KIP_Unived_2431056_Helda_Dwi_Yanti.ipynb`: Pipeline 8 tahap + cleaning otomatis + kriteria ke-15 (`Jarak Pusat Kota (KM)`) + analisis sensitivitas 3 skenario + komparasi FDSS vs SAW.
- `fdss_engine.py`: Mesin inferensi fuzzy (`trapmf`/`trimf` + defuzzifikasi Centroid) & batas skor dinamis dari `rules_config.json`.
- `app.py`: Aplikasi multi-portal Streamlit (Publik + privasi NIK, Calon Pendaftar, Operator + What-If Analysis, Admin + auto-backup & batch re-evaluation).
- `rules_config.json`: Basis pengetahuan & parameter bobot 15 kriteria.
- `Laporan_Evaluasi_Rekomendasi_UAS.pdf`: Dokumen audit, sensitivitas, dan rekomendasi eksekutif.

## Daftar Pustaka / Dependensi
- Streamlit, Pandas, NumPy, OpenPyXL, Plotly, SciPy, Matplotlib, Seaborn.
