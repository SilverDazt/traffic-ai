"""Jendela-jendela kecil: tooltip, pilih kamera, hasil evaluasi."""
import tkinter as tk
from tkinter import messagebox, ttk

from PIL import Image, ImageTk

from antrean import per_jam
from konfigurasi import CSV_EVALUASI, HILANG_AWAL, URUTAN_EVAL


class Tooltip:
    """Keterangan kecil yang muncul saat kursor berhenti di atas widget."""

    def __init__(self, widget, teks):
        self.w, self.teks, self.tip, self.id = widget, teks, None, None
        widget.bind("<Enter>", lambda _: setattr(self, "id", widget.after(450, self._tampil)),
                    add="+")
        widget.bind("<Leave>", self._sembunyi, add="+")
        widget.bind("<ButtonPress>", self._sembunyi, add="+")

    def _tampil(self):
        if self.tip:
            return
        x = self.w.winfo_rootx() + 8
        y = self.w.winfo_rooty() + self.w.winfo_height() + 4
        self.tip = tk.Toplevel(self.w)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f"+{x}+{y}")
        tk.Label(self.tip, text=self.teks, justify="left", wraplength=300, bg="#2b2b2b",
                 fg="#f0f0f0", font=("Segoe UI", 9), padx=8, pady=5).pack()

    def _sembunyi(self, _=None):
        if self.id:
            self.w.after_cancel(self.id)
            self.id = None
        if self.tip:
            self.tip.destroy()
            self.tip = None


