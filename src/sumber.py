"""Sumber gambar (file video atau kamera langsung) dan penyimpanan zona.

Sumber ditulis sebagai teks: path file, "kamera:N" (webcam/USB), atau URL stream.
"""
import json
import os
import threading
import time

import cv2

from konfigurasi import FILE_ZONA


def adalah_live(src):
    return src.startswith("kamera:") or "://" in src


def nama_sumber(src):
    if src.startswith("kamera:"):
        return f"Kamera {src.split(':', 1)[1]} (live)"
    if "://" in src:
        return f"Stream {src.split('://', 1)[1][:32]} (live)"
    return os.path.basename(src)


def buka_capture(src):
    if not src.startswith("kamera:"):
        return cv2.VideoCapture(src)
    idx = int(src.split(":", 1)[1])
    cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW) if os.name == "nt" else cv2.VideoCapture(idx)
    if not cap.isOpened():
        cap = cv2.VideoCapture(idx)
    if cap.isOpened():                       # minta HD bila kamera mendukung
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    return cap


class SumberLive:
    """Pembaca kamera/stream di thread sendiri; hanya menyimpan frame TERBARU agar
    gambar tidak tertinggal. Satu kamera bisa dipakai bersama oleh Arah A dan B."""
    _aktif = {}
    _kunci_reg = threading.Lock()
    BATAS_PUTUS = 5.0                        # detik tanpa frame baru = terputus

    @classmethod
    def buka(cls, src):
        with cls._kunci_reg:
            s = cls._aktif.get(src)
            if s is None or s.mati:
                s = cls._aktif[src] = cls(src)
            s.ref += 1
            return s

    def __init__(self, src):
        self.src, self.ref, self.mati = src, 0, False
        self.frame, self.seq, self.t_terakhir = None, 0, time.monotonic()
        self.kunci = threading.Lock()
        self.ada = threading.Event()
        self.cap = buka_capture(src)
        if not self.cap.isOpened():
            self.cap.release()
            raise RuntimeError(f"Tidak bisa membuka {nama_sumber(src)}. Periksa nomor kamera "
                               "atau URL, dan pastikan kamera tidak sedang dipakai aplikasi lain.")
        threading.Thread(target=self._loop, daemon=True).start()
        if not self.ada.wait(8):
            self.mati = True
            raise RuntimeError(f"{nama_sumber(src)} tidak mengirim gambar.")

    def _loop(self):
        while not self.mati:
            ok, fr = self.cap.read()
            if not ok or fr is None:
                time.sleep(0.05)
                continue
            with self.kunci:
                self.frame, self.seq, self.t_terakhir = fr, self.seq + 1, time.monotonic()
            self.ada.set()
        self.cap.release()

    def ambil(self):
        """(frame terbaru, nomor urut, waktu diterima)."""
        with self.kunci:
            return self.frame, self.seq, self.t_terakhir

    def putus(self):
        return self.mati or time.monotonic() - self.ambil()[2] > self.BATAS_PUTUS

    def lepas(self):
        with SumberLive._kunci_reg:
            self.ref -= 1
            if self.ref > 0:
                return
            if SumberLive._aktif.get(self.src) is self:
                del SumberLive._aktif[self.src]
        self.mati = True


# ---- zona (poligon area hitung), disimpan per sumber di zona.json ----
def _kunci_zona(src):
    return src if adalah_live(src) else os.path.abspath(src)


def _sama(a, b):
    """Path sama walau beda huruf besar/kecil atau garis miring (Windows)."""
    return a == b or os.path.normcase(a) == os.path.normcase(b)


def _baca_semua_zona():
    try:
        with open(FILE_ZONA, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def muat_zona(src):
    """Daftar titik [x, y] zona untuk sumber ini, atau None."""
    kunci = _kunci_zona(src)
    return next((v for k, v in _baca_semua_zona().items() if _sama(k, kunci)), None)


def simpan_zona(src, titik):
    kunci = _kunci_zona(src)
    data = {k: v for k, v in _baca_semua_zona().items() if not _sama(k, kunci)}
    if titik:
        data[kunci] = [[int(round(x)), int(round(y))] for x, y in titik]
    with open(FILE_ZONA, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
