import unittest
from karar import KararMekanizmasi


class TestKarar(unittest.TestCase):

    def setUp(self):
        self.mekanizma = KararMekanizmasi(
            sabit_plan="sabit",
            ana_plan="travis_yogun",
            yan_plan="yan_yogun",
            yuksek_esik=0.24,
            dusuk_esik=0.12,
            ardisik_pencere=3,
            min_kontrol_suresi=180,
            kayma=10
        )

    def adim(self, bitis, ana, yan):
        return self.mekanizma.degerlendir(
            "test", "152658372", bitis, ana, yan
        )

    def test_normal_trafik(self):
        for bitis in [90, 100, 110]:
            self.assertIsNone(
                self.adim(bitis, 0.05, 0.08)
            )

    def test_ana_yogunluk(self):
        self.assertIsNone(self.adim(90, 0.26, 0.05))
        self.assertIsNone(self.adim(100, 0.28, 0.05))
        self.assertEqual(
            self.adim(110, 0.30, 0.05),
            "travis_yogun"
        )

    def test_yan_yogunluk(self):
        self.assertIsNone(self.adim(90, 0.05, 0.26))
        self.assertIsNone(self.adim(100, 0.05, 0.28))
        self.assertEqual(
            self.adim(110, 0.05, 0.30),
            "yan_yogun"
        )

    def test_gecici_yogunluk(self):
        self.assertIsNone(self.adim(90, 0.30, 0.05))
        self.assertIsNone(self.adim(100, 0.15, 0.05))
        self.assertIsNone(self.adim(110, 0.30, 0.05))

    def test_sabit_plana_donus(self):
        self.adim(90, 0.26, 0.05)
        self.adim(100, 0.28, 0.05)
        self.adim(110, 0.30, 0.05)

        # Yogunluk dustu ama 180 saniye gecmedi
        self.assertIsNone(self.adim(120, 0.05, 0.05))

        # Sure doldu ancak yogunluk hala MEDIUM
        self.assertIsNone(self.adim(290, 0.16, 0.05))

        # Sure doldu ve yogunluk LOW
        self.assertEqual(
            self.adim(300, 0.05, 0.05),
            "sabit"
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)