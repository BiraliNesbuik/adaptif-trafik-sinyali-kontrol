"""
Yayıncı: ölçüm kayıtlarının gideceği yer.

Neden arayüz: döngü, kaydın nereye gittiğini bilmesin. Şimdi ekrana basıyoruz, 4. parçada Kafka'ya.
Döngünün kodu hiç değişmeden sadece yayıncı değişecek. Testlerde de kayıtları listeye toplarız.
"""
import json
import sys


class StdoutYayinci:
    """Her kaydı bir satır JSON olarak basar (JSON Lines). Kafka gelmeden akışı gözle görmek için."""

    def __init__(self, akis=None):
        self.akis = akis or sys.stdout

    def gonder(self, kayit):
        self.akis.write(json.dumps(kayit, ensure_ascii=False) + "\n")

    def kapat(self):
        self.akis.flush()


class ListeYayinci:
    """Testler için: kayıtları bellekte tutar."""

    def __init__(self):
        self.kayitlar = []

    def gonder(self, kayit):
        self.kayitlar.append(kayit)

    def kapat(self):
        pass
