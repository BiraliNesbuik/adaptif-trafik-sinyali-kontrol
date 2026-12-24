"""Tek koşu için gerçek Kafka, Spark ve ClickHouse ölçümleri."""
import csv
import gzip
import json
import subprocess
import time
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from statistics import mean

KOK = Path(__file__).resolve().parents[1]
BURASI = KOK / "experiments/denetim"
SONUC = KOK / "experiments/results"
DC = ["docker","compose"]

def dogrula(kosul, mesaj):
    if not kosul:
        raise ValueError(mesaj)

def seritler(ag, tls):
    with (gzip.open if ag.suffix == '.gz' else open)(ag, 'rb') as f:
        root = ET.parse(f).getroot()
    sonuc = {(x.get('tl'), x.get('from')+'_'+x.get('fromLane'))
             for x in root.findall('connection') if x.get('tl') in tls}
    dogrula({t for t,_ in sonuc} == set(tls), 'Ağ ile TLS_IDS uyuşmuyor')
    return sonuc

def akis(yol, rid, adim, sure, serit):
    say = Counter()
    kuyruk = Counter()
    with yol.open(encoding='utf-8-sig') as f:
        for satir in f:
            d = json.loads(satir)
            t = d['sim_t']
            dogrula(d['run_id']==rid and d['tip']=='serit' and t==int(t)
                     and d['kol'] in ('ana','yan'), 'Beklenmeyen mesaj')
            say[int(t), d['tls'], d['serit']] += 1
            if 1 <= t <= sure:
                kuyruk[d['kol']] += d['duran']
    beklenen = {(s,k,l) for s in range(1,adim+1) for k,l in serit}
    eksik = beklenen - say.keys()
    fazla = say.keys() - beklenen
    tekrar = sum(n-1 for n in say.values())
    if eksik or fazla or tekrar:
        raise ValueError(f'Eksik {len(eksik)}, tekrar {tekrar}, beklenmeyen {len(fazla)}. '
                         f'İlk eksik örnekler {sorted(eksik)[:3]}')
    return dict(ham_kayit=len(say), eksik=0, tekrar=0, kapsama_yuzde=100,
                ort_kuyruk=sum(kuyruk.values())/sure,
                ana_kuyruk=kuyruk['ana']/sure, yan_kuyruk=kuyruk['yan']/sure)

def spark_ozet(dosya, rid, beklenen):
    if not dosya.exists():
        return None
    with dosya.open(encoding='utf-8-sig',newline='') as f:
        satir = [s for s in csv.DictReader(f,delimiter=';') if s['run_id']==rid]
    if not satir or any(not s.get('islem_suresi_ms') for s in satir):
        return None
    dogrula(len({(s['spark_query_id'],s['batch_id']) for s in satir})==len(satir),
             'Spark grup kaydı tekrarlanmış')
    n = sum(int(s['kayit_sayisi']) for s in satir)
    if n < beklenen:
        return None
    dogrula(n==beklenen and all(int(s['ham_kayit'])==int(s['kayit_sayisi']) for s in satir),
             'Spark ve Kafka sayıları farklı')
    sn = sum(float(s['islem_suresi_ms']) for s in satir)/1000
    return dict(spark_kayit=n, batch_sayisi=len(satir), aktif_sure_sn=sn, isleme_kayit_sn=n/sn)

def yaz_csv(yol, satirlar):
    if not satirlar:
        return
    gecici = yol.with_suffix('.tmp')
    with gecici.open('w', encoding='utf-8-sig',newline='') as f:
        y = csv.DictWriter(f, fieldnames=list(satirlar[0]), delimiter=';')
        y.writeheader()
        for s in satirlar:
            y.writerow({k:format(v,'.5f').replace('.',',') if isinstance(v,float) else v
                        for k,v in s.items()})
    gecici.replace(yol)