class DialogKamera(tk.Toplevel):
    """Pilih kamera: laptop/USB (nomor) atau HP/IP (URL stream). Hasil di .hasil."""

    def __init__(self, induk, awal=""):
        super().__init__(induk)
        self.title("Sumber kamera")
        self.resizable(False, False)
        self.hasil = None
        self.jenis = tk.StringVar(value="url" if "://" in awal else "usb")
        self.nomor = tk.StringVar(value=awal.split(":", 1)[1] if awal.startswith("kamera:")
                                  else "0")
        self.url = tk.StringVar(value=awal if "://" in awal else "http://")
        f = ttk.Frame(self, padding=14)
        f.pack(fill="both")
        ttk.Radiobutton(f, text="Kamera laptop / USB, nomor", variable=self.jenis,
                        value="usb").grid(row=0, column=0, sticky="w")
        sb = ttk.Spinbox(f, from_=0, to=9, width=4, textvariable=self.nomor)
        sb.grid(row=0, column=1, sticky="w", padx=6)
        sb.bind("<FocusIn>", lambda _: self.jenis.set("usb"))
        ttk.Radiobutton(f, text="Kamera HP / IP (URL stream)", variable=self.jenis,
                        value="url").grid(row=1, column=0, columnspan=2, sticky="w",
                                          pady=(10, 0))
        e = ttk.Entry(f, width=46, textvariable=self.url)
        e.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(3, 0))
        e.bind("<FocusIn>", lambda _: self.jenis.set("url"))
        ttk.Label(f, style="Kecil.TLabel", justify="left", wraplength=340, text=(
            "0 = kamera bawaan laptop, 1, 2, ... = kamera USB tambahan.\n"
            "HP: pasang aplikasi kamera IP (mis. DroidCam / IP Webcam), sambungkan ke "
            "Wi-Fi yang sama, lalu salin URL-nya, contoh http://192.168.1.5:4747/video "
            "atau rtsp://...\n"
            "Satu kamera boleh dipakai untuk Arah A dan B sekaligus (uji coba)."
        )).grid(row=3, column=0, columnspan=2, sticky="w", pady=(10, 0))
        tb = ttk.Frame(f)
        tb.grid(row=4, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(tb, text="Batal", command=self.destroy).pack(side="right")
        ttk.Button(tb, text="Pakai", command=self._ok).pack(side="right", padx=6)
        self.bind("<Return>", lambda _: self._ok())
        self.bind("<Escape>", lambda _: self.destroy())
        self.transient(induk)
        self.grab_set()
        self.focus_set()
        self.wait_window()

    def _ok(self):
        if self.jenis.get() == "usb":
            n = self.nomor.get().strip()
            if not n.isdigit():
                messagebox.showwarning("Kamera", "Nomor kamera harus angka (0, 1, 2, ...).",
                                       parent=self)
                return
            self.hasil = f"kamera:{int(n)}"
        else:
            u = self.url.get().strip()
            if "://" not in u or u.endswith("://"):
                messagebox.showwarning("Kamera", "Isi URL stream, mis. "
                                       "http://192.168.1.5:4747/video", parent=self)
                return
            self.hasil = u
        self.destroy()


class JendelaEvaluasi(tk.Toplevel):
    """Tabel + grafik perbandingan Fixed-time, Proporsional, Fuzzy."""

    def __init__(self, induk, hasil, grafik, durasi, p):
        super().__init__(induk)
        self.title("Evaluasi metode pengendali")
        ttk.Label(self, padding=(10, 8, 10, 2), font=("Segoe UI", 10), justify="left", text=(
            f"Rekaman kepadatan {durasi:.0f} detik diputar ulang dengan tiap metode (permintaan "
            f"sama persis). Model antrean: waktu tempuh zona {p['t_zona']:g} s, arus jenuh "
            f"{p['arus_jenuh']:g} SMP/s, waktu hilang awal hijau {HILANG_AWAL:g} s."
        ), wraplength=900).pack(fill="x")

        kolom = ("metode", "tA", "tB", "tG", "qA", "qB", "sisa", "gA", "gB", "fase")
        judul = ("Metode", "Tunda A (s/SMP)", "Tunda B (s/SMP)", "Tunda gabungan",
                 "Antrean maks A", "Antrean maks B", "Sisa antrean", "Hijau rata A (s)",
                 "Hijau rata B (s)", "Jumlah fase")
        tabel = ttk.Treeview(self, columns=kolom, show="headings", height=3)
        for k, j in zip(kolom, judul):
            tabel.heading(k, text=j)
            tabel.column(k, width=110 if k == "metode" else 100, anchor="center")
        for m in URUTAN_EVAL:
            h = hasil[m][0]
            tabel.insert("", "end", values=(
                m, f"{h['A']['tunda']:.1f}", f"{h['B']['tunda']:.1f}",
                f"{h['total']['tunda']:.1f}", f"{h['A']['antrean_maks']:.1f}",
                f"{h['B']['antrean_maks']:.1f}", f"{h['total']['sisa']:.1f}",
                f"{h['hijau_rata'][0]:.1f}", f"{h['hijau_rata'][1]:.1f}", h["jumlah_fase"]))
        tabel.pack(fill="x", padx=10, pady=4)

        tunda = {m: hasil[m][0]["total"]["tunda"] for m in URUTAN_EVAL}
        dasar, t_min = tunda["Fixed-time"], min(tunda.values())
        terbaik = " = ".join(m for m in URUTAN_EVAL if tunda[m] - t_min < 0.05)   # seri
        kalimat = [f"{m} {'mengurangi' if tunda[m] <= dasar else 'menambah'} rata-rata tunda "
                   f"gabungan {abs(1 - tunda[m] / dasar) * 100:.0f}% dibanding Fixed-time"
                   for m in ("Proporsional", "Fuzzy") if dasar > 0]
        ttk.Label(self, padding=(10, 2), font=("Segoe UI", 10, "bold"),
                  text=f"Terbaik: {terbaik}. " + "; ".join(kalimat) + ".").pack(fill="x")

        # ---- dampak lingkungan (estimasi) ----
        asumsi = any(hasil[m][0]["komposisi_asumsi"] for m in URUTAN_EVAL)
        ttk.Label(self, padding=(10, 8, 10, 0), font=("Segoe UI", 10, "bold"),
                  text="Dampak lingkungan (estimasi)").pack(fill="x")
        kolom = ("metode", "henti", "bbm", "co2", "jam")
        judul = ("Metode", "Kendaraan berhenti", "BBM terbuang (liter)", "CO₂ (kg)",
                 "CO₂ per jam (kg/jam)")
        tabel = ttk.Treeview(self, columns=kolom, show="headings", height=3)
        for k, j in zip(kolom, judul):
            tabel.heading(k, text=j)
            tabel.column(k, width=110 if k == "metode" else 160, anchor="center")
        co2 = {}
        for m in URUTAN_EVAL:
            h = hasil[m][0]
            t = h["total"]
            co2[m] = per_jam(t["co2"], h["durasi"])
            tabel.insert("", "end", values=(m, f"{t['berhenti']:.0f}", f"{t['bbm']:.2f}",
                                            f"{t['co2']:.2f}", f"{co2[m]:.2f}"))
        tabel.pack(fill="x", padx=10, pady=4)
        kalimat = [f"{m} {'mengurangi' if co2[m] <= co2['Fixed-time'] else 'menambah'} emisi "
                   f"{abs(1 - co2[m] / co2['Fixed-time']) * 100:.0f}% dibanding Fixed-time"
                   for m in ("Proporsional", "Fuzzy") if co2["Fixed-time"] > 0]
        ttk.Label(self, padding=(10, 0), font=("Segoe UI", 10, "bold"),
                  text="; ".join(kalimat) + ("." if kalimat else "")).pack(fill="x")
        ttk.Label(self, padding=(10, 2, 10, 0), foreground="#666666", wraplength=900,
                  justify="left", text=(
                      "Estimasi dari BBM saat menunggu (idle) + BBM untuk berakselerasi lagi "
                      "setelah berhenti; faktor emisi & konsumsi adalah asumsi (lihat Info "
                      "→ Evaluasi). Komposisi kendaraan: " +
                      ("ASUMSI (rekaman lama tanpa data jenis kendaraan)." if asumsi else
                       "hasil deteksi pada rekaman."))).pack(fill="x")
        ttk.Label(self, padding=(10, 2, 10, 4), foreground="#666666", text=(
            f"Tersimpan: {CSV_EVALUASI}" + (", " + ", ".join(grafik.values()) if grafik else "")
        ), wraplength=900, justify="left").pack(fill="x")

        # ---- grafik dalam tab ----
        nb = ttk.Notebook(self)
        nb.pack(padx=10, pady=4)
        self.foto = []
        # grafik tertinggi (antrean) berasio 4,7 : 7,2; sisakan ruang untuk tabel di atasnya
        lebar = int(min(760, self.winfo_screenwidth() - 160,
                        (self.winfo_screenheight() - 600) * 7.2 / 4.7))
        for nama, judul in (("tunda", "Tunda"), ("antrean", "Antrean"), ("emisi", "Emisi")):
            if nama in grafik:
                img = Image.open(grafik[nama])
                img = img.resize((lebar, int(img.height * lebar / img.width)), Image.LANCZOS)
                self.foto.append(ImageTk.PhotoImage(img))
                nb.add(ttk.Label(nb, image=self.foto[-1]), text=judul)
        ttk.Button(self, text="Tutup", command=self.destroy).pack(pady=(0, 8))
