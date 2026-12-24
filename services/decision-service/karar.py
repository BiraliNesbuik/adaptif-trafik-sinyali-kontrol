class KararMekanizmasi:

    def __init__(
        self,
        sabit_plan,
        ana_plan,
        yan_plan,
        yuksek_esik,
        dusuk_esik,
        ardisik_pencere,
        min_kontrol_suresi,
        kayma
    ):
        self.sabit_plan = sabit_plan
        self.ana_plan = ana_plan
        self.yan_plan = yan_plan

        self.yuksek_esik = yuksek_esik
        self.dusuk_esik = dusuk_esik
        self.ardisik_pencere = ardisik_pencere
        self.min_kontrol_suresi = min_kontrol_suresi
        self.kayma = kayma

        self.durumlar = {}

    def seviye(self, doluluk):
        if doluluk > self.yuksek_esik:
            return "HIGH"

        if doluluk < self.dusuk_esik:
            return "LOW"

        return "MEDIUM"

    def degerlendir(self, run_id, tls, bitis, ana, yan):

        # Her simulasyon ve kavsak icin ayri durum tut
        anahtar = (run_id, tls)

        durum = self.durumlar.setdefault(anahtar, {
            "plan": self.sabit_plan,
            "ana_sayac": 0,
            "yan_sayac": 0,
            "son_pencere": None,
            "son_degisim": None
        })

        # Tekrar eden veya eski pencereleri atla
        onceki = durum["son_pencere"]

        if onceki is not None:
            if bitis <= onceki:
                return None

            # Ardisik olmayan pencerelerde sayaclari sifirla
            if bitis != onceki + self.kayma:
                durum["ana_sayac"] = 0
                durum["yan_sayac"] = 0

        durum["son_pencere"] = bitis

        # Yuksek yogunluk sayaclari
        if self.seviye(ana) == "HIGH":
            durum["ana_sayac"] += 1
        else:
            durum["ana_sayac"] = 0

        if self.seviye(yan) == "HIGH":
            durum["yan_sayac"] += 1
        else:
            durum["yan_sayac"] = 0

        # Minimum kontrol araligini kontrol et
        son_degisim = durum["son_degisim"]

        if son_degisim is not None:
            if bitis - son_degisim < self.min_kontrol_suresi:
                return None

        # Uygun plani belirle
        ana_yuksek = durum["ana_sayac"] >= self.ardisik_pencere
        yan_yuksek = durum["yan_sayac"] >= self.ardisik_pencere

        aday = self.sabit_plan

        if ana_yuksek and yan_yuksek:
            aday = self.ana_plan if ana >= yan else self.yan_plan
        elif ana_yuksek:
            aday = self.ana_plan
        elif yan_yuksek:
            aday = self.yan_plan

        mevcut = durum["plan"]
        hedef = mevcut

        if mevcut == self.sabit_plan:
            hedef = aday

        elif mevcut == self.ana_plan and self.seviye(ana) == "LOW":
            hedef = aday

        elif mevcut == self.yan_plan and self.seviye(yan) == "LOW":
            hedef = aday

        # Plan degismiyorsa yeni karar uretme
        if hedef == mevcut:
            return None

        durum["plan"] = hedef
        durum["son_degisim"] = bitis

        return hedef