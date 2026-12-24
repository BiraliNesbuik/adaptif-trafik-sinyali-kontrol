"""Eşleşmiş koşulardan karşılaştırma tablosu ve SVG üretir."""
from pathlib import Path
import argparse
import json
import csv
from statistics import mean
from canli_olcum import yaz_csv

ROOT = Path(__file__).resolve().parents[1]
SEN = ('normal','surge','yan_yogunluk')
ETIKET = ('Normal trafik','Ana yol yoğun','Yan yol yoğun')
METRIK = ('bekleme','seyahat','kuyruk','ana','yan','hiz','durus','throughput','zaman_kaybi')


def canli():
    for p in (ROOT/'experiments/results').glob('denetim_*/ozet.csv'):
        with p.open(encoding='utf-8-sig') as f:
            x = next(csv.DictReader(f,delimiter=';'))
        d = dict(senaryo=x['senaryo'],seed=int(x['seed']),mod='fixed' if x['mod']=='fixed' else x['strateji'])
        for k in METRIK:
            alan = {'ana':'ana_kuyruk','yan':'yan_kuyruk','throughput':'throughput'}.get(k,'ort_'+k)
            d[k] = float(x[alan].replace(',','.'))
        yield d


def tablo(veriler, modlar):
    gruplar = {}
    for d in veriler:
        key = d['senaryo'],d['seed'],d['mod']
        if key in gruplar:
            raise ValueError(f'Aynı deney birden fazla kez yapılmış. Karşılaştırma için tek koşu seçin. {key}')
        gruplar[key] = d
    sonuc = []
    for s in SEN:
        for k in METRIK:
            satir = dict(senaryo=s,metrik=k)
            for m in modlar:
                satir[m] = mean(gruplar[s,n,m][k] for n in (101,102,103))
                if m!='fixed':
                    yon = 1 if k in ('hiz','throughput') else -1
                    satir[m+'_iyilesme'] = 100*yon*(satir[m]/satir['fixed']-1) if satir['fixed'] else None
            sonuc.append(satir)
    return sonuc


def grafik(satirlar,modlar):
    etiket = {'fixed':'Sabit','local':'Yerel','corridor':'Koridor'}
    renk = {'fixed':'#516684','local':'#bd6200','corridor':'#007569'}
    s = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 542" font-family="Arial,sans-serif" font-size="16" fill="#152e42">',
         '<rect width="880" height="542" fill="white"/>',
         '<text x="28" y="40" font-size="23" font-weight="bold">Araç başına ortalama bekleme (saniye)</text>']
    for i,ad in enumerate(SEN):
        row = next(r for r in satirlar if r['senaryo']==ad and r['metrik']=='bekleme')
        y = 85+153*i
        s.append(f'<text x="28" y="{y}" font-weight="bold">{ETIKET[i]}</text>')
        for j,m in enumerate(modlar):
            a=y+14+31*j
            w=10*row[m]
            s.append(f'<text x="28" y="{a+17}">{etiket[m]}</text><rect x="130" y="{a}" width="{w}" height="22" rx="4" fill="{renk[m]}"/><text x="{140+w}" y="{a+17}">{row[m]:.2f}</text>')
    return ''.join(s)+'</svg>'


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--canli',action='store_true')
    args=parser.parse_args()
    if args.canli:
        klasor=ROOT/'experiments/results'
        veri=list(canli())
        modlar=['fixed','corridor']
    else:
        klasor=ROOT/'docs'
        veri=list(map(json.loads,(klasor/'pilot.jsonl').read_text().splitlines()))
        modlar=['fixed','local','corridor']
    try:
        satirlar=tablo(veri,modlar)
    except KeyError as hata:
        raise SystemExit(f'Eksik deney veya alan {hata}')
    yaz_csv(klasor/'karsilastirma.csv',satirlar)
    (klasor/'bekleme.svg').write_text(grafik(satirlar,modlar),encoding='utf-8')
    print(klasor)
