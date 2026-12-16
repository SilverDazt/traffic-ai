"""Editor zona deteksi (poligon) dengan mouse."""
import math
import tkinter as tk
from tkinter import ttk

import cv2
import numpy as np
from PIL import Image, ImageTk

from sumber import SumberLive, adalah_live, nama_sumber


class EditorZona(tk.Toplevel):
    """Tarik titik kuning untuk memindah sudut, klik garis tepi untuk menambah titik,
    klik kanan titik untuk menghapus (minimal 3). Latar: frame video (slider) atau
    siaran langsung kamera."""
    R = 7                                    # jari-jari pegangan titik (piksel layar)

    def __init__(self, induk, src, titik, simpan):
        self.live = adalah_live(src)
        self.cap = self.sumber = self._segar = self._tunda = None
        if self.live:                        # buka kamera dulu (bisa beberapa detik)
            induk.configure(cursor="watch")
            induk.update()
            try:
                self.sumber = SumberLive.buka(src)
            finally:
                induk.configure(cursor="")
            fr, self._seq, _ = self.sumber.ambil()
        super().__init__(induk)
        self.title(f"Atur zona deteksi - {nama_sumber(src)}")
        self.simpan_cb = simpan
        if not self.live:
            self.cap = cv2.VideoCapture(src)
            ok, fr = self.cap.read()
            if not ok:
                self.destroy()
                raise RuntimeError(f"Video tidak bisa dibuka: {src}")
        self.h, self.w = fr.shape[:2]
        self.f = min(1.0, (self.winfo_screenwidth() - 120) / self.w,
                     (self.winfo_screenheight() - 280) / self.h)
        self.cw, self.ch = int(self.w * self.f), int(self.h * self.f)
        self.titik = [[float(x), float(y)] for x, y in titik] if titik else self._persegi()
        self.drag = None
        self._bangun()
        self._latar(fr)
        if self.live:
            self._segar = self.after(100, self._segarkan)
        self.transient(induk)
        self.grab_set()
        self.focus_set()

    def _bangun(self):
        ttk.Label(self, wraplength=self.cw, justify="left", padding=(8, 6), text=(
            "Tarik titik kuning untuk mengubah zona. Klik di garis tepi untuk menambah titik, "
            "klik kanan pada titik untuk menghapus. Kendaraan dihitung bila titik tengah-bawah "
            "kotaknya berada di dalam zona. " +
            ("Gambar latar adalah siaran langsung kamera; centang Bekukan bila perlu."
             if self.live else "Geser slider untuk mengganti frame latar.")
        )).pack(fill="x")
        self.kanvas = tk.Canvas(self, width=self.cw, height=self.ch, highlightthickness=0,
                                bg="black", cursor="crosshair")
        self.kanvas.pack(padx=8)
        self.gbr = self.kanvas.create_image(0, 0, anchor="nw")
        bawah = ttk.Frame(self, padding=8)
        bawah.pack(fill="x")
        if self.live:
            self.beku = tk.BooleanVar(value=False)
            ttk.Label(bawah, text="● LIVE", foreground="#d62828").pack(side="left")
            ttk.Checkbutton(bawah, text="Bekukan gambar", variable=self.beku).pack(
                side="left", padx=10)
            ttk.Frame(bawah).pack(side="left", fill="x", expand=True)
        else:
            n = max(1, int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT)))
            ttk.Label(bawah, text="Frame:").pack(side="left")
            self.slider = ttk.Scale(bawah, from_=0, to=n - 1, orient="horizontal",
                                    command=self._geser)
            self.slider.pack(side="left", fill="x", expand=True, padx=6)
        self.lbl_titik = ttk.Label(bawah, text="", width=10)
        self.lbl_titik.pack(side="left")
        tombol = ttk.Frame(self, padding=(8, 0, 8, 8))
        tombol.pack(fill="x")
        ttk.Button(tombol, text="Reset persegi", command=self._reset).pack(side="left")
        ttk.Button(tombol, text="Tanpa zona (seluruh frame)",
                   command=self._tanpa_zona).pack(side="left", padx=6)
        ttk.Button(tombol, text="Simpan zona", command=self._simpan).pack(side="right")
        ttk.Button(tombol, text="Batal", command=self.destroy).pack(side="right", padx=6)

        self.kanvas.bind("<ButtonPress-1>", self._tekan)
        self.kanvas.bind("<B1-Motion>", self._tarik)
        self.kanvas.bind("<ButtonRelease-1>", lambda e: setattr(self, "drag", None))
        self.kanvas.bind("<Button-3>", self._hapus)
        self.kanvas.bind("<Motion>", self._kursor)
        self.bind("<Return>", lambda e: self._simpan())
        self.bind("<Escape>", lambda e: self.destroy())

    def destroy(self):
        if self._segar:
            self.after_cancel(self._segar)
            self._segar = None
        if self.cap is not None:
            self.cap.release()
            self.cap = None
        if self.sumber is not None:
            self.sumber.lepas()
            self.sumber = None
        super().destroy()

    def _persegi(self):
        mx, my = self.w * 0.15, self.h * 0.15
        return [[mx, my], [self.w - mx, my], [self.w - mx, self.h - my], [mx, self.h - my]]

    # ---- latar ----
    def _latar(self, fr):
        kecil = cv2.resize(fr, (self.cw, self.ch), interpolation=cv2.INTER_AREA)
        self.dasar = cv2.cvtColor(kecil, cv2.COLOR_BGR2RGB)
        self._gambar()

    def _segarkan(self):
        """Perbarui latar dari kamera ~10x per detik (kecuali dibekukan)."""
        self._segar = None
        if self.sumber is None:
            return
        if not self.beku.get():
            fr, seq, _ = self.sumber.ambil()
            if seq != self._seq:
                self._seq = seq
                if fr.shape[1::-1] != (self.w, self.h):
                    fr = cv2.resize(fr, (self.w, self.h))
                self._latar(fr)
        self._segar = self.after(100, self._segarkan)

    def _geser(self, _):
        if self._tunda:
            self.after_cancel(self._tunda)
        self._tunda = self.after(80, self._muat_frame)

    def _muat_frame(self):
        self._tunda = None
        if self.cap is None:
            return
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, int(float(self.slider.get())))
        ok, fr = self.cap.read()
        if ok:
            self._latar(fr)

    # ---- gambar ----
    def _layar(self):
        return [(x * self.f, y * self.f) for x, y in self.titik]

    def _gambar(self):
        pts = np.array(self._layar(), dtype=np.int32)
        img = self.dasar.copy()
        lapis = img.copy()
        cv2.fillPoly(lapis, [pts], (255, 215, 0))
        cv2.addWeighted(lapis, 0.25, img, 0.75, 0, img)
        cv2.polylines(img, [pts], True, (255, 215, 0), 2, cv2.LINE_AA)
        self.foto = ImageTk.PhotoImage(Image.fromarray(img))
        self.kanvas.itemconfigure(self.gbr, image=self.foto)
        self.kanvas.delete("titik")
        r = self.R
        for k, (x, y) in enumerate(self._layar()):
            self.kanvas.create_oval(x - r, y - r, x + r, y + r, fill="#ffd700",
                                    outline="black", width=2, tags="titik")
            self.kanvas.create_text(x + r + 6, y - r - 4, text=str(k + 1), fill="white",
                                    font=("Segoe UI", 9, "bold"), tags="titik")
        self.lbl_titik.configure(text=f"{len(self.titik)} titik")

    # ---- mouse ----
    def _titik_dekat(self, x, y):
        terbaik, jarak = None, self.R + 5
        for k, (px, py) in enumerate(self._layar()):
            d = math.hypot(px - x, py - y)
            if d <= jarak:
                terbaik, jarak = k, d
        return terbaik

    def _tepi_dekat(self, x, y):
        pts = self._layar()
        terbaik, jarak = None, 8.0
        for k in range(len(pts)):
            (ax, ay), (bx, by) = pts[k], pts[(k + 1) % len(pts)]
            dx, dy = bx - ax, by - ay
            t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / max(dx * dx + dy * dy, 1e-9)))
            d = math.hypot(ax + t * dx - x, ay + t * dy - y)
            if d <= jarak:
                terbaik, jarak = k, d
        return terbaik

    def _kursor(self, e):
        if self._titik_dekat(e.x, e.y) is not None:
            self.kanvas.configure(cursor="fleur")
        elif self._tepi_dekat(e.x, e.y) is not None:
            self.kanvas.configure(cursor="plus")
        else:
            self.kanvas.configure(cursor="crosshair")

    def _tekan(self, e):
        k = self._titik_dekat(e.x, e.y)
        if k is None:
            tepi = self._tepi_dekat(e.x, e.y)
            if tepi is None:
                return
            k = tepi + 1
            self.titik.insert(k, [e.x / self.f, e.y / self.f])
            self._gambar()
        self.drag = k

    def _tarik(self, e):
        if self.drag is None:
            return
        x = min(max(e.x, 0), self.cw - 1) / self.f
        y = min(max(e.y, 0), self.ch - 1) / self.f
        self.titik[self.drag] = [x, y]
        self._gambar()

    def _hapus(self, e):
        k = self._titik_dekat(e.x, e.y)
        if k is not None and len(self.titik) > 3:
            del self.titik[k]
            self._gambar()

    # ---- tombol ----
    def _reset(self):
        self.titik = self._persegi()
        self._gambar()

    def _tanpa_zona(self):
        self.simpan_cb(None)
        self.destroy()

    def _simpan(self):
        self.simpan_cb([[x, y] for x, y in self.titik])
        self.destroy()
