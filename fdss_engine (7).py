import re, json
import numpy as np
import pandas as pd

def trapmf(x, p):
    a,b,c,d = map(float,p); x=np.asarray(x,dtype=float)
    left=np.ones_like(x) if a==b else np.clip((x-a)/(b-a),0,1)
    right=np.ones_like(x) if c==d else np.clip((d-x)/(d-c),0,1)
    return np.maximum(0,np.minimum(left,right))

def trimf(x,p):
    a,b,c=map(float,p); x=np.asarray(x,dtype=float)
    left=np.ones_like(x) if a==b else (x-a)/(b-a)
    right=np.ones_like(x) if b==c else (c-x)/(c-b)
    return np.maximum(0,np.minimum(left,right))

def load_rules(config_path='rules_config.json'):
    with open(config_path,'r',encoding='utf-8') as f: return json.load(f)

def _poin_jarak(km,cfg):
    try: km=float(km)
    except Exception: km=30.0
    km=float(np.clip(km,1,60))
    a=cfg.get('kriteria_jarak',{}).get('aturan',{})
    if km>30: return float(a.get('>30',30))
    if km>=21: return float(a.get('21-30',25))
    if km>=11: return float(a.get('11-20',20))
    if km>=5: return float(a.get('5-10',15))
    return float(a.get('<5',10))

def _clean(v):
    if pd.isna(v) or str(v).strip()=='': return 'Tidak Diketahui'
    return re.sub(r'\s+',' ',str(v)).strip().lower()

def _base_score(row,cfg):
    # Seluruh bobot berasal dari rules_config.json.
    bk,bu=cfg['bobot_khusus'],cfg['bobot_prioritas_umum']; score=0.0; veto=False; reasons=[]; d={}
    def txt(k): return _clean(row.get(k,''))
    active=txt('Aktif DTSEN')
    d['Aktif DTSEN']=float(bk['aktif_dtsen']) if 'aktif' in active and 'tidak' not in active else 0.0; score+=d['Aktif DTSEN']
    m=re.search(r'\d+',txt('Desil DTSEN'))
    if m:
        des=int(m.group())
        if str(des) in bk['desil']: d['Desil DTSEN']=float(bk['desil'][str(des)])
        elif des>=5: d['Desil DTSEN']=0.0; veto=True; reasons.append(f'Desil {des}: GUGUR ADMINISTRATIF')
        else: d['Desil DTSEN']=0.0
    else: d['Desil DTSEN']=0.0
    score+=d['Desil DTSEN']
    for col,key in [('No. KIP','no_kip'),('No. KKS','no_kks')]:
        v=txt(col); d[col]=float(bk[key]) if v not in ['-','0','nan','none','tidak diketahui','tidak ada'] else 0.0; score+=d[col]
    def job(v,is_mom=False):
        t=_clean(v)
        if any(k in t for k in ['belum','tidak bekerja']) or (is_mom and 'ibu rumah tangga' in t): return float(bu['P1'])
        if any(k in t for k in ['buruh','harian lepas','pembantu']): return float(bu['P2'])
        if any(k in t for k in ['tukang','mekanik','sopir','penata','seniman']): return float(bu['P3'])
        if any(k in t for k in ['pedagang','petani','pekebun','peternak','nelayan']): return float(bu['P4'])
        if any(k in t for k in ['guru','perawat','bidan','karyawan','swasta','honorer','pensiunan']): return float(bu['P5'])
        return float(bu['P6'])
    d['Pekerjaan Ortu']=job(row.get('Pekerjaan Ayah',''))+job(row.get('Pekerjaan Ibu',''),True); score+=d['Pekerjaan Ortu']
    def income(v):
        t=_clean(v)
        if 'tidak berpenghasilan' in t: return float(bu['P1'])
        if '<' in t or 'kurang' in t or ('1.000.000' in t and '2.500.000' not in t): return float(bu['P2'])
        if '1.000.000' in t and '2.500.000' in t: return float(bu['P3'])
        if '2.500.001' in t: return float(bu['P4'])
        return float(bu['P5'])
    d['Penghasilan Ortu']=income(row.get('Penghasilan Ayah',''))+income(row.get('Penghasilan Ibu','')); score+=d['Penghasilan Ortu']
    t=txt('Kepemilikan Rumah'); p=bu['P1'] if ('bebas sewa' in t or 'menumpang' in t) else bu['P2'] if ('kontrak' in t or 'sewa' in t) else bu['P3'] if 'milik sendiri' in t else bu['P4']; score+=p; d['Kepemilikan Rumah']=float(p)
    t=txt('Sumber Listrik'); p=bu['P1'] if 'tidak ada' in t else bu['P2'] if 'menumpang' in t else bu['P3'] if ('genset' in t or 'mandiri' in t) else bu['P4']; score+=p; d['Sumber Listrik']=float(p)
    t=txt('Luas Tanah'); p=bu['P1'] if ('tidak memiliki' in t or '0 m2' in t) else bu['P2'] if ('sempit' in t or '< 50' in t) else bu['P3'] if ('50-100' in t or 'sederhana' in t) else bu['P4'] if ('101-200' in t or 'menengah' in t) else bu['P5']; score+=p; d['Luas Tanah']=float(p)
    t=txt('Luas Bangunan') if 'Luas Bangunan' in row else txt('Sumber Bangunan'); p=bu['P1'] if ('sangat sempit' in t or 'darurat' in t or '< 21' in t) else bu['P2'] if ('kecil' in t or '21 - 36' in t or '21-36' in t) else bu['P3'] if ('sederhana' in t or '37-60' in t) else bu['P4'] if ('menengah' in t or '61-100' in t) else bu['P5']; score+=p; d['Luas Bangunan']=float(p)
    t=txt('Sumber Air'); p=bu['P1'] if any(k in t for k in ['mata air','sungai','danau','hujan']) else bu['P2'] if ('sumur gali' in t or 'terlindung' in t) else bu['P3'] if any(k in t for k in ['bor','pompa','isi ulang']) else bu['P4']; score+=p; d['Sumber Air']=float(p)
    t=txt('MCK'); p=bu['P1'] if 'berbagi' in t else bu['P2'] if 'diluar' in t else bu['P3']; score+=p; d['MCK']=float(p)
    d['Rumah & Sanitasi']=float(d['Kepemilikan Rumah']+d['Sumber Listrik']+d['Luas Tanah']+d['Luas Bangunan']+d['Sumber Air']+d['MCK'])
    t=txt('Prestasi Siswa'); prest=bu['P1'] if 'nasional' in t else bu['P2'] if ('provinsi' in t or 'provensi' in t) else bu['P3'] if ('kabupaten' in t or 'kota' in t) else bu['P4'] if 'sekolah' in t else bu['P5']
    t=txt('Jumlah Tanggungan'); tang=bu['P1'] if ('>6' in t or t=='6') else bu['P2'] if '5' in t else bu['P3'] if '4' in t else bu['P4'] if '3' in t else bu['P5'] if '2' in t else bu['P6']
    d['Prestasi & Tanggungan']=float(prest+tang); score+=d['Prestasi & Tanggungan']
    return float(score),bool(veto),'; '.join(reasons) if reasons else 'Memenuhi Syarat Administratif',d

