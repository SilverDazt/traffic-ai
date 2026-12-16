"""
Traffic AI — pengendali lampu lalu lintas adaptif berbasis computer vision (prototipe).

Alur:  video/kamera -> YOLO (deteksi kendaraan di zona) -> kepadatan (SMP)
       -> pengendali (Fuzzy / Proporsional / Fixed-time) -> lampu simulasi
       -> model antrean (tunda & antrean) -> evaluasi tiga metode.

Struktur kode (folder src/):
  konfigurasi.py   konstanta & parameter bawaan
  sumber.py        file video / kamera langsung, penyimpanan zona
  deteksi.py       YOLO (OpenVINO/PyTorch) di proses terpisah
  arah.py          satu arah: pemutar + thread deteksi + kepadatan + pelacak tampilan
  pengendali.py    logika fuzzy Mamdani, proporsional, fixed-time
  antrean.py       model antrean, evaluasi 3 metode, grafik
  mesin.py         menggabungkan semuanya dan menjalankan simulasi
  ui/              antarmuka Tkinter (jendela utama, editor zona, info, evaluasi)

Jalankan:  python src/app_traffic.py
"""
import multiprocessing
import os
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    # Semua berkas (model, zona.json, results/) relatif terhadap folder proyek.
    os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:                                 # Windows: tampilan tajam di layar berskala
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    from ui.app import App
    App().mainloop()
