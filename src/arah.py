"""Satu arah persimpangan: pemutar video/kamera + thread deteksi + kepadatan."""
import math
import threading
import time
from collections import deque

import cv2
import numpy as np

from konfigurasi import EMP, JENIS, TUNDA_AWAL, TUNDA_MAKS, TUNDA_MIN
from sumber import SumberLive, adalah_live, nama_sumber


class PelacakTampil:
    """Pelacak ringan KHUSUS TAMPILAN (tidak memengaruhi hitungan kepadatan).

    Tiap kendaraan punya jejak (riwayat posisi + kecepatan). Deteksi baru dicocokkan
    dengan posisi prediksi tiap jejak. Karena tampilan ditunda, posisi kotak pada
    frame yang tampil bisa diinterpolasi dari deteksi sebelum dan sesudahnya.
    """
    HILANG_MAKS = 2          # jejak dihapus setelah sekian deteksi tak terlihat
    AMBANG = 0.8             # jarak pusat (prediksi vs deteksi) / ukuran kotak
    AMBANG_BARU = 1.6        # untuk jejak yang belum punya kecepatan

    def __init__(self, horizon):
        self.horizon = horizon
        self.jejak = {}      # id -> {"obs": [(t, kotak, label, dalam)], "v": (vx, vy), "hilang": n}
        self.waktu_det = deque()
        self._id = 0

    @staticmethod
    def _pusat(b):
        return (b[0] + b[2]) / 2, (b[1] + b[3]) / 2

    def _prediksi(self, j, t):
        t0, b = j["obs"][-1][:2]
        dx, dy = j["v"][0] * (t - t0), j["v"][1] * (t - t0)
        return b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy

    def tambah(self, t, kotak):
        self.waktu_det.append(t)
        aktif = list(self.jejak)
        calon = []
        for k in aktif:
            j = self.jejak[k]
            pb = self._prediksi(j, t)
            pc = self._pusat(pb)
            for n, d in enumerate(kotak):
                dc = self._pusat(d)
                ukuran = max(pb[2] - pb[0], pb[3] - pb[1], d[2] - d[0], d[3] - d[1], 1.0)
                jarak = math.hypot(pc[0] - dc[0], pc[1] - dc[1]) / ukuran
                if j["obs"][-1][2] != d[4]:
                    jarak += 0.3                 # kelas bisa berkedip (mobil/truk)
                if jarak < (self.AMBANG if len(j["obs"]) > 1 else self.AMBANG_BARU):
                    calon.append((jarak, k, n))
        pakai_j, pakai_d = set(), set()
        for _, k, n in sorted(calon):            # pasangan terdekat lebih dulu
            if k in pakai_j or n in pakai_d:
                continue
            pakai_j.add(k)
            pakai_d.add(n)
            j, d = self.jejak[k], kotak[n]
            t0, b0 = j["obs"][-1][:2]
            if t > t0:
                c0, c1 = self._pusat(b0), self._pusat(d)
                v = ((c1[0] - c0[0]) / (t - t0), (c1[1] - c0[1]) / (t - t0))
                j["v"] = (0.6 * v[0] + 0.4 * j["v"][0], 0.6 * v[1] + 0.4 * j["v"][1])
            j["obs"].append((t, tuple(d[:4]), d[4], d[5]))
            j["hilang"] = 0
        for k in aktif:
            if k not in pakai_j:
                self.jejak[k]["hilang"] += 1
        for n, d in enumerate(kotak):
            if n not in pakai_d:
                self._id += 1
                self.jejak[self._id] = {"obs": [(t, tuple(d[:4]), d[4], d[5])],
                                        "v": (0.0, 0.0), "hilang": 0}
        while self.waktu_det and t - self.waktu_det[0] > self.horizon:
            self.waktu_det.popleft()
        for k in list(self.jejak):
            j = self.jejak[k]
            j["obs"] = [o for o in j["obs"] if t - o[0] <= self.horizon]
            if not j["obs"] or (j["hilang"] > self.HILANG_MAKS and t - j["obs"][-1][0] > 1.0):
                del self.jejak[k]

    def kotak_pada(self, tf):
        """Kotak semua kendaraan pada waktu tf -> ([(x1, y1, x2, y2, label, dalam)],
        apakah sudah ada deteksi sesudah tf)."""
        if not self.waktu_det:
            return [], False
        ada_sesudah = self.waktu_det[-1] > tf
        w = list(self.waktu_det)
        sel = sorted(b - a for a, b in zip(w, w[1:]))
        selang = sel[len(sel) // 2] if sel else 0.3      # median selang antar deteksi
        hasil = []
        for j in self.jejak.values():
            o1 = o2 = None
            for o in j["obs"]:
                if o[0] <= tf + 1e-9:
                    o1 = o
                else:
                    o2 = o
                    break
            if o1 and o2:                                  # interpolasi
                if o2[0] - o1[0] > 3.5 * selang:
                    continue
                f = (tf - o1[0]) / (o2[0] - o1[0])
                b = tuple(o1[1][k] + (o2[1][k] - o1[1][k]) * f for k in range(4))
                o = o1 if f < 0.5 else o2
                hasil.append(b + (o[2], o[3]))
            elif o1:                                       # ekstrapolasi gerak
                umur = tf - o1[0]
                if (ada_sesudah and umur > 0.5 * selang) or umur > 2.0 * selang:
                    continue                               # kendaraan sudah hilang
                dx, dy = j["v"][0] * umur, j["v"][1] * umur
                b = o1[1]
                hasil.append((b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy, o1[2], o1[3]))
            elif o2 and o2[0] - tf <= 0.5 * selang:        # kendaraan baru muncul
                hasil.append(tuple(o2[1]) + (o2[2], o2[3]))
        return hasil, ada_sesudah


class Arah:
    """Pemutar video/kamera untuk satu arah + thread deteksi terpisah.

    - Thread deteksi selalu memproses frame TERBARU, jadi YOLO yang lambat tidak
      membuat video patah-patah.
    - Tampilan ditunda sedikit (adaptif) supaya kotak bisa diinterpolasi.
    - Hanya area sekitar zona yang dikirim ke YOLO (kendaraan tampak lebih besar),
      lalu kendaraan dihitung bila titik tengah-bawah kotaknya di dalam zona.
    """

    def __init__(self, src, detektor, p, ukuran, zona=None):
        self.live = adalah_live(src)
        self.nama = nama_sumber(src)
        self.alasan = None               # sebab berhenti (mis. kamera terputus)
        self.cap = self.sumber = None
        if self.live:                    # kamera: frame terbaru tiap langkah simulasi
            self.sumber = SumberLive.buka(src)
            self.fps = 30.0
            fr, self._seq, _ = self.sumber.ambil()
        else:
            self.cap = cv2.VideoCapture(src)
            if not self.cap.isOpened():
                raise RuntimeError(f"Video tidak bisa dibuka: {src}")
            self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 30
            ok, fr = self.cap.read()
            if not ok:
                self.cap.release()
                raise RuntimeError(f"Video kosong: {src}")
        self.det, self.p = detektor, p
        self.waktu = 0.0                 # jam video arah ini (terus naik walau diulang)
        self.count, self.smp = 0, 0.0    # deteksi terakhir (di dalam zona)
        self.win = deque()               # (waktu, SMP, jumlah per jenis) dalam jendela
        self.riwayat = deque()           # waktu deteksi (untuk mengatur tunda)
        self.frames = deque()            # (waktu, frame kecil) untuk tampilan tertunda
        self.pelacak = PelacakTampil(TUNDA_MAKS + 2.0)
        self.dur_det = []
        self.kunci = threading.Lock()
        self.ada_baru = threading.Event()
        self.henti = False
        self._antre = None               # (frame, waktu) menunggu dideteksi
        self.tunda = TUNDA_AWAL
        self._lag = deque()
        self.n_tampil = self.n_interp = 0

        h, w = fr.shape[:2]
        self.ukuran_asli = (w, h)
        self.skala = min(ukuran[0] / w, ukuran[1] / h)
        self.ukuran_kecil = (max(1, int(w * self.skala)), max(1, int(h * self.skala)))
        if zona and len(zona) >= 3:
            self.poli = np.array(zona, dtype=np.float32)
            (x0, y0), (x1, y1) = self.poli.min(axis=0), self.poli.max(axis=0)
            m = 0.05 * max(x1 - x0, y1 - y0)
            self.potong = (int(max(0, x0 - m)), int(max(0, y0 - m)),
                           int(min(w, x1 + m)), int(min(h, y1 + m)))
            self.poli_kecil = (self.poli * self.skala).astype(np.int32)
        else:
            self.poli = self.poli_kecil = None
            self.potong = (0, 0, w, h)
        self._simpan_frame(fr)
        self._deteksi(fr, 0.0)           # deteksi awal (sinkron)
        self.thread = threading.Thread(target=self._loop_deteksi, daemon=True)
        self.thread.start()

    # ---- deteksi ----
    def _deteksi(self, frame, waktu):
        mulai = time.perf_counter()
        x0, y0, x1, y1 = self.potong
        kotak = []
        for a, b, c, d, lab in self.det(frame[y0:y1, x0:x1]):
            a, b, c, d = a + x0, b + y0, c + x0, d + y0
            dalam = (self.poli is None or        # titik tengah-bawah = posisi di jalan
                     cv2.pointPolygonTest(self.poli, ((a + c) / 2, d), False) >= 0)
            kotak.append((a, b, c, d, lab, dalam))
        di_zona = [k for k in kotak if k[5]]
        smp = sum(EMP[k[4]] for k in di_zona)
        with self.kunci:
            self.dur_det.append(time.perf_counter() - mulai)
            self.count, self.smp = len(di_zona), smp
            self.win.append((waktu, smp, tuple(sum(k[4] == j for k in di_zona)
                                                for j in JENIS)))
            self.riwayat.append(waktu)
            while self.riwayat and waktu - self.riwayat[0] > TUNDA_MAKS + 2.0:
                self.riwayat.popleft()
            self.pelacak.tambah(waktu, kotak)
            self._pangkas()

    def _loop_deteksi(self):
        while not self.henti:
            self.ada_baru.wait()
            self.ada_baru.clear()
            with self.kunci:
                item, self._antre = self._antre, None
            if item is None or self.henti:
                continue
            try:
                self._deteksi(*item)
            except Exception as e:       # satu frame gagal tidak mematikan thread
                print("Deteksi gagal:", e)

    def _pangkas(self):
        while self.win and self.waktu - self.win[0][0] > self.p["jendela"]:
            self.win.popleft()

    def rata2(self):
        """Kepadatan = rata-rata SMP di zona selama jendela waktu terakhir."""
        with self.kunci:
            self._pangkas()
            return sum(w[1] for w in self.win) / len(self.win) if self.win else 0.0

    def komposisi(self):
        """Rata-rata jumlah kendaraan per jenis (urutan JENIS) dalam jendela."""
        with self.kunci:
            n = max(len(self.win), 1)
            return tuple(sum(w[2][k] for w in self.win) / n for k in range(len(JENIS)))

    def jumlah(self):
        with self.kunci:
            return self.count, self.smp

    # ---- tampilan ----
    def _simpan_frame(self, fr):
        kecil = cv2.resize(fr, self.ukuran_kecil, interpolation=cv2.INTER_AREA)
        with self.kunci:
            self.frames.append((self.waktu, kecil))
            while self.frames and self.waktu - self.frames[0][0] > TUNDA_MAKS + 0.5:
                self.frames.popleft()

    def _atur_tunda(self):
        """Tunda = selisih terbesar (2 s terakhir) antara frame terbaru dan deteksi
        terbaru, plus cadangan; berubah perlahan agar video tidak tersentak."""
        self._lag.append((self.waktu, self.waktu - self.riwayat[-1]))
        while self._lag and self.waktu - self._lag[0][0] > 2.0:
            self._lag.popleft()
        target = min(TUNDA_MAKS, max(TUNDA_MIN, max(l for _, l in self._lag) + 0.12))
        self.tunda += max(-0.004, min(0.02, target - self.tunda))

    def tampil(self):
        """(frame tertunda yang sudah diperkecil, kotak untuk frame itu)."""
        with self.kunci:
            self._atur_tunda()
            target = self.waktu - self.tunda
            tf, img = self.frames[0]
            for w, fr in self.frames:
                if w > target + 1e-9:
                    break
                tf, img = w, fr
            kotak, terinterpolasi = self.pelacak.kotak_pada(tf)
        self.n_tampil += 1
        self.n_interp += terinterpolasi
        s = self.skala
        return img, [(k[0] * s, k[1] * s, k[2] * s, k[3] * s) + tuple(k[4:]) for k in kotak]

    # ---- maju satu frame ----
    def _baca_frame(self):
        """(frame, perlu dideteksi?) atau None bila sumber habis/terputus."""
        if self.live:
            if self.sumber.putus():
                self.alasan = f"{self.nama} terputus (tidak ada gambar baru)."
                return None
            fr, seq, _ = self.sumber.ambil()
            baru, self._seq = seq != self._seq, seq
            if fr.shape[1::-1] != self.ukuran_asli:     # resolusi kamera berubah
                fr = cv2.resize(fr, self.ukuran_asli)
            return fr, baru
        ok, fr = self.cap.read()
        if not ok and self.p["ulang"]:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, fr = self.cap.read()
        return (fr, True) if ok else None

    def maju(self):
        baca = self._baca_frame()
        if baca is None:
            return False
        fr, baru = baca
        self.waktu += 1.0 / self.fps
        self._simpan_frame(fr)
        if baru:                         # frame kamera yang sama tidak dideteksi ulang
            with self.kunci:
                self._antre = (fr, self.waktu)
            self.ada_baru.set()
        return True

    def tutup(self):
        self.henti = True
        self.ada_baru.set()
        self.thread.join(timeout=3)
        if hasattr(self.det, "tutup"):
            self.det.tutup()
        if self.live:
            self.sumber.lepas()
        else:
            self.cap.release()
