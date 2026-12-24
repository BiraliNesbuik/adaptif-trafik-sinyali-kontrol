"""Gerçek SUMO/TraCI ile çevrimdışı trafik deneyi. Kafka gecikmesini ölçmez."""
import sys
import threading
import subprocess
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from collections import deque
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'services/decision-service'), str(ROOT/'services/sumo-bridge')]
import traci
from traci import constants as C
from bridge.topoloji import kollari_cikar
from bridge.kontrol import Kontrolcu
from koridor import ayarla


def deney(s, seed, mod, env):
    akis = ayarla(dict(env, DECISION_STRATEGY='local' if mod=='fixed' else mod))
    k, ids, w = akis.k, akis.ids, akis.pencere
    cfg = ROOT/'sumo/scenarios'/s/(s+'.sumocfg')
    sure = int(ET.parse(cfg).find('time/end').get('value'))
    rid = f"{s}-{seed}-{mod}"
    ek = ['--time-to-teleport','-1'] if '--teleport-kapali' in sys.argv else []
    traci.start(['sumo','-c',str(cfg),'--seed',str(seed),'--no-step-log','--no-warnings',*ek,
                 '--tripinfo-output','stdout','--tripinfo-output.write-unfinished','true'],
                label=rid,stdout=subprocess.PIPE)
    c = traci.getConnection(rid)
    xml = []
    reader = threading.Thread(target=lambda: xml.append(c._process.stdout.read()))
    reader.start()
    try:
        plans = (k.sabit_plan,k.ana_plan,k.yan_plan)
        kav = kollari_cikar(c,ids,*plans)
        kontrol = Kontrolcu(c,ids,plans,'fixed' if mod=='fixed' else 'adaptive',{})
        lanes = {(t,kol):[l for l,v in kav[t].seritler.items() if v==kol]
                 for t in ids for kol in ('ana','yan')}
        for ls in lanes.values():
            for l in ls:
                c.lane.subscribe(l,[C.LAST_STEP_OCCUPANCY,C.LAST_STEP_VEHICLE_HALTING_NUMBER])
        hist = {a:deque(maxlen=w) for a in lanes}
        q = {'ana':0,'yan':0}
        degisim = []
        t = 0
        teleport = 0
        while t < sure+int(env.get('DRAIN_LIMIT_SECONDS',1800)):
            if t >= sure and not c.simulation.getMinExpectedNumber():
                break
            c.simulationStep()
            t += 1
            teleport += c.simulation.getStartingTeleportNumber()
            veriler = c.lane.getAllSubscriptionResults()
            for a,ls in lanes.items():
                hist[a].append(mean(round(veriler[l][C.LAST_STEP_OCCUPANCY],4) for l in ls))
                if t<=sure:
                    q[a[1]] += sum(veriler[l][C.LAST_STEP_VEHICLE_HALTING_NUMBER] for l in ls)
                if mod!='fixed' and t>=w and (t-w)%k.kayma==0:
                    for karar in akis.al(dict(tls=a[0],kol=a[1],bitis=t,run_id=rid,
                                               ort_doluluk=round(mean(hist[a]),4),son_olcum_wall_t=t)):
                        kontrol.karar_al(karar)
            for olay in kontrol.adim(t,t):
                if olay['durum']=='uygulandi':
                    degisim.append([t,olay['tls'],olay['program']])
        if c.simulation.getMinExpectedNumber():
            raise ValueError("Ag bosalmadi")
    finally:
        c.close()
        reader.join()
    raw = xml[0]
    arac = ET.fromstring(raw[raw.index(b'<tripinfos'):raw.index(b'</tripinfos>')+12]).findall('tripinfo')
    def values(key):
        return [float(a.get(key)) for a in arac]
    if min(values('arrival'))<0:
        raise ValueError('Bitmeyen yolculuk')
    return dict(senaryo=s,seed=seed,mod=mod,n=len(arac),adim=t,teleport=teleport,
                bekleme=mean(values('waitingTime')),seyahat=mean(values('duration')),
                zaman_kaybi=mean(values('timeLoss')),durus=mean(values('waitingCount')),
                hiz=3.6*sum(values('routeLength'))/sum(values('duration')),
                throughput=sum(x<=sure for x in values('arrival'))*3600/sure,
                ana=q['ana']/sure,yan=q['yan']/sure,kuyruk=sum(q.values())/sure,degisim=degisim)


if __name__ == '__main__':
    env = dict(line.strip().split('=',1) for line in (ROOT/'.env').read_text(encoding='utf-8-sig').splitlines()
               if '=' in line and not line.lstrip().startswith('#'))
    for s in ('surge','normal','yan_yogunluk'):
        for n in (101,102,103):
            for m in ('fixed','local','corridor'):
                if "--teleport-kapali" in sys.argv and (s,n)!=("yan_yogunluk",102):
                    continue
                print(json.dumps(deney(s,n,m,env)),flush=True)
