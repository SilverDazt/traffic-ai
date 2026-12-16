"""Pengendali lampu: logika fuzzy Mamdani, proporsional, dan fixed-time."""
from konfigurasi import NAMA_ARAH, status_dari


# ---- fungsi keanggotaan ----
def _turun(x, a, b):
    return 1.0 if x <= a else 0.0 if x >= b else (b - x) / (b - a)


def _naik(x, a, b):
    return 0.0 if x <= a else 1.0 if x >= b else (x - a) / (b - a)


def _segitiga(x, a, b, c):
    kiri = (x - a) / (b - a) if b > a else 1.0
    kanan = (c - x) / (c - b) if c > b else 1.0
    return max(0.0, min(kiri, kanan))


class PengendaliFuzzy:
    """Inferensi fuzzy Mamdani untuk durasi hijau.

    Input : kepadatan arah HIJAU dan arah MERAH (SMP): rendah / sedang / tinggi,
            dengan batas ambang padat (P) dan ambang macet (M).
    Output: durasi hijau pendek / sedang / panjang, puncak di hijau min / tengah /
            hijau max. Semesta output diperlebar setengah rentang di kedua sisi
            agar centroid bisa mencapai batas, lalu hasil dipotong ke [min, max].
    Inferensi: AND = min, agregasi = max, defuzzifikasi = centroid.
    """
    ATURAN = [   # (kepadatan hijau, kepadatan merah) -> durasi hijau
        ("rendah", "rendah", "pendek"),
        ("rendah", "sedang", "pendek"),
        ("rendah", "tinggi", "pendek"),
        ("sedang", "rendah", "panjang"),
        ("sedang", "sedang", "sedang"),
        ("sedang", "tinggi", "pendek"),
        ("tinggi", "rendah", "panjang"),
        ("tinggi", "sedang", "panjang"),
        ("tinggi", "tinggi", "sedang"),
    ]

    def __init__(self, p):
        self.p = p

    def kepadatan(self, x):
        P, M = self.p["ambang_padat"], self.p["ambang_macet"]
        return {"rendah": _turun(x, 0.5 * P, P),
                "sedang": _segitiga(x, 0.5 * P, P, M),
                "tinggi": _naik(x, P, M)}

    def durasi(self, y):
        lo, hi = self.p["hmin"], self.p["hmax"]
        mid, w = (lo + hi) / 2, (hi - lo) / 2
        return {"pendek": _segitiga(y, lo - w, lo, mid),
                "sedang": _segitiga(y, lo, mid, hi),
                "panjang": _segitiga(y, mid, hi, hi + w)}

    N_TITIK = 201                    # titik sampel untuk centroid numerik

    def rinci(self, k_hijau, k_merah):
        """Semua langkah perhitungan (dipakai juga untuk penjelasan di jendela Info)."""
        mg, mr = self.kepadatan(k_hijau), self.kepadatan(k_merah)
        aturan = [(g, r, o, mg[g], mr[r], min(mg[g], mr[r]))        # AND = min
                  for g, r, o in self.ATURAN]
        kuat = {o: max((a[5] for a in aturan if a[2] == o), default=0.0)   # agregasi = max
                for o in ("pendek", "sedang", "panjang")}
        lo, hi = self.p["hmin"], self.p["hmax"]
        lebar = (hi - lo) / 2
        y0, y1 = lo - lebar, hi + lebar          # semesta output diperlebar
        atas = bawah = 0.0
        if any(w > 0 for w in kuat.values()):
            for k in range(self.N_TITIK):                            # centroid numerik
                y = y0 + (y1 - y0) * k / (self.N_TITIK - 1)
                mu = max(min(w, self.durasi(y)[o]) for o, w in kuat.items() if w > 0)
                atas += y * mu
                bawah += mu
        mentah = atas / bawah if bawah > 0 else (lo + hi) / 2
        return {"mu_hijau": mg, "mu_merah": mr, "aturan": aturan, "kuat": kuat,
                "semesta": (y0, y1), "atas": atas, "bawah": bawah, "mentah": mentah,
                "hasil": min(hi, max(lo, mentah))}

    def hitung(self, k_hijau, k_merah):
        """-> (durasi hijau detik, [(hijau, merah, keluaran, kekuatan)] terkuat dulu)."""
        r = self.rinci(k_hijau, k_merah)
        aktif = [(g, m, o, w) for g, m, o, _, _, w in r["aturan"] if w > 0]
        return r["hasil"], sorted(aktif, key=lambda a: -a[3])


def hijau_proporsional(total, k_hijau, k_merah):
    """Bagian `total` yang sebanding kepadatan arah hijau (belum dibatasi)."""
    s = k_hijau + k_merah
    return total / 2 if s <= 0 else total * k_hijau / s


