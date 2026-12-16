"""Jendela utama."""
import math
import os
import queue
import threading
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, ttk

from PIL import Image, ImageTk

from antrean import buat_grafik, evaluasi, muat_permintaan
from deteksi import Detektor, siapkan_openvino
from konfigurasi import (CSV_PERMINTAAN, MODE, MODEL_OV, NAMA_ARAH, PARAMETER_AWAL,
                         WARNA_KOTAK_AWAL, WARNA_LAMPU_HEX, WARNA_LAMPU_MATI,
                         WARNA_STATUS_HEX, hex_ke_bgr)
from mesin import Mesin
from sumber import adalah_live, muat_zona, nama_sumber, simpan_zona
from ui.editor_zona import EditorZona
from ui.info import JendelaInfo
from ui.jendela import DialogKamera, JendelaEvaluasi, Tooltip

# Isian pengaturan: (grup, [(kunci, label, keterangan)]); nilai awal dari PARAMETER_AWAL.
PENGATURAN = [
    ("Lampu", [
        ("siklus", "Siklus (s)", "Siklus acuan. Fixed-time: hijau tiap arah = "
         "(siklus - 2 x kuning) / 2. Proporsional: total hijau yang dibagi."),
        ("kuning", "Kuning (s)", "Durasi lampu kuning."),
        ("hmin", "Hijau min (s)", "Durasi hijau terpendek yang diizinkan."),
        ("hmax", "Hijau maks (s)", "Durasi hijau terpanjang yang diizinkan."),
        ("evaluasi", "Evaluasi (s)", "Selama hijau, durasi dihitung ulang tiap selang ini "
         "(hanya Fuzzy & Proporsional)."),
    ]),
    ("Kepadatan", [
        ("jendela", "Jendela (s)", "Kepadatan = rata-rata SMP di zona selama jendela waktu "
         "terakhir ini (meredam naik-turun sesaat)."),
        ("ambang_padat", "Padat ≥ (SMP)", "Kepadatan mulai dianggap PADAT. Juga batas "
         "himpunan fuzzy."),
        ("ambang_macet", "Macet ≥ (SMP)", "Kepadatan mulai dianggap MACET. Juga batas "
         "himpunan fuzzy."),
    ]),
    ("Deteksi", [
        ("imgsz", "Input (px)", "Ukuran gambar untuk YOLO. Lebih besar = kendaraan kecil "
         "lebih terdeteksi, tapi lebih lambat."),
        ("conf", "Confidence", "Skor minimum agar deteksi diterima (0-1)."),
    ]),
    ("Model antrean", [
        ("t_zona", "Tempuh zona (s)", "Perkiraan waktu kendaraan melintasi zona. Laju "
         "kedatangan = kepadatan / waktu ini."),
        ("arus_jenuh", "Arus jenuh (SMP/s)", "Laju kendaraan keluar saat hijau (kapasitas "
         "pendekat)."),
    ]),
]


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Traffic AI — Pengendali Lampu Lalu Lintas Adaptif")
        self.sumber = ["", ""]           # path video / "kamera:N" / URL per arah
        self.zona = [None, None]
        self.permintaan = None           # rekaman kepadatan terakhir
        self.warna_kotak = WARNA_KOTAK_AWAL
        self.p_aktif = None              # parameter simulasi yang sedang berjalan
        self.q = queue.Queue()           # pesan dari thread simulasi ke UI
        self.stop = threading.Event()
        self.jalan = threading.Event()
        self.jalan.set()
        self.thread = None
        self.foto = [None, None]
        self._bangun()
        self.protocol("WM_DELETE_WINDOW", self._tutup)
        self.after(15, self._poll)

    # ================= tata letak =================
    def _bangun(self):
        lebar = min(640, max(400, (self.winfo_screenwidth() - 60) // 2))   # 2 video berdampingan
        self.ukuran = W, H = lebar, lebar * 9 // 16
        gaya = ttk.Style(self)
        gaya.configure("Kecil.TLabel", font=("Segoe UI", 8), foreground="#555555")
        gaya.configure("Status.TLabel", font=("Segoe UI", 10, "bold"))
        self._bangun_toolbar()
        self._bangun_pengaturan()

        utama = ttk.Frame(self, padding=(6, 4, 6, 0))
        utama.grid(row=2, column=0)
        self.lbl_sumber, self.layar, self.panel = [], [], []
        self.b_pilih, self.b_zona, self.lbl_zona = [], [], []
        for i in range(2):
            kol = ttk.LabelFrame(utama, text=NAMA_ARAH[i], padding=4)
            kol.grid(row=0, column=i, padx=4, sticky="n")
            baris = ttk.Frame(kol)
            baris.pack(fill="x")
            for teks, perintah, tip in (
                    ("Video…", self._pilih_video, "Pilih file rekaman video."),
                    ("Kamera…", self._pilih_kamera,
                     "Pakai kamera langsung: webcam/USB atau kamera HP/IP lewat URL.")):
                b = ttk.Button(baris, text=teks, command=lambda k=i, f=perintah: f(k))
                b.pack(side="left", padx=(0, 4))
                Tooltip(b, tip)
                self.b_pilih.append(b)
            b = ttk.Button(baris, text="Zona…", state="disabled",
                           command=lambda k=i: self._atur_zona(k))
            b.pack(side="left")
            Tooltip(b, "Gambar area hitung di atas video. Hanya kendaraan di dalam zona "
                       "yang dihitung.")
            self.b_zona.append(b)
            lbl = ttk.Label(baris, text="Belum ada video", foreground="#777777")
            lbl.pack(side="left", padx=8)
            self.lbl_sumber.append(lbl)
            lbl = ttk.Label(baris, text="", style="Kecil.TLabel")
            lbl.pack(side="right", padx=4)
            self.lbl_zona.append(lbl)

            self.panel.append(self._buat_panel(kol, W))
            self.foto[i] = ImageTk.PhotoImage(Image.new("RGB", (W, H)))
            layar = tk.Label(kol, bg="black", image=self.foto[i], bd=0)
            layar.pack(pady=(4, 0))
            self.layar.append(layar)

        log = ttk.LabelFrame(self, text="Log", padding=(4, 2, 4, 4))
        log.grid(row=3, column=0, padx=10, pady=(4, 8), sticky="ew")
        self.teks = tk.Text(log, height=5, state="disabled", font=("Consolas", 9),
                            relief="flat", background="#fafafa")
        self.teks.pack(fill="x")
        self.columnconfigure(0, weight=1)

    def _bangun_toolbar(self):
        bar = ttk.Frame(self, padding=(8, 6, 8, 2))
        bar.grid(row=0, column=0, sticky="ew")
        self.b_mulai = ttk.Button(bar, text="▶  Mulai", command=self._mulai)
        self.b_mulai.pack(side="left", padx=(0, 3))
        self.b_jeda = ttk.Button(bar, text="Jeda", command=self._jeda, state="disabled")
        self.b_jeda.pack(side="left", padx=3)
        self.b_stop = ttk.Button(bar, text="■  Berhenti", command=self._berhenti,
                                 state="disabled")
        self.b_stop.pack(side="left", padx=3)
        ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=10)
        ttk.Label(bar, text="Metode").pack(side="left", padx=(0, 4))
        self.mode = tk.StringVar(value=MODE[0])
        self.cb_mode = ttk.Combobox(bar, textvariable=self.mode, values=MODE, state="readonly",
                                    width=13)
        self.cb_mode.pack(side="left")
        Tooltip(self.cb_mode, "Fuzzy: logika fuzzy Mamdani. Proporsional: hijau sebanding "
                              "kepadatan. Fixed-time: hijau tetap (pembanding).")
        ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=10)
        self.b_eval = ttk.Button(bar, text="Evaluasi", command=self._evaluasi)
        self.b_eval.pack(side="left", padx=3)
        Tooltip(self.b_eval, "Bandingkan Fuzzy, Proporsional, dan Fixed-time pada rekaman "
                             "kepadatan terakhir (jalankan simulasi dulu).")
        ttk.Button(bar, text="Info", command=self._info).pack(side="left", padx=3)
        self.lbl_info = ttk.Label(bar, text="Siap", style="Status.TLabel")
        self.lbl_info.pack(side="right")

    def _bangun_pengaturan(self):
        atur = ttk.Frame(self, padding=(6, 2, 6, 0))
        atur.grid(row=1, column=0, sticky="ew")
        self.v = {}
        for g, (judul, isian) in enumerate(PENGATURAN):
            lf = ttk.LabelFrame(atur, text=judul, padding=(6, 2, 6, 6))
            lf.grid(row=0, column=g, sticky="nsew", padx=3)
            for k, (kunci, label, tip) in enumerate(isian):
                lb = ttk.Label(lf, text=label, style="Kecil.TLabel")
                lb.grid(row=0, column=k, sticky="w", padx=3)
                self.v[kunci] = tk.StringVar(value=f"{PARAMETER_AWAL[kunci]:g}")
                en = ttk.Entry(lf, textvariable=self.v[kunci], width=8, justify="right")
                en.grid(row=1, column=k, padx=3, sticky="w")
                Tooltip(lb, tip)
                Tooltip(en, tip)
            if judul == "Deteksi":
                self.kotak = tk.BooleanVar(value=True)
                self.ulang = tk.BooleanVar(value=True)
                ttk.Checkbutton(lf, text="Kotak", variable=self.kotak,
                                command=self._ubah_tampilan).grid(row=0, column=2, sticky="w",
                                                                  padx=(8, 3))
                ttk.Checkbutton(lf, text="Ulang video", variable=self.ulang).grid(
                    row=1, column=2, sticky="w", padx=(8, 3))
                ttk.Label(lf, text="Warna", style="Kecil.TLabel").grid(row=0, column=3,
                                                                       sticky="w", padx=3)
                pw = ttk.Frame(lf)
                pw.grid(row=1, column=3, sticky="w", padx=3)
                self.contoh_warna = tk.Label(pw, width=2, bg=self.warna_kotak, relief="solid",
                                             bd=1, cursor="hand2")
                self.contoh_warna.pack(side="left", ipady=1)
                self.contoh_warna.bind("<Button-1>", lambda e: self._pilih_warna())
                ttk.Button(pw, text="…", width=2, command=self._pilih_warna).pack(
                    side="left", padx=(3, 0))
                Tooltip(self.contoh_warna, "Warna kotak deteksi (bisa diganti saat berjalan).")

    def _buat_panel(self, induk, lebar):
        """Panel status satu arah: lampu, hitung mundur, status kepadatan. Ukurannya
        dikunci agar tidak melebar/menyempit saat panjang teks berubah."""
        bg = "#1e1e1e"
        fr = tk.Frame(induk, bg=bg, width=lebar, height=118)
        fr.pack(pady=(4, 0))
        fr.pack_propagate(False)
        fr.grid_propagate(False)
        fr.rowconfigure(0, weight=1)
        fr.columnconfigure(2, weight=1)
        r, jarak = 20, 48
        kanvas = tk.Canvas(fr, width=jarak * 3 + 8, height=2 * r + 16, bg="#111111",
                           highlightthickness=0)
        kanvas.grid(row=0, column=0, padx=(10, 0))
        lampu = {}
        for k, nama in enumerate(["merah", "kuning", "hijau"]):
            cx = 4 + jarak // 2 + k * jarak
            lampu[nama] = kanvas.create_oval(cx - r, 8, cx + r, 8 + 2 * r,
                                             fill=WARNA_LAMPU_MATI, outline="#000000", width=2)
        waktu = tk.Frame(fr, bg=bg, width=130, height=100)       # lebar tetap
        waktu.grid(row=0, column=1, padx=6)
        waktu.pack_propagate(False)
        angka = tk.Label(waktu, text="--", font=("Segoe UI", 30, "bold"), fg="white", bg=bg)
        angka.pack(pady=(4, 0))
        ket = tk.Label(waktu, text="", font=("Segoe UI", 8, "bold"), fg="#9a9a9a", bg=bg,
                       justify="center")
        ket.pack()
        info = tk.Frame(fr, bg=bg)
        info.grid(row=0, column=2, sticky="w", padx=(4, 8))
        status = tk.Label(info, text="–", font=("Segoe UI", 14, "bold"), fg="white", bg=bg,
                          anchor="w")
        status.grid(row=0, column=0, columnspan=2, sticky="w")
        nilai = {}
        for n, (kunci, label) in enumerate([("kend", "Kendaraan"), ("pad", "Kepadatan"),
                                            ("ant", "Antrean"), ("ren", "Rencana hijau")]):
            tk.Label(info, text=label, font=("Segoe UI", 9), fg="#8c8c8c", bg=bg,
                     anchor="w").grid(row=n + 1, column=0, sticky="w")
            nilai[kunci] = tk.Label(info, text="–", font=("Segoe UI", 9, "bold"),
                                    fg="#e6e6e6", bg=bg, anchor="w")
            nilai[kunci].grid(row=n + 1, column=1, sticky="w", padx=(10, 0))
        return {"kanvas": kanvas, "lampu": lampu, "angka": angka, "ket": ket,
                "status": status, "nilai": nilai}

    def _isi_panel(self, i, k):
        pn = self.panel[i]
        for nama, oval in pn["lampu"].items():
            pn["kanvas"].itemconfigure(oval, fill=WARNA_LAMPU_HEX[nama] if nama == k["lampu"]
                                       else WARNA_LAMPU_MATI)
        detik = math.ceil(k["sisa"] - 1e-6)
        pn["angka"].configure(text=f"~{detik}" if k["lampu"] == "merah" else f"{detik}",
                              fg=WARNA_LAMPU_HEX[k["lampu"]])
        pn["ket"].configure(text={"hijau": "SISA HIJAU", "kuning": "SISA KUNING",
                                  "merah": "HIJAU DALAM"}[k["lampu"]])
        pn["status"].configure(text=k["status"].upper(), fg=WARNA_STATUS_HEX[k["status"]])
        v = pn["nilai"]
        v["kend"].configure(text=f"{k['count']}  ({k['smp']:.1f} SMP)")
        v["pad"].configure(text=f"{k['rata2']:.1f} SMP")
        v["ant"].configure(text=f"{k['antrean']:.1f} SMP")
        v["ren"].configure(text=f"{k['target']:.0f} s" if k["target"] is not None else "–")

    def _catat(self, s):
        self.teks.configure(state="normal")
        self.teks.insert("end", s + "\n")
        self.teks.see("end")
        self.teks.configure(state="disabled")

    # ================= sumber & zona =================
    def _pilih_video(self, i):
        path = filedialog.askopenfilename(filetypes=[("Video", "*.mp4 *.avi *.mov *.mkv"),
                                                     ("Semua", "*.*")])
        if path:
            self._pasang_sumber(i, path)

    def _pilih_kamera(self, i):
        d = DialogKamera(self, self.sumber[i] if adalah_live(self.sumber[i]) else "")
        if d.hasil:
            self._pasang_sumber(i, d.hasil)

    def _pasang_sumber(self, i, src):
        self.sumber[i] = src
        nama = nama_sumber(src)
        if len(nama) > 30:                       # jaga lebar kolom tetap
            nama = nama[:28] + "…"
        self.lbl_sumber[i].configure(text=nama, foreground="")
        self.b_zona[i].configure(state="normal")
        self.zona[i] = muat_zona(src)
        self._label_zona(i)
        if self.zona[i] is None:                 # belum punya zona: langsung buka editor
            self._atur_zona(i)

    def _label_zona(self, i):
        z = self.zona[i]
        self.lbl_zona[i].configure(text=f"Zona: {len(z)} titik" if z else "Zona: seluruh frame")

    def _atur_zona(self, i):
        def simpan(titik):
            self.zona[i] = titik
            simpan_zona(self.sumber[i], titik)
            self._label_zona(i)
        try:
            EditorZona(self, self.sumber[i], self.zona[i], simpan)
        except Exception as e:
            messagebox.showerror("Zona", str(e))

    # ================= parameter & tampilan =================
    def _parameter(self):
        try:
            p = {k: float(v.get()) for k, v in self.v.items()}
        except ValueError:
            raise ValueError("Semua parameter harus berupa angka.")
        p["imgsz"] = int(p["imgsz"])
        p.update(mode=self.mode.get(), ulang=self.ulang.get(), kotak=self.kotak.get(),
                 warna_kotak=hex_ke_bgr(self.warna_kotak))
        total = p["siklus"] - 2 * p["kuning"]
        if total <= 0 or p["hmin"] * 2 > total or p["hmin"] > p["hmax"] or p["evaluasi"] <= 0:
            raise ValueError("Parameter tidak masuk akal: pastikan siklus - 2xkuning > 0, "
                             "hijau min x 2 <= siklus - 2xkuning, hijau min <= hijau max, "
                             "dan evaluasi > 0.")
        if p["t_zona"] <= 0 or p["arus_jenuh"] <= 0:
            raise ValueError("Waktu tempuh zona dan arus jenuh harus > 0.")
        if p["ambang_padat"] >= p["ambang_macet"]:
            raise ValueError("Ambang padat harus lebih kecil daripada ambang macet.")
        return p

    def _info(self):
        try:
            p = self._parameter()
        except ValueError:
            p = dict(PARAMETER_AWAL)
        JendelaInfo(self, p)

    def _pilih_warna(self):
        _, hx = colorchooser.askcolor(color=self.warna_kotak, parent=self,
                                      title="Pilih warna kotak deteksi")
        if hx:
            self.warna_kotak = hx
            self.contoh_warna.configure(bg=hx)
            self._ubah_tampilan()

    def _ubah_tampilan(self):
        """Warna & tampil-kotak langsung berlaku pada simulasi yang sedang berjalan."""
        if self.p_aktif is not None:
            self.p_aktif["warna_kotak"] = hex_ke_bgr(self.warna_kotak)
            self.p_aktif["kotak"] = self.kotak.get()

    # ================= jalankan simulasi =================
    def _mulai(self):
        if not all(self.sumber):
            messagebox.showwarning("Sumber belum lengkap",
                                   "Pilih video atau kamera untuk Arah A dan Arah B dulu.")
            return
        try:
            p = self._parameter()
        except ValueError as e:
            messagebox.showwarning("Parameter", str(e))
            return
        self.stop.clear()
        self.jalan.set()
        self.b_mulai.configure(state="disabled")
        self.b_jeda.configure(state="normal", text="Jeda")
        self.b_stop.configure(state="normal")
        for b in self.b_pilih + self.b_zona + [self.b_eval]:
            b.configure(state="disabled")
        self.cb_mode.configure(state="disabled")
        self._catat("Memuat model dan video...")
        self.p_aktif = p
        self.thread = threading.Thread(target=self._kerja, daemon=True,
                                       args=(p, list(self.sumber), list(self.zona)))
        self.thread.start()

    def _kerja(self, p, sumber, zona):
        """Thread simulasi: semua hasil dikirim ke UI lewat self.q."""
        kirim = lambda *pesan: self.q.put(pesan)          # noqa: E731
        try:
            if not os.path.isdir(MODEL_OV):
                kirim("log", "Menyiapkan model OpenVINO (sekali saja)...")
            try:
                model_ov = siapkan_openvino()
            except Exception as e:
                model_ov = None
                kirim("log", f"OpenVINO tidak bisa dipakai ({e}); memakai PyTorch.")
            mesin = Mesin(p, sumber, lambda: Detektor(p, model_ov), self.ukuran, zona)
        except Exception as e:
            kirim("error", str(e))
            return
        bk = ", ".join(sorted({a.det.backend for a in mesin.arah}))
        kirim("log", f"Simulasi dimulai. Deteksi memakai: {bk}.")
        try:
            akhir = mesin.putar(self.stop, self.jalan, kirim, self.ukuran,
                                lambda: self.q.qsize() >= 3)
        except Exception as e:
            akhir = f"Error: {e}"
        kirim("log", mesin.ringkasan())
        try:
            mesin.simpan_permintaan()
            kirim("permintaan", list(mesin.permintaan))
        except Exception as e:
            kirim("log", f"Gagal menyimpan rekaman permintaan: {e}")
        mesin.tutup()
        kirim("selesai", akhir)

    def _poll(self):
        """Ambil pesan dari thread simulasi; hanya frame terakhir yang digambar."""
        frame = None
        try:
            while True:
                jenis, *isi = self.q.get_nowait()
                if jenis == "frame":
                    frame = isi
                elif jenis == "log":
                    self._catat(isi[0])
                elif jenis == "permintaan":
                    self.permintaan = isi[0]
                    self._catat(f"Rekaman kepadatan {self.permintaan[-1][0]:.0f} s disimpan ke "
                                f"{CSV_PERMINTAAN}. Tekan 'Evaluasi 3 metode' untuk membandingkan.")
                elif jenis == "error":
                    messagebox.showerror("Error", isi[0])
                    self._reset_tombol()
                elif jenis == "selesai":
                    self._catat(isi[0])
                    self._reset_tombol()
        except queue.Empty:
            pass
        if frame:
            gambar, keadaan, info = frame
            for i in range(2):
                self.foto[i] = ImageTk.PhotoImage(Image.fromarray(gambar[i]))
                self.layar[i].configure(image=self.foto[i])
                self._isi_panel(i, keadaan[i])
            self.lbl_info.configure(text=info)
        self.after(15, self._poll)

    def _evaluasi(self):
        seri = self.permintaan
        if seri is None and os.path.exists(CSV_PERMINTAAN):
            try:
                seri = muat_permintaan()
            except Exception:
                seri = None
        if not seri or len(seri) < 4:
            messagebox.showinfo("Evaluasi", "Belum ada rekaman kepadatan. Jalankan simulasi "
                                "(disarankan >= 5 menit) lalu tekan Berhenti.")
            return
        try:
            p = self._parameter()
        except ValueError as e:
            messagebox.showwarning("Parameter", str(e))
            return
        if seri[-1][0] < 120:
            self._catat(f"Catatan: rekaman hanya {seri[-1][0]:.0f} s; hasil lebih andal "
                        f"bila >= 5 menit.")
        hasil = evaluasi(seri, p)
        try:
            grafik = buat_grafik(hasil, p)
        except Exception as e:
            grafik = {}
            self._catat(f"Grafik gagal dibuat: {e}")
        JendelaEvaluasi(self, hasil, grafik, seri[-1][0], p)

    def _jeda(self):
        if self.jalan.is_set():
            self.jalan.clear()
            self.b_jeda.configure(text="▶  Lanjut")
        else:
            self.jalan.set()
            self.b_jeda.configure(text="Jeda")

    def _berhenti(self):
        self.stop.set()
        self.jalan.set()

    def _tutup(self):
        self._berhenti()
        if self.thread:
            self.thread.join(timeout=3)
        self.destroy()

    def _reset_tombol(self):
        self.b_mulai.configure(state="normal")
        self.b_jeda.configure(state="disabled", text="Jeda")
        self.b_stop.configure(state="disabled")
        self.b_eval.configure(state="normal")
        self.cb_mode.configure(state="readonly")
        self.lbl_info.configure(text="Siap")
        for b in self.b_pilih:
            b.configure(state="normal")
        for k in range(2):
            self.b_zona[k].configure(state="normal" if self.sumber[k] else "disabled")
