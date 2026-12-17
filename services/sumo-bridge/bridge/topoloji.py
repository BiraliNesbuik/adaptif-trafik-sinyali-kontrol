"""
Topoloji: her ışık için "hangi şerit hangi kola (ana/yan) ait?" sorusunun cevabı.

Neden sokak adı kullanmıyoruz: "Travis Street" yazarsak kod sadece bu ağda çalışır.
İster, sistemin başka bir ağda da kullanılabilmesini istiyor. Bu yüzden kolu ışık programlarından çıkarıyoruz:

  1. Ana yol fazı: MAIN_PROGRAM'da süresi BASE_PROGRAM'a göre UZAYAN faz.
     (travis_yogun, Travis'in yeşilini uzatır; hangi fazın uzadığına bakmak yeterli.)
  2. Bir ışığın her bağlantısı (şerit → şerit) state dizisinde bir harfle temsil edilir.
     BASE_PROGRAM'da bağlantı hangi fazda yeşilse (G/g), o bağlantının şeridi o faza aittir.
  3. Ana yol fazında yeşil olan şeritler "ana", diğerleri "yan".

İki kola birden ait şerit (karışık): Başka ağlarda bir şeridin bağlantıları farklı fazlarda yeşil olabilir
(ör. ortak düz + korumalı sola dönüş şeridi). O zaman:
  - çoğunluk belliyse şerit çoğunluğun koluna yazılır,
  - berabereyse HİÇBİR kola yazılmaz (yanlış kola yazıp o kolun kararını bozmaktansa ölçmemek daha iyi),
  - her iki durumda da Kavsak.karisik'te listelenir ve bridge açılışta uyarır. Bizim ağda böyle şerit yok.
"""
from collections import Counter
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Kavsak:
    tls: str
    ana_faz: int
    seritler: dict  # şerit id → "ana" | "yan"
    karisik: set = field(default_factory=set)  # iki kola birden bağlantısı olan şeritler


def program_mantigi(conn, tls, program_id):
    for p in conn.trafficlight.getAllProgramLogics(tls):
        if p.programID == program_id:
            return p
    var = [p.programID for p in conn.trafficlight.getAllProgramLogics(tls)]
    raise ValueError(f"{tls} ışığında {program_id!r} programı yok. Var olanlar: {var}")


_program = program_mantigi


def _ayni_yapida_mi(tls, base, diger):
    """Planlar arası güvenli geçişin ön koşulu: aynı faz sayısı VE aynı ışık dizisi (sadece süreler farklı).
    Kontrol tarafı 'iki program aynı faz numarasında = aynı ışıklar yanıyor' varsayımına dayanır."""
    if len(base.phases) != len(diger.phases):
        raise ValueError(
            f"{tls}: {diger.programID!r} {len(diger.phases)} fazlı, {base.programID!r} {len(base.phases)} fazlı. "
            "Programlar aynı faz yapısında olmalı."
        )
    farkli = [i for i, (b, d) in enumerate(zip(base.phases, diger.phases)) if b.state != d.state]
    if farkli:
        raise ValueError(
            f"{tls}: {diger.programID!r} ile {base.programID!r} aynı ışık dizisinde değil (farklı fazlar: {farkli}). "
            "Planlar sadece faz SÜRELERİNDE farklı olabilir; yoksa plan geçişinde sarı atlanabilir."
        )


def ana_fazi_bul(tls, base, main):
    _ayni_yapida_mi(tls, base, main)
    uzayan = [
        i
        for i, (b, m) in enumerate(zip(base.phases, main.phases))
        if m.duration > b.duration and any(c in "Gg" for c in b.state)
    ]
    if len(uzayan) != 1:
        raise ValueError(
            f"{tls}: ana yol fazı bulunamadı. {main.programID!r} programı {base.programID!r} ile aynı faz "
            f"yapısında olmalı ve tam bir yeşil fazı uzatmalı (uzayan fazlar: {uzayan})"
        )
    return uzayan[0]


def kollari_cikar(conn, tls_ids, base_program, main_program, side_program=None):
    sonuc = {}
    for tls in tls_ids:
        base = _program(conn, tls, base_program)
        main = _program(conn, tls, main_program)
        if side_program is not None:
            # yan plan şimdi kullanılmasa da açılışta doğrulanır: yazım hatası koşunun ortasında patlamasın
            _ayni_yapida_mi(tls, base, _program(conn, tls, side_program))
        ana = ana_fazi_bul(tls, base, main)

        # her şerit için: bağlantıları ana fazda kaç kez, diğer yeşil fazlarda kaç kez yeşil?
        sayim = {}
        for i, baglantilar in enumerate(conn.trafficlight.getControlledLinks(tls)):
            for gelen_serit, _cikan, _ic in baglantilar:
                yesil_fazlar = [f for f, faz in enumerate(base.phases) if faz.state[i] in "Gg"]
                c = sayim.setdefault(gelen_serit, Counter())
                for f in yesil_fazlar:
                    c["ana" if f == ana else "yan"] += 1

        seritler, karisik = {}, set()
        for s, c in sayim.items():
            if not c:
                continue  # hiçbir fazda yeşil yanmayan şerit (ör. hep kırmızı) ölçülmez
            if c["ana"] and c["yan"]:
                karisik.add(s)
            if c["ana"] != c["yan"]:
                seritler[s] = "ana" if c["ana"] > c["yan"] else "yan"
        sonuc[tls] = Kavsak(tls=tls, ana_faz=ana, seritler=seritler, karisik=karisik)
    return sonuc