class Pengendali:
    """Urutan fase: A hijau -> A kuning -> B hijau -> B kuning -> ...

    Fuzzy / Proporsional: durasi hijau direncanakan saat lampu berganti dari
    kepadatan TERBARU, lalu dievaluasi ulang tiap `evaluasi` detik (bisa dipotong
    atau diperpanjang, tetap dalam [hijau min, hijau max]).
    Fixed-time: tiap arah hijau (siklus - 2 x kuning) / 2 detik.
    """

    def __init__(self, p, dens_fn):
        self.p = p
        self.dens_fn = dens_fn           # () -> [kepadatan A, kepadatan B]
        self.fuzzy = PengendaliFuzzy(p)
        self.aturan_aktif = []
        self.t = 0.0
        self.siklus = 0
        self.nomor_fase = 0
        self.pesan = []                  # (baris CSV atau None, teks log)
        self._mulai_hijau(0)

    def _rencana(self, i):
        p = self.p
        total = p["siklus"] - 2 * p["kuning"]
        d = self.dens_fn()
        if p["mode"] == "Fixed-time":
            return total / 2, d
        if p["mode"] == "Fuzzy":
            g, self.aturan_aktif = self.fuzzy.hitung(d[i], d[1 - i])
            return g, d
        return min(p["hmax"], max(p["hmin"], hijau_proporsional(total, d[i], d[1 - i]))), d

    def _mulai_hijau(self, i):
        if i == 0:
            self.siklus += 1
        self.nomor_fase += 1
        self.fase, self.kuning = i, False
        self.target, d = self._rencana(i)
        self.sisa = self.rencana_awal = self.target
        self.t_hijau = self.t_eval = 0.0
        self.t_mulai, self.d_awal, self.n_ubah = self.t, d, 0
        p = self.p
        teks = (f"[{self.t:6.1f}s] {NAMA_ARAH[i]} HIJAU, rencana {self.target:.0f}s | "
                f"kepadatan A {d[0]:.1f} SMP ({status_dari(d[0], p)}), "
                f"B {d[1]:.1f} SMP ({status_dari(d[1], p)})")
        if p["mode"] == "Fuzzy" and self.aturan_aktif:
            teks += "\n           fuzzy: " + "; ".join(
                f"hijau {g} & merah {r} -> {o} ({w:.2f})" for g, r, o, w in self.aturan_aktif[:3])
        self.pesan.append((None, teks))

    def _evaluasi(self):
        baru, d = self._rencana(self.fase)
        baru = max(baru, self.t_hijau)          # tidak bisa kurang dari yang sudah berjalan
        if abs(baru - self.target) < 1.0:       # abaikan perubahan kecil (anti goyang)
            return
        lama, self.target = self.target, baru
        self.sisa = self.target - self.t_hijau
        self.n_ubah += 1
        arah = "diperpanjang" if baru > lama else "dipotong"
        self.pesan.append((None,
            f"[{self.t:6.1f}s]   hijau {NAMA_ARAH[self.fase]} {arah}: {lama:.0f}s -> {baru:.0f}s "
            f"(kepadatan A {d[0]:.1f}, B {d[1]:.1f})"))

    def _akhiri_hijau(self):
        p, d, i = self.p, self.dens_fn(), self.fase
        baris = [self.nomor_fase, self.siklus, NAMA_ARAH[i], p["mode"],
                 round(self.t_mulai, 1), round(self.rencana_awal, 1), round(self.t_hijau, 1),
                 self.n_ubah, round(self.d_awal[0], 1), round(self.d_awal[1], 1),
                 round(d[0], 1), round(d[1], 1), status_dari(d[0], p), status_dari(d[1], p)]
        self.pesan.append((baris, f"[{self.t:6.1f}s] {NAMA_ARAH[i]} selesai hijau setelah "
                                  f"{self.t_hijau:.0f}s (rencana awal {self.rencana_awal:.0f}s)"))

    def tick(self, dt):
        self.t += dt
        self.sisa -= dt
        if not self.kuning:
            self.t_hijau += dt
            self.t_eval += dt
            if (self.p["mode"] != "Fixed-time" and self.t_hijau >= self.p["hmin"]
                    and self.t_eval >= self.p["evaluasi"]):
                self.t_eval = 0.0
                self._evaluasi()
        while self.sisa <= 1e-9:
            lebih = -self.sisa
            if not self.kuning:
                self._akhiri_hijau()
                self.kuning, self.sisa = True, self.p["kuning"] - lebih
            else:
                self._mulai_hijau(1 - self.fase)
                self.sisa -= lebih

    def lampu(self, i):
        if i != self.fase:
            return "merah"
        return "kuning" if self.kuning else "hijau"

    def hitung_mundur(self, i):
        """Sisa waktu lampu; untuk arah merah ini perkiraan (bisa berubah)."""
        if i == self.fase:
            return max(0.0, self.sisa)
        return max(0.0, self.sisa + (0.0 if self.kuning else self.p["kuning"]))


CSV_KOLOM_FASE = ["fase_ke", "siklus", "arah_hijau", "mode", "mulai_detik",
                  "hijau_rencana_awal", "hijau_aktual", "jumlah_penyesuaian",
                  "rata2_A_awal", "rata2_B_awal", "rata2_A_akhir", "rata2_B_akhir",
                  "status_A_akhir", "status_B_akhir"]