def calistir(komut, girdi=None, sure=120, sessiz=False):
    p = subprocess.run(komut, input=girdi, capture_output=True, text=True,
                       encoding='utf-8',errors='replace',cwd=KOK,timeout=sure)
    if p.returncode:
        raise RuntimeError('Docker komutu başarısız. '+ ('Ayarları denetleyin.' if sessiz else
                                (p.stdout+p.stderr)[-1400:]))
    return p.stdout

def kafka(eylem,rid):
    return calistir(DC+['run','--rm','--no-deps','-T','-v',str(BURASI)+':/deney:ro',
                    'sumo-bridge','python','/deney/akisi_oku.py',eylem,rid],sure=420)

def sql(sorgu):
    cmd = 'exec clickhouse-client --user "$CLICKHOUSE_USER" --password "$CLICKHOUSE_PASSWORD" --database "$CLICKHOUSE_DB"'
    return calistir(DC+['exec','-T','clickhouse','sh','-c',cmd],sorgu+' FORMAT JSONEachRow\n',sure=40)

def incele(rid,adim,tls,ham,pencere,kayma,mod,klasor):
    beklenen={(k,kol,t) for k in tls for kol in ('ana','yan') for t in range(pencere,adim+1,kayma)}
    son=time.monotonic()+240
    while True:
        spark=spark_ozet(SONUC/'spark_performans.csv',rid,ham)
        veri=sql(f"SELECT tls,kol,bitis FROM traffic_metrics FINAL WHERE run_id='{rid}'")
        gercek={(s['tls'],s['kol'],int(s['bitis'])) for s in map(json.loads,veri.splitlines())}
        if spark and gercek==beklenen:
            break
        if time.monotonic()>=son:
            raise RuntimeError(f'Spark CSV tam mı? {bool(spark)}. ClickHouse {len(gercek)}/{len(beklenen)} pencere. Sonuç onaylanmadı.')
        time.sleep(5)
    karar=sql(f"SELECT tls,sim_t,program,durum,gecikme_sn,karar_gecikme_sn FROM traffic_applied FINAL WHERE run_id='{rid}' ORDER BY sim_t")
    (klasor/'kararlar.jsonl').write_text(karar,encoding='utf-8')
    uygulanan=[s for s in map(json.loads,karar.splitlines()) if s['durum']=='uygulandi']
    dogrula(mod!='fixed' or not uygulanan,'Sabit koşuda plan değişti')
    gec=[float(s['gecikme_sn']) for s in uygulanan if s['gecikme_sn'] is not None]
    return dict(**spark,pencereler=len(gercek),uygulanan=len(uygulanan),
                ort_gecikme_sn=sum(gec)/len(gec) if gec else None,
                maks_gecikme_sn=max(gec,default=None))


def denetle(deney, sonuc):
    rid = deney["run_id"]
    klasor = SONUC / ("denetim_" + rid)
    kafka("bitir",rid)
    cfg = json.loads(calistir(DC+["config","--format","json"],sessiz=True))["services"]
    env = cfg["spark-processor"]["environment"]
    tls = [t.strip() for t in cfg["sumo-bridge"]["environment"]["TLS_IDS"].split(",")]
    yol = KOK / deney["sumo_config"].lstrip("/")
    ag = yol.parent / ET.parse(yol).find("input/net-file").get("value")
    adim = deney["adim"]
    ham = akis(klasor/"ham.jsonl",rid,adim,sonuc["olcum_suresi"],seritler(ag,tls))
    sistem = incele(rid,adim,tls,ham["ham_kayit"],int(env["WINDOW_SECONDS"]),
                    int(env["SLIDE_SECONDS"]),deney["mod"],klasor)
    kayit = dict(**sonuc, strateji=rid.split("-")[0], adim=adim, **ham, **sistem)
    yaz_csv(klasor/"ozet.csv",[kayit])
    print("Kontrol tamamlandı", klasor/"ozet.csv")
    print("Ham kayıt",ham["ham_kayit"],"Uygulanan karar",sistem["uygulanan"])
    if deney["mod"]=="adaptive" and deney["senaryo"]!="normal" and not sistem["uygulanan"]:
        print("UYARI Yoğun senaryoda karar uygulanmadı. Servis günlüklerini inceleyin.")
