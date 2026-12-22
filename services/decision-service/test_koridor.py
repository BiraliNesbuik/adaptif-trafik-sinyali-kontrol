import unittest
from koridor import Akis, KararMekanizmasi


class TestKoridor(unittest.TestCase):
    def setUp(self):
        self.ids = ('Z', 'B', 'A')
        self.k = KararMekanizmasi('s', 'ana', 'yan', .24, .12, 3, 180, 10)
        self.a = Akis(self.k, self.ids, 90)

    def veri(self, t, ana='', yan='', r='x'):
        return [dict(run_id=r, tls=i, kol=kol, bitis=t, son_olcum_wall_t=t,
                     ort_doluluk=.3 if i in sec else .05)
                for i in reversed(self.ids) for kol, sec in [('yan', yan), ('ana', ana)]]

    def gonder(self, satir):
        return [(k['tls'],k['program']) for v in satir for k in self.a.al(v)]

    def uc(self, ana='', yan=''):
        return self.gonder([v for t in (90,100,110) for v in self.veri(t,ana,yan)])

    def test_webster(self):
        self.assertEqual(self.uc('B'), [('B','ana'),('A','ana')])

    def test_gray(self):
        self.assertEqual(self.uc('A'), [('A','ana')])

    def test_yan(self):
        self.assertEqual(self.uc('', 'B'), [('B','yan')])

    def test_local(self):
        self.a = Akis(self.k,self.ids,90,'local')
        self.assertEqual(self.uc('B'), [('B','ana')])

    def test_eksik_tekrar_sira(self):
        son = self.veri(110,'Z')
        self.assertFalse(self.gonder(self.veri(100,'Z')*2 + son[:-1] + self.veri(90,'Z')))
        self.assertEqual(len(self.gonder(son)),3)
        self.assertFalse(self.gonder(son))

    def test_run_izolasyonu(self):
        self.assertFalse(self.gonder(self.veri(90,'Z') + self.veri(100,'Z',r='y') + self.veri(110,'Z')))

    def test_min_sure_ve_birlikte_donus(self):
        self.assertEqual(len(self.uc('Z')),3)
        for t in range(120,290,10):
            self.assertFalse(self.gonder(self.veri(t)))
        self.assertEqual(self.gonder(self.veri(290)),[(i,'s') for i in self.ids])

    def test_yan_kilidi(self):
        self.uc('', 'A')
        for t in range(120,290,10):
            self.assertFalse(self.gonder(self.veri(t,'B')))
        self.assertEqual(self.gonder(self.veri(290,'B')), [('B','ana'),('A','ana')])

    def test_bosluk_sayaci_sifirlar(self):
        self.a = Akis(self.k,self.ids,90,gec=2)
        for t in [90,100,120,130]:
            self.assertFalse(self.gonder(self.veri(t,'A')))
        self.assertEqual(self.gonder(self.veri(140,'A')), [('A','ana')])

    def test_hatalı_sira(self):
        with self.assertRaises(ValueError):
            Akis(self.k,('A','A'),90)
