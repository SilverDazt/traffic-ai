"""Mesin simulasi: dua arah + pengendali lampu + model antrean, dijalankan
mengikuti jam dinding (waktu simulasi = waktu nyata)."""
import csv
import os
import time

import cv2
import numpy as np

from antrean import ModelAntrean, simpan_permintaan
from arah import Arah
from konfigurasi import (CSV_LOG, NAMA_ARAH, WARNA_KOTAK_AWAL, WARNA_LAMPU_BGR,
                         WARNA_ZONA_BGR, hex_ke_bgr, status_dari)
from pengendali import CSV_KOLOM_FASE, Pengendali


class Mesin:
    def __init__(self, p, sumber, buat_detektor, ukuran, zona=(None, None)):
        self.p = p
        dets = [buat_detektor() for _ in range(2)]       # kedua model dimuat paralel
        self.arah = []
        try:
            for k in range(2):
                self.arah.append(Arah(sumber[k], dets[k], p, ukuran, zona[k]))
        except Exception:
            for a in self.arah:                          # tutup yang sudah terbuka
                a.tutup()
            for d in dets[len(self.arah):]:
                d.tutup()
            raise
        self.ctl = Pengendali(p, lambda: [a.rata2() for a in self.arah])
        self.antrean = ModelAntrean(p)
        self.permintaan = []             # (waktu, kepadatan A, B, komposisi A, B) tiap 0,5 s
        self.t_sim = 0.0
        self.dt = 1.0 / max(a.fps for a in self.arah)
        os.makedirs(os.path.dirname(CSV_LOG), exist_ok=True)
        self.f = open(CSV_LOG, "w", newline="", encoding="utf-8")
        self.log = csv.writer(self.f)
        self.log.writerow(CSV_KOLOM_FASE)
        self.teks = []
        self._ambil_pesan()

    def _ambil_pesan(self):
        for baris, teks in self.ctl.pesan:
            if baris:
                self.log.writerow(baris)
            self.teks.append(teks)
        if self.ctl.pesan:
            self.f.flush()
        self.ctl.pesan.clear()

    def ambil_teks(self):
        t, self.teks = self.teks, []
        return t

    def langkah(self):
        """Maju satu langkah dt. False bila video habis / kamera terputus."""
        self.t_sim += self.dt
        for a in self.arah:              # kedua video mengikuti waktu simulasi (fps boleh beda)
            while a.waktu < self.t_sim - 1e-9:
                if not a.maju():
                    return False
        self.ctl.tick(self.dt)
        d = [a.rata2() for a in self.arah]
        komp = [a.komposisi() for a in self.arah]
        self.antrean.tick(self.dt, d, self.ctl, komp)
        if not self.permintaan or self.t_sim - self.permintaan[-1][0] >= 0.5 - 1e-9:
            self.permintaan.append((round(self.t_sim, 2), d[0], d[1], *komp[0], *komp[1]))
        self._ambil_pesan()
        return True

    def putar(self, stop, jalan, kirim, ukuran, antrean_penuh):
        """Jalankan sampai `stop` di-set atau sumber habis. `jalan` dikosongkan = jeda.
        kirim("log", teks) / kirim("frame", gambar, keadaan, info). Hasil: teks alasan."""
        jam0, t0 = time.perf_counter(), self.t_sim
        lewat = 0
        while not stop.is_set():
            if not jalan.is_set():
                jalan.wait()
                jam0, t0 = time.perf_counter(), self.t_sim   # acuan baru setelah jeda
            if stop.is_set():
                break
            if not self.langkah():
                return next((a.alasan for a in self.arah if a.alasan),
                            "Video habis (opsi ulang video mati).")
            for t in self.ambil_teks():
                kirim("log", t)
            telat = (time.perf_counter() - jam0) - (self.t_sim - t0)
            if telat > 1.0:              # tertinggal jauh: terima, mulai acuan baru
                jam0, t0, telat = time.perf_counter(), self.t_sim, 0.0
            if (telat < 0.05 or lewat >= 4) and not antrean_penuh():
                lewat = 0                # bila tertinggal, lewati gambar beberapa frame
                kirim("frame", [self.render(k, ukuran) for k in range(2)],
                      [self.keadaan(k) for k in range(2)], self.info())
            else:
                lewat += 1
            if telat < 0:
                time.sleep(-telat)
        return "Dihentikan."

    # ---- tampilan ----
    def render(self, i, ukuran):
        """Frame arah i (tertunda) di-letterbox ke ukuran tampil, dengan zona, kotak
        deteksi, dan bingkai warna lampu. Hasil RGB."""
        W, H = ukuran
        a = self.arah[i]
        kecil, kotak = a.tampil()
        kecil = kecil.copy()
        if a.poli_kecil is not None:
            lapis = kecil.copy()
            cv2.fillPoly(lapis, [a.poli_kecil], WARNA_ZONA_BGR)
            cv2.addWeighted(lapis, 0.12, kecil, 0.88, 0, kecil)
            cv2.polylines(kecil, [a.poli_kecil], True, WARNA_ZONA_BGR, 1, cv2.LINE_AA)
        if self.p["kotak"]:
            warna = self.p.get("warna_kotak", hex_ke_bgr(WARNA_KOTAK_AWAL))
            for x1, y1, x2, y2, lab, dalam in kotak:
                if not dalam:            # di luar zona: tidak dihitung, tidak digambar
                    continue
                p1, p2 = (int(x1), int(y1)), (int(x2), int(y2))
                cv2.rectangle(kecil, p1, p2, warna, 1)
                cv2.putText(kecil, lab, (p1[0], max(10, p1[1] - 3)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.35, warna, 1)
        nh, nw = kecil.shape[:2]
        img = np.zeros((H, W, 3), dtype=np.uint8)
        ox, oy = (W - nw) // 2, (H - nh) // 2
        img[oy:oy + nh, ox:ox + nw] = kecil
        cv2.rectangle(img, (0, 0), (W - 1, H - 1), WARNA_LAMPU_BGR[self.ctl.lampu(i)], 6)
        return cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

    def keadaan(self, i):
        a, c = self.arah[i], self.ctl
        r2, lampu = a.rata2(), c.lampu(i)
        count, smp = a.jumlah()
        return {"lampu": lampu, "sisa": c.hitung_mundur(i), "count": count, "smp": smp,
                "rata2": r2, "status": status_dari(r2, self.p),
                "antrean": self.antrean.antrean[i],
                "target": c.target if lampu == "hijau" else None}

    def info(self):
        c = self.ctl
        fase = (f"{NAMA_ARAH[c.fase]} kuning" if c.kuning else
                f"{NAMA_ARAH[c.fase]} hijau {c.t_hijau:.0f}/{c.target:.0f} s")
        m, d = divmod(int(self.t_sim), 60)
        return f"Siklus {c.siklus}   ·   {fase}   ·   {m:02d}:{d:02d}"

    def ringkasan(self):
        bagian = []
        for nama, a in zip(NAMA_ARAH, self.arah):
            if a.dur_det:
                ms = 1000 * sum(a.dur_det) / len(a.dur_det)
                laju = len(a.dur_det) / max(self.t_sim, 1e-6)
                interp = 100 * a.n_interp / max(a.n_tampil, 1)
                bagian.append(f"{nama}: {ms:.0f} ms/deteksi, {laju:.1f} deteksi per detik video, "
                              f"kotak terinterpolasi {interp:.0f}%, tunda tampil {a.tunda:.2f}s")
        h = self.antrean.hasil()
        return ("Kecepatan deteksi -> " + "; ".join(bagian) +
                f". Log fase hijau: {CSV_LOG}\n"
                f"Antrean simulasi ({self.p['mode']}, {self.t_sim:.0f} s): rata-rata tunda "
                f"A {h['A']['tunda']:.1f} s/SMP, B {h['B']['tunda']:.1f} s/SMP, "
                f"gabungan {h['total']['tunda']:.1f} s/SMP; antrean maks A "
                f"{h['A']['antrean_maks']:.1f}, B {h['B']['antrean_maks']:.1f} SMP; "
                f"estimasi CO2 {h['total']['co2']:.2f} kg "
                f"({h['total']['berhenti']:.0f} kendaraan berhenti)")

    def simpan_permintaan(self):
        simpan_permintaan(self.permintaan)

    def tutup(self):
        for a in self.arah:
            a.tutup()
        self.f.close()
