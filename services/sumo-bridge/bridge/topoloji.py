"""
Topoloji: her ışık için "hangi şerit hangi kola (ana/yan) ait?" sorusunun cevabı.

Neden sokak adı kullanmıyoruz: "Travis Street" yazarsak kod sadece bu ağda çalışır.
İster, sistemin başka bir ağda da kullanılabilmesini istiyor. Bu yüzden kolu ışık programlarından çıkarıyoruz:

  1. Ana yol fazı: MAIN_PROGRAM'da süresi BASE_PROGRAM'a göre UZAYAN faz.
     (travis_yogun, Travis'in yeşilini uzatır; hangi fazın uzadığına bakmak yeterli.)
  2. Bir ışığın her bağlantısı (şerit → şerit) state dizisinde bir harfle temsil edilir.
     BASE_PROGRAM'da bağlantı hangi fazda yeşilse (G/g), o bağlantının şeridi o faza aittir.
  3. Ana yol fazında yeşil olan şeritler "ana", diğerleri "yan".

Sınır: iki yeşil fazlı (ana/yan) kavşaklar için tasarlandı. Bir şeridin bağlantıları farklı fazlarda
yeşilse (ör. korumalı sola dönüş) çoğunluk kazanır; bizim ağda böyle şerit yok (testte doğrulanıyor).
"""
from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class Kavsak:
    tls: str
    ana_faz: int
    seritler: dict  # şerit id → "ana" | "yan"


def _program(conn, tls, program_id):
    for p in conn.trafficlight.getAllProgramLogics(tls):
        if p.programID == program_id:
            return p
    var = [p.programID for p in conn.trafficlight.getAllProgramLogics(tls)]
    raise ValueError(f"{tls} ışığında {program_id!r} programı yok. Var olanlar: {var}")


def ana_fazi_bul(tls, base, main):
    uzayan = [
        i
        for i, (b, m) in enumerate(zip(base.phases, main.phases))
        if m.duration > b.duration and any(c in "Gg" for c in b.state)
    ]
    if len(base.phases) != len(main.phases) or len(uzayan) != 1:
        raise ValueError(
            f"{tls}: ana yol fazı bulunamadı. {main.programID!r} programı {base.programID!r} ile aynı faz "
            f"yapısında olmalı ve tam bir yeşil fazı uzatmalı (uzayan fazlar: {uzayan})"
        )
    return uzayan[0]


def kollari_cikar(conn, tls_ids, base_program, main_program):
    sonuc = {}
    for tls in tls_ids:
        base = _program(conn, tls, base_program)
        main = _program(conn, tls, main_program)
        ana = ana_fazi_bul(tls, base, main)

        # her şerit için: bağlantıları ana fazda kaç kez, diğer yeşil fazlarda kaç kez yeşil?
        sayim = {}
        for i, baglantilar in enumerate(conn.trafficlight.getControlledLinks(tls)):
            for gelen_serit, _cikan, _ic in baglantilar:
                yesil_fazlar = [f for f, faz in enumerate(base.phases) if faz.state[i] in "Gg"]
                c = sayim.setdefault(gelen_serit, Counter())
                for f in yesil_fazlar:
                    c["ana" if f == ana else "yan"] += 1
        seritler = {s: ("ana" if c["ana"] >= c["yan"] else "yan") for s, c in sayim.items() if c}
        sonuc[tls] = Kavsak(tls=tls, ana_faz=ana, seritler=seritler)
    return sonuc