def _centroid(values):
    domain=np.linspace(0,1,1001); ds=[]
    for x in values:
        x=float(np.clip(x,0,1)); ds.append({'rendah':float(trapmf([x],(0,0,.30,.50))[0]),'sedang':float(trimf([x],(.25,.50,.75))[0]),'tinggi':float(trapmf([x],(.50,.70,1,1))[0])})
    low=max(0.0,1.0-float(np.mean([z['tinggi'] for z in ds]))); mid=float(np.mean([z['sedang'] for z in ds])); high=float(np.mean([z['tinggi'] for z in ds]))
    agg=np.maximum.reduce([np.minimum(trapmf(domain,(0,0,.25,.45)),low),np.minimum(trimf(domain,(.25,.50,.75)),mid),np.minimum(trapmf(domain,(.55,.75,1,1)),high)])
    area=float(np.trapezoid(agg,domain))
    return float(np.trapezoid(domain*agg,domain)/area) if area>0 else float(np.mean(values))

def evaluate_applicant(row,cfg):
    score,veto,reason,detail=_base_score(row,cfg); bu,bk=cfg['bobot_prioritas_umum'],cfg['bobot_khusus']
    dist=_poin_jarak(row.get('Jarak Pusat Kota (KM)',30),cfg); detail['Jarak Pusat Kota (KM)']=dist
    c1max=max(float(bk['aktif_dtsen'])+max(map(float,bk['desil'].values()))+float(bk['no_kip'])+float(bk['no_kks']),1.0)
    c2max=max(4*max(map(float,bu.values())),1.0); c3max=max(6*max(map(float,bu.values())),1.0); c4max=max(2*max(map(float,bu.values()))+30,1.0)
    dims=[(detail['Aktif DTSEN']+detail['Desil DTSEN']+detail['No. KIP']+detail['No. KKS'])/c1max,
          (detail['Pekerjaan Ortu']+detail['Penghasilan Ortu'])/c2max,
          detail['Rumah & Sanitasi']/c3max,
          (detail['Prestasi & Tanggungan']+dist)/c4max]
    detail['Dimensi_Fuzzy']={f'C{i+1}':round(float(v),4) for i,v in enumerate(dims)}
    idx=0.0 if veto else round(_centroid(dims),4)
    fm=cfg['fuzzy_membership']; category='GUGUR ADMINISTRATIF' if veto else 'SANGAT LAYAK' if idx>=fm['sangat_layak_min'] else 'LAYAK' if idx>=fm['layak_min'] else 'DIPERTIMBANGKAN' if idx>=fm['dipertimbangkan_min'] else 'KURANG LAYAK'
    return {'Skor_Pakar':score+dist,'Indeks_Fuzzy':idx,'Kategori_Keputusan':category,'Flag_Gugur':veto,'Keterangan':reason,'Detail_Poin':detail}
