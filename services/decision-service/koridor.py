"""Sıralı Kafka pencereleri ve koridor planı. Ağ ve Kafka bağımlılığı yok."""
from math import isfinite
from karar import KararMekanizmasi


def ayarla(env):
    ids = tuple(x.strip() for x in env["TLS_IDS"].split(","))
    k = KararMekanizmasi(
        env["BASE_PROGRAM"], env["MAIN_PROGRAM"], env["SIDE_PROGRAM"],
        float(env["HIGH_ENTER_OCC"]), float(env["HIGH_EXIT_OCC"]),
        int(env["CONSECUTIVE_WINDOWS"]), int(env["MIN_CONTROL_INTERVAL"]),
        int(env["SLIDE_SECONDS"]))
    return Akis(k, ids, int(env["WINDOW_SECONDS"]), env.get("DECISION_STRATEGY", "corridor"),
                int(env.get("MAX_LATE_WINDOWS", "6")))


class Akis:
    def __init__(self, k, ids, pencere, strateji="corridor", gec=6):
        if not ids or not all(ids) or len(set(ids)) != len(ids):
            raise ValueError("TLS_IDS benzersiz ve akış yönünde olmalı")
        if strateji not in ("local", "corridor"):
            raise ValueError("DECISION_STRATEGY local veya corridor olmalı")
        if min(pencere, k.kayma, k.ardisik_pencere, gec) < 1 or k.min_kontrol_suresi < 0:
            raise ValueError("Süre ve pencere ayarları hatalı")
        if not 0 <= k.dusuk_esik < k.yuksek_esik <= 1:
            raise ValueError("Doluluk eşikleri hatalı")
        self.k, self.ids, self.pencere = k, tuple(ids), pencere
        self.strateji, self.gec = strateji, gec
        self.sira, self.tampon = {}, {}
        self.plan, self.son, self.blok = {}, {}, {}

    def al(self, v):
        r, t, kol = v["run_id"], v["tls"], v["kol"]
        b = int(v["bitis"])
        if t not in self.ids or kol not in ("ana", "yan"):
            return []
        if b < self.pencere or (b-self.pencere) % self.k.kayma:
            return []
        if not 0 <= v["ort_doluluk"] <= 1 or not isfinite(v["son_olcum_wall_t"]):
            raise ValueError("Geçersiz ölçüm")
        grup = self.ids if self.strateji == "corridor" else (t,)
        key = (r, grup)
        s = self.sira.setdefault(key, self.pencere)
        if b < s:
            return []
        buf = self.tampon.setdefault(key, {})
        buf.setdefault(b, {}).setdefault((t, kol), v)
        cikti = []
        while buf:
            satir = buf.get(s, {})
            if len(satir) == 2*len(grup):
                cikti.extend(self._sec(r, s, grup, satir))
            elif max(buf) < s + self.gec*self.k.kayma:
                break
            else:
                print(f"Eksik pencere atlandi: {r} {grup} {s}", flush=True)
            buf.pop(s, None)
            s += self.k.kayma
            self.sira[key] = s
        return cikti

    def _sec(self, r, b, grup, satir):
        # Yerel istek ve SUMO'ya gönderilen hedef ayrı tutulur.
        k = self.k
        hedef = {}
        for t in grup:
            ana, yan = (satir[t, kol]["ort_doluluk"] for kol in ("ana", "yan"))
            k.degerlendir(r, t, b, ana, yan)
            hedef[t] = k.durumlar[r, t]["plan"]

        if self.strateji == "corridor":
            # Ana yol isteği varken en erken tetikleyiciden çıkışa kadar
            # koru. Son istek de bitince blok birlikte serbest kalır.
            ilk = next((i for i,t in enumerate(grup) if hedef[t] == k.ana_plan), None)
            if ilk is not None:
                ilk = min(ilk, self.blok.get(r, ilk))
                for t in grup[ilk:]:
                    hedef[t] = k.ana_plan
            eski = self.blok.get(r, len(grup))
            yeni = len(grup) if ilk is None else ilk
            etkilenen = grup[min(eski, yeni):]
            # Blok geçişinde tek bir ışığın bile kilidi varsa kısmi emir verme.
            if any(self._kilitli(r, t, b, hedef[t]) for t in etkilenen):
                for t in etkilenen:
                    hedef[t] = self.plan.get((r,t), k.sabit_plan)
            else:
                self.blok[r] = yeni

        kaynak = max(x["son_olcum_wall_t"] for x in satir.values())
        sonuc = []
        for t in grup:
            key = r, t
            if hedef[t] == self.plan.get(key, k.sabit_plan) or self._kilitli(r,t,b,hedef[t]):
                continue
            self.plan[key], self.son[key] = hedef[t], b
            sonuc.append(dict(karar_id=f"{r}:{t}:{b}:{hedef[t]}", run_id=r, tls=t,
                               program=hedef[t], pencere_bitis=b, kaynak_wall_t=kaynak,
                               strateji=self.strateji))
        return sonuc

    def _kilitli(self, r, t, b, hedef):
        key = r, t
        return (key in self.son and self.plan[key] != hedef
                and b-self.son[key] < self.k.min_kontrol_suresi)
