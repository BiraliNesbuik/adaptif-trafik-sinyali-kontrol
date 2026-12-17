"""
Kontrol tarafı: karar servisinden gelen "şu ışığı şu plana geçir" kararlarını SUMO'ya uygular.

Bridge karar VERMEZ (analiz ve kontrol ayrı katmanlar, ister 4). Sadece:
  1. kararı doğrular (ışık ve plan var mı, sabit modda mıyız),
  2. GÜVENLİ ANI bekler,
  3. setProgram yapar ve ne olduğunu bir "kontrol" kaydıyla bildirir (gecikme ölçümü dahil).

Güvenli an nedir (bkz. tests/test_setprogram.py):
  SUMO setProgram'da DÖNGÜ İÇİNDEKİ KONUMU (c) korur, yeni programın c anındaki fazına geçer.
  Eski ve yeni program c anında farklı fazdaysa ışık sarı yanmadan yeşilden kırmızıya atlar.
  Bu yüzden: yeni programda c anındaki faz == şu an yanan faz ise güvenlidir.
  Programların faz dizileri (state'ler) aynı olduğu topoloji.py'de açılışta doğrulanır;
  aynı faz numarası = aynı ışıklar demektir.
  Bizim planlarda güvensiz pencere en fazla ~14 sn (yeşil sürelerin farkı + sarı).

Bekleyen karar varken aynı ışığa yeni karar gelirse eskisi iptal edilir: en güncel karar geçerlidir.
"""
from .topoloji import program_mantigi


def dongu_konumu(conn, tls, mantik):
    """Işığın şu an döngünün kaçıncı saniyesinde olduğu (0..döngü). mantik = ŞU AN AKTİF programın mantığı."""
    sureler = [f.duration for f in mantik.phases]
    faz = conn.trafficlight.getPhase(tls)
    kalan = conn.trafficlight.getNextSwitch(tls) - conn.simulation.getTime()
    return sum(sureler[:faz]) + sureler[faz] - kalan


def faz_at(mantik, c):
    """Programın döngünün c. saniyesinde hangi fazda olduğu, SUMO'nun yorumuyla.

    SUMO faz sınırındaki anı ÖNCEKİ fazın sonu sayar: faz i, (başlangıç, bitiş] aralığını kaplar
    (ölçüldü: tests/test_kontrol.py::test_faz_sinirinda_guvenli_sayilmaz). [başlangıç, bitiş) sanarsak
    sınır anında 'güvenli' deyip setProgram yaparız; SUMO 1 adımlık önceki faza (ör. sarıya) düşer
    ve yeşil yanan yön 1 sn kırmızı olup geri yeşile döner.
    """
    sureler = [f.duration for f in mantik.phases]
    dongu = sum(sureler)
    c = c % dongu
    if c == 0:
        return len(sureler) - 1  # döngünün başı = son fazın bitişi
    bas = 0
    for i, d in enumerate(sureler):
        if bas < c <= bas + d:
            return i
        bas += d
    return len(sureler) - 1


def guvenli_mi(conn, tls, mevcut, yeni):
    c = dongu_konumu(conn, tls, mevcut)
    faz = conn.trafficlight.getPhase(tls)
    # ikisi de: mevcut program c'de gerçekten bu fazda (faz sınırında değil) VE yeni program da aynı fazda
    return faz_at(mevcut, c) == faz and faz_at(yeni, c) == faz


class Kontrolcu:
    def __init__(self, conn, tls_ids, programlar, mod, meta):
        self.conn = conn
        self.mod = mod
        self.meta = meta
        self.mantik = {t: {p: program_mantigi(conn, t, p) for p in programlar} for t in tls_ids}
        self.gelen = []
        self.bekleyen = {}  # tls → (karar, bridge'e geldiği sim_t)

    def karar_al(self, karar):
        self.gelen.append(karar)

    def _kayit(self, karar, durum, sim_t, wall_t, **ek):
        kaynak, karar_t = karar.get("kaynak_wall_t"), karar.get("karar_wall_t")
        uygulandi = durum == "uygulandi"
        return {
            "tip": "kontrol",
            "durum": durum,  # uygulandi | iptal | zaten_aktif | gecersiz | yok_sayildi
            "tls": karar.get("tls"),
            "program": karar.get("program"),
            "onceki_program": ek.get("onceki_program"),
            "karar_id": karar.get("karar_id"),
            "sim_t": float(sim_t),
            "guvenli_bekleme_sim": ek.get("guvenli_bekleme_sim"),
            "kaynak_wall_t": kaynak,
            "karar_wall_t": karar_t,
            "uygulama_wall_t": float(wall_t) if uygulandi else None,
            # uçtan uca gecikme: ölçümün SUMO'dan çıktığı an → kararın SUMO'da uygulandığı an
            "gecikme_sn": (wall_t - kaynak) if uygulandi and kaynak is not None else None,
            # bunun ne kadarı Kafka + Spark + karar servisi (gerisi güvenli an beklemesi ve taşıma)
            "karar_gecikme_sn": (karar_t - kaynak) if kaynak is not None and karar_t is not None else None,
            "hata": ek.get("hata"),
            **self.meta,
        }

    def adim(self, sim_t, wall_t):
        kayitlar = []

        # 1) yeni gelen kararları doğrula ve beklemeye al
        for karar in self.gelen:
            tls, hedef = karar.get("tls"), karar.get("program")
            if tls not in self.mantik or hedef not in self.mantik[tls]:
                kayitlar.append(self._kayit(karar, "gecersiz", sim_t, wall_t, hata="bilinmeyen ışık veya plan"))
            elif self.mod == "fixed":
                # sabit zamanlı deneyde karar hesaplanır ama uygulanmaz; "ne yapardı" diye kaydedilir
                kayitlar.append(self._kayit(karar, "yok_sayildi", sim_t, wall_t))
            else:
                if tls in self.bekleyen:
                    kayitlar.append(self._kayit(self.bekleyen[tls][0], "iptal", sim_t, wall_t))
                self.bekleyen[tls] = (karar, sim_t)
        self.gelen = []

        # 2) bekleyenleri güvenli anda uygula
        for tls in list(self.bekleyen):
            karar, gelis = self.bekleyen[tls]
            hedef = karar["program"]
            aktif = self.conn.trafficlight.getProgram(tls)
            if aktif == hedef:
                kayitlar.append(self._kayit(karar, "zaten_aktif", sim_t, wall_t))
                del self.bekleyen[tls]
                continue
            mevcut = self.mantik[tls].get(aktif) or program_mantigi(self.conn, tls, aktif)
            if guvenli_mi(self.conn, tls, mevcut, self.mantik[tls][hedef]):
                self.conn.trafficlight.setProgram(tls, hedef)
                kayitlar.append(
                    self._kayit(karar, "uygulandi", sim_t, wall_t, onceki_program=aktif, guvenli_bekleme_sim=float(sim_t - gelis))
                )
                del self.bekleyen[tls]
        return kayitlar
