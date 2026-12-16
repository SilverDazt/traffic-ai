# Log Pengerjaan — Traffic AI (9 Desember 2026)

> Dokumen ini adalah konteks untuk asisten yang akan membantu menyusun **laporan
> matakuliah Artificial Intelligence**. Isinya: tujuan proyek, apa yang dikerjakan
> hari ini beserta alasannya, metode, parameter, hasil pengukuran, asumsi, dan
> pekerjaan yang belum selesai. Angka di sini berasal dari pengujian nyata di laptop
> pemilik proyek, kecuali disebut lain.

---

## 1. Ringkasan proyek

**Judul kerja:** Sistem lampu lalu lintas adaptif berbasis computer vision dan logika fuzzy.

**Masalah:** lampu lalu lintas *fixed-time* memberi durasi hijau sama walaupun
kepadatan tiap arah berbeda, sehingga arah yang padat menumpuk sementara arah yang
sepi mendapat hijau yang terbuang.

**Solusi:** kamera (di sini: rekaman video) dideteksi dengan YOLO untuk mengukur
kepadatan tiap arah dalam satuan SMP, lalu durasi hijau ditentukan secara adaptif
oleh pengendali **logika fuzzy Mamdani** (dibandingkan dengan pengendali
**proporsional** dan **fixed-time**). Dampaknya diukur dengan **model antrean**.

**Bentuk perangkat lunak:** aplikasi desktop Python (Tkinter), kode di folder `src/`
yang dipecah per modul (lihat Bagian 2). Jalankan: `python src/app_traffic.py`
(bisa dari folder mana pun). Skrip awal `src/tes.py` (YOLOv8n) sudah dihapus.

**Lingkup simulasi:** simpang dua fase (Arah A dan Arah B), masing-masing satu video.

---

## 2. Arsitektur akhir (alur data)

```
Video A ─┐                                   ┌─> Panel UI (lampu, hitung mundur, status)
Video B ─┼─> YOLO26n (OpenVINO, iGPU Intel) ─┤
         │   deteksi mobil/motor/bus/truk    ├─> Kepadatan SMP di zona (rata-rata jendela 5 s)
         │   hanya di dalam ZONA poligon     │        │
         │                                   │        v
         │                                   │   PENGENDALI (Fuzzy | Proporsional | Fixed-time)
         │                                   │        │  durasi hijau, dievaluasi ulang tiap 1 s
         │                                   │        v
         │                                   │   MODEL ANTREAN (tunda, panjang antrean)
         │                                   └─> Rekaman kepadatan (results/permintaan.csv)
         │                                                │
         └──────────── tombol "Evaluasi" ─────────────────┴─> putar ulang dengan 3 metode
                                                              -> tabel + grafik (results/)
```

Struktur kode (`src/`, dirapikan 10 Des 2026; perilaku & hasil evaluasi identik
dengan versi satu file sebelumnya — sudah diuji):

| File | Isi |
|---|---|
| `app_traffic.py` | pintu masuk (jalankan file ini) |
| `konfigurasi.py` | konstanta, emp SMP, parameter bawaan, warna |
| `sumber.py` | file video / kamera langsung (`SumberLive`), simpan/muat zona |
| `deteksi.py` | `Detektor`: YOLO di **proses terpisah** (satu per arah); OpenVINO GPU → OpenVINO CPU → PyTorch CPU |
| `arah.py` | `Arah`: pemutar + thread deteksi + SMP di zona + jendela kepadatan; `PelacakTampil`: pelacak **khusus tampilan** (tidak memengaruhi hitungan) |
| `pengendali.py` | `PengendaliFuzzy` (Mamdani, ditulis sendiri tanpa library), `hijau_proporsional`, `Pengendali` (fase lampu, perencanaan & evaluasi ulang hijau) |
| `antrean.py` | `ModelAntrean`, `simulasikan`, `evaluasi` (3 metode), `buat_grafik` |
| `mesin.py` | `Mesin`: menggabungkan dua arah + pengendali + model antrean, loop simulasi waktu nyata |
| `ui/app.py` | jendela utama |
| `ui/editor_zona.py` | editor zona poligon dengan mouse |
| `ui/info.py`, `ui/jendela.py` | jendela Info, Evaluasi, pilih Kamera, tooltip |

---

## 3. Kronologi pekerjaan hari ini (apa, mengapa, bukti)

### 3.1 Video diputar terus; lampu hanya simulasi
- **Sebelumnya:** video arah yang merah *dijeda*. Akibatnya kepadatan arah merah tidak
  pernah terukur (nilainya beku dari hijau terakhir).
- **Sekarang:** kedua video berjalan terus seperti dua kamera pemantau; lampu
  ditampilkan sebagai simulasi. Kepadatan kedua arah selalu terbaru.

### 3.2 Pengendali dibuat adaptif per pergantian lampu
- **Sebelumnya:** durasi hijau dihitung sekali per siklus 60 s → lambat bereaksi.
- **Sekarang:** durasi direncanakan **setiap kali lampu berganti**, lalu **dievaluasi
  ulang tiap 1 s** selama hijau (setelah hijau minimum): hijau bisa **dipotong** bila
  arah itu sudah lengang sementara arah lain menumpuk, atau **diperpanjang** bila arah
  lain sepi. Panjang siklus menjadi variabel. Perubahan < 1 s diabaikan (anti-goyang).
- Rumus proporsional juga diperbaiki (dulu memakai `kepadatan + 1` yang membuat
  pembagian cenderung rata).

### 3.3 Antarmuka dirombak
- Panel status (lampu, hitung mundur, status) dipindah **ke luar video** karena teks
  yang digambar di video mengecil pada video beresolusi tinggi.
- Kedua video ditampilkan dalam ukuran sama (16:9, letterbox), bingkai berwarna
  sesuai lampu, panel berukuran tetap (tidak melebar-menyempit).

### 3.4 Kinerja: video patah-patah
- **Diagnosis (diukur):** laptop tidak punya CUDA; YOLO di CPU ±139 ms/deteksi (imgsz 960),
  dua video sekaligus, dijalankan di loop yang sama dengan pemutaran video → video
  membeku ±280 ms tiap 3 frame.
- **Perbaikan bertahap:**
  1. deteksi dipisah dari pemutaran (thread, "selalu frame terbaru");
  2. masih tersendat karena **GIL Python** → YOLO dipindah ke **proses terpisah**
     (multiprocessing) → tampilan stabil **30 fps**.

### 3.5 Deteksi banyak yang terlewat → tracking diganti deteksi murni
- **Temuan (diukur, rata-rata kendaraan per frame):**

  | Video | imgsz | Kotak ber-ID tracker (ByteTrack) | Semua deteksi YOLO |
  |---|---|---|---|
  | video_uji | 640 | 5,3 | 21,9 |
  | video_uji | 960 | 9,4 | 31,1 |
  | video_uji3 | 640 | 2,2 | 5,6 |
  | video_uji3 | 960 | 4,2 | 7,4 |

  ByteTrack hanya mengeluarkan track yang sudah terkonfirmasi (ambang skor track baru
  0,25 sedangkan conf 0,2; perlu terlihat di beberapa deteksi), sehingga 60–75%
  kendaraan tidak terhitung.
- **Keputusan:** kepadatan hanya butuh **jumlah** kendaraan, bukan identitas → dipakai
  deteksi per frame (`predict`) tanpa tracking.

### 3.6 Kotak deteksi tertinggal dari kendaraan
- Tampilan video **ditunda 0,4–2 s (adaptif)** agar posisi kotak bisa diinterpolasi
  dari deteksi sebelum dan sesudahnya.
- Ditemukan & diperbaiki **bug**: cache pencocokan memakai `id()` objek Python yang bisa
  dipakai ulang → kotak kadang dipasangkan dengan deteksi yang salah.
- Dibuat **`PelacakTampil`** (prediksi kecepatan, toleran terhadap deteksi yang
  sesekali hilang).
- **Temuan kunci (diukur, kendaraan besar, persentase kotak yang meleset jauh):**

  | Laju deteksi | Tanpa interpolasi | Pelacak tampilan |
  |---|---|---|
  | 10 /detik | 12% | **4%** |
  | 7,5 /detik | 22% | 9% |
  | 5 /detik | 32% | 18% |
  | 3,3 /detik | 38% | 27% |

  Kesimpulan: yang menentukan adalah **laju deteksi**.

### 3.7 Akselerasi OpenVINO (Intel Core Ultra 7 155H, iGPU Intel Arc)
- Paket `openvino` dipasang di venv proyek; model diekspor otomatis ke
  `yolo26n_openvino_model/` (sekali saja).
- **Benchmark (imgsz 960, per deteksi):**

  | Backend | Waktu | Kendaraan terdeteksi |
  |---|---|---|
  | PyTorch CPU | 73 ms | 31,6 |
  | OpenVINO CPU | 65 ms | 31,6 |
  | **OpenVINO GPU (dipakai)** | **21 ms** | **31,6** |
  | OpenVINO NPU | 19 ms | 23,8 (berkurang → tidak dipakai) |

- Di aplikasi: laju deteksi naik dari ±4 menjadi **±12–16 deteksi/detik per arah**,
  dengan imgsz tetap 960.
- Alternatif yang ditolak: turun ke imgsz 640 kehilangan **24–31%** kendaraan di zona.

### 3.8 Zona deteksi (ROI) dengan mouse
- Setelah memilih video, editor zona terbuka: tarik titik sudut poligon, klik tepi
  untuk menambah titik, klik kanan untuk menghapus, slider untuk memilih frame latar.
  Zona disimpan per video di `zona.json`.
- Kendaraan dihitung bila **titik tengah-bawah kotak** (tempat ban menyentuh jalan)
  berada di dalam zona.
- Hanya area sekitar zona yang dikirim ke YOLO → objek tampak lebih besar (lebih
  akurat) dan lebih cepat. Contoh: video_uji3 dengan zona turun dari ±7–8 menjadi ±4
  kendaraan (motor di luar jalur tidak ikut terhitung).

### 3.9 Fitur AI & evaluasi (fitur utama untuk laporan)
1. **SMP (Satuan Mobil Penumpang)** — lihat Bagian 4.1.
2. **Pengendali logika fuzzy Mamdani** — lihat Bagian 4.2.
3. **Model antrean + evaluasi tiga metode** — lihat Bagian 4.4 dan 5.

### 3.10 Penyempurnaan UI
- Toolbar (Mulai, Jeda, Berhenti, Metode, Evaluasi, Info), pengaturan dikelompokkan
  (Lampu, Kepadatan, Deteksi, Model antrean) dengan tooltip, panel label–nilai.
- Pemilih **warna kotak deteksi** (berlaku langsung saat berjalan).
- Jendela **Info** 5 tab: Mulai cepat, Kepadatan & SMP, Metode, **Simulasi keputusan**
  (interaktif: geser kepadatan A dan B → lihat keputusan ketiga metode, derajat
  keanggotaan, aturan fuzzy aktif, kesimpulan), Evaluasi.
- (10 Des) Info diperinci: rumus lengkap tiap tahap (deteksi → SMP → kepadatan,
  fungsi keanggotaan sepotong-sepotong, 9 aturan, agregasi, centroid, algoritma
  evaluasi ulang, rumus model antrean per langkah + contoh angka). Tab Simulasi
  keputusan menampilkan perhitungan fuzzy LANGKAH 1–4 dengan angka asli
  (Σy·μ(y) / Σμ(y)). Bisa di-screenshot untuk laporan.

### 3.12 Estimasi emisi CO₂ & BBM terbuang (10 Des)
Tujuan: menunjukkan dampak lingkungan (lampu merah yang tidak sesuai → kendaraan
tertahan → BBM & CO₂ terbuang), bukan hanya tunda.
- **Komposisi kendaraan** (jumlah mobil/motor/bus/truk di zona, rata-rata jendela)
  kini ikut direkam di `permintaan.csv` (kolom `A_mobil … B_truk`). Rekaman lama
  (3 kolom) tetap bisa dievaluasi dengan komposisi asumsi 25/70/2/3 %.
- **Model antrean diperluas:** kendaraan dihitung *berhenti* bila datang saat arahnya
  merah/waktu hilang atau masih ada antrean. SMP diubah ke jumlah kendaraan per jenis:
  `kendaraan_j per SMP = n_j / Σ(n_k·emp_k)`.
- **BBM** = idle (kendaraan-detik × konsumsi idle) + berhenti × BBM per berhenti.
  BBM per berhenti dari fisika: `½mv² / (efisiensi × energi per liter)`, v = 40 km/jam
  (mobil ≈ 10,8 ml, motor 1,4 ml, bus 64 ml, truk 53 ml; konservatif).
- **CO₂** = BBM × faktor emisi (bensin 2,31; solar 2,68 kg/L). Konsumsi idle: mobil 0,8;
  motor 0,15; bus 2,5; truk 2,0 L/jam. SEMUA ASUMSI → kutip sumber di laporan
  (nilai di `src/konfigurasi.py`).
- Evaluasi menampilkan tabel "Dampak lingkungan" (kendaraan berhenti, BBM, CO₂,
  CO₂/jam) + grafik `grafik_emisi.png`; CSV evaluasi bertambah kolom.
- Metrik lama (tunda, antrean, dst.) diverifikasi **identik** dengan versi sebelumnya.
- **Temuan menarik (data sintetis 300 s):** Fuzzy terbaik untuk tunda (−36% vs fixed),
  tetapi untuk emisi hampir sama dengan proporsional (−10% vs −11%), karena fuzzy
  memakai lebih banyak fase pendek → lebih banyak kendaraan berhenti, dan biaya
  akselerasi ulang cukup besar. Ini bahan Pembahasan yang bagus (trade-off tunda vs
  jumlah berhenti); perlu dicek ulang dengan rekaman nyata.
- Cadangan sebelum fitur ini: `cadangan/src_sebelum_emisi/`.

### 3.11 Masukan kamera langsung (mode prototipe)
- Tiap arah bisa memakai **file video** (mode simulasi/rekaman) atau **kamera
  langsung**: webcam/USB (nomor 0, 1, …) atau kamera HP/IP lewat URL stream
  (mis. DroidCam / IP Webcam, http://… atau rtsp://…). Tombol `Kamera…` di tiap arah.
- Kamera dibaca di thread terpisah yang selalu menyimpan frame terbaru (tidak
  tertinggal); satu kamera boleh dipakai bersama untuk Arah A dan B (uji coba).
- Editor zona menampilkan gambar kamera secara langsung (bisa dibekukan); zona
  tersimpan per sumber. Bila kamera terputus > 5 s, simulasi berhenti dengan pesan.
- Teruji: webcam 1280×720 ±30 fps, ±20 deteksi/detik (OpenVINO GPU), campuran
  file + kamera juga berjalan. Rekaman kepadatan & evaluasi tetap sama.
- Catatan laporan: ini menunjukkan sistem siap dipakai dengan kamera nyata; lampu
  tetap simulasi (tidak mengendalikan lampu fisik).

### 3.13 Versi web untuk GitHub Pages (16 Des)
- Permintaan dosen: hasil akhir berupa web/mobile. Dipilih **web statis** di folder
  `docs/` (GitHub Pages, tanpa server). YOLO26n diekspor ke **ONNX** (`docs/model/
  yolo26n.onnx`, ±10 MB) dan dijalankan di browser pengguna dengan ONNX Runtime Web:
  **WebGPU** (GPU) bila tersedia, bila tidak **WASM** (CPU). Bisa dibuka di HP.
- Logika (fuzzy, pengendali, antrean, emisi, evaluasi) diterjemahkan ke JavaScript
  (`docs/js/logika.js`) dengan urutan operasi yang sama.
- Fitur sama dengan desktop: video file / kamera (getUserMedia), editor zona (mouse &
  sentuh, tersimpan di localStorage, bisa ekspor/impor termasuk `zona.json` desktop),
  panel lampu, tampilan tertunda + pelacak interpolasi, log, evaluasi 3 metode +
  dampak lingkungan, grafik interaktif (unduh PNG), unduh CSV, muat `permintaan.csv`
  desktop, halaman Info lengkap + simulasi keputusan. Kamera IP lewat URL tidak bisa di
  browser (aturan keamanan); di HP cukup buka situsnya langsung.
- **Bukti kesetaraan:**
  - logika JS vs Python pada data acak: identik (selisih relatif maks 2,3e-16);
  - deteksi browser (WASM) vs ONNX Python pada frame uji: 22/22 kotak (640 px) dan
    30/30 kotak (960 px) cocok;
  - `results/permintaan.csv` (96 s) dievaluasi di web → angka sama persis dengan
    `results/evaluasi.csv` desktop (mis. tunda gabungan 16,33 / 4,64 / 4,63; CO₂ per
    jam 199,23 / 127,44 / 129,67).
- Uji ujung-ke-ujung otomatis (Edge headless, WASM, video_uji ×2): berjalan tanpa
  error; ±160–320 ms/deteksi (CPU, satu thread), ±1,6–3 deteksi/detik per arah.
  Kecepatan WebGPU perlu dicoba di browser biasa (headless tidak punya GPU).
- Cara publikasi: lihat `README.md` (Settings → Pages → branch `main`, folder `/docs`).
  `.gitignore` mengecualikan venv, results, runs, cadangan, video (GitHub menolak file
  > 100 MB, video_uji3 110 MB).

---

## 4. Metode (untuk Bab Metodologi)

### 4.1 Pengukuran kepadatan
- Deteksi: **YOLO26n** (Ultralytics), kelas COCO mobil (2), motor (3), bus (5), truk (7);
  `conf = 0,2`, `iou = 0,7`, `imgsz = 960`.
- Konversi ke **SMP** dengan **emp** simpang bersinyal, pendekat terlindung
  (MKJI 1997; **nilai perlu dicek ulang terhadap PKJI 2023 sebelum dikutip**):

  | Jenis | emp |
  |---|---|
  | Mobil (kendaraan ringan) | 1,0 |
  | Bus, truk (kendaraan berat) | 1,3 |
  | Sepeda motor | 0,2 |

- **Kepadatan** = rata-rata SMP di zona selama **jendela 5 detik** terakhir.
- **Status:** LANCAR < 10 SMP ≤ PADAT < 20 SMP ≤ MACET (ambang dapat diatur;
  **belum dikalibrasi**).

### 4.2 Pengendali logika fuzzy (Mamdani)
- **Input 1:** kepadatan arah yang akan/sedang hijau. **Input 2:** kepadatan arah yang
  merah (menunggu). Satuan SMP. P = ambang padat (10), M = ambang macet (20):
  - rendah: 1 sampai 0,5P, turun linear ke 0 di P
  - sedang: segitiga (0,5P, P, M)
  - tinggi: naik linear P→M, 1 di atas M
- **Output:** durasi hijau, himpunan segitiga dengan puncak pendek = hijau min (8 s),
  sedang = tengah (21,5 s), panjang = hijau maks (35 s). Semesta output diperlebar
  setengah rentang di kedua sisi agar centroid bisa mencapai hijau min/maks, lalu hasil
  dipotong ke [8, 35] s.
  *(Catatan pengembangan: versi awal memakai bahu di tepi rentang sehingga centroid
  paling tinggi ±31 s; ini membuat fuzzy sedikit kalah dari proporsional. Setelah
  semesta diperlebar, fuzzy menjadi yang terbaik — lihat 5.1.)*
- **Basis aturan (9 aturan):**

  | Hijau \ Merah | rendah | sedang | tinggi |
  |---|---|---|---|
  | **rendah** | pendek | pendek | pendek |
  | **sedang** | panjang | sedang | pendek |
  | **tinggi** | panjang | panjang | sedang |

- **Inferensi:** AND = min, agregasi = max, **defuzzifikasi centroid** (numerik, 201 titik).
- Contoh keluaran (diuji): (hijau 30, merah 3) → 35 s; (30, 30) → 21,5 s;
  (3, 30) → 8 s; (3, 3) → 8 s; (12, 8) → 27,2 s; (15, 15) → 21,5 s.

### 4.3 Pembanding
- **Fixed-time:** hijau = (siklus − 2 × kuning) / 2 = (60 − 6) / 2 = **27 s** per arah.
- **Proporsional:** hijau_i = 54 × K_i / (K_A + K_B), dibatasi [8, 35] s.
- Fuzzy dan proporsional sama-sama memakai mekanisme perencanaan saat lampu berganti
  + evaluasi ulang tiap 1 s.

### 4.4 Model antrean (alat ukur evaluasi)
- Diperlukan karena video adalah rekaman: kendaraan di video tidak berhenti mengikuti
  lampu simulasi.
- Model fluida deterministik per arah (satuan SMP):
  - **Kedatangan:** q = kepadatan / waktu tempuh zona (relasi dasar arus q = k · v).
  - **Keberangkatan:** saat hijau/kuning dengan **arus jenuh S**, kecuali **2 s pertama
    hijau** (waktu hilang awal).
  - **Tunda rata-rata** = ∫ antrean dt / total kedatangan (**hukum Little**), s/SMP.
  - Metrik lain: antrean maksimum, sisa antrean akhir, SMP yang lewat, rata-rata hijau.
- **Prosedur evaluasi:** selama simulasi, kepadatan kedua arah direkam tiap 0,5 s
  (`results/permintaan.csv`). Tombol **Evaluasi** memutar ulang rekaman yang **sama
  persis** dengan ketiga metode (langkah 0,1 s, kode pengendali yang sama dengan
  aplikasi) → perbandingan adil. Ini perhitungan sungguhan, bukan angka tetap.

### 4.5 Parameter bawaan

| Kelompok | Parameter | Nilai |
|---|---|---|
| Lampu | siklus acuan / kuning / hijau min / hijau maks / evaluasi ulang | 60 / 3 / 8 / 35 / 1 s |
| Kepadatan | jendela / ambang padat / ambang macet | 5 s / 10 SMP / 20 SMP |
| Deteksi | model / imgsz / conf | YOLO26n / 960 / 0,2 |
| Model antrean | waktu tempuh zona / arus jenuh / waktu hilang awal | 10 s / 3 SMP/s / 2 s |

---

## 5. Hasil sementara

### 5.1 Evaluasi tiga metode (rekaman uji 90 s, dibuat oleh asisten)
Video: `video_uji.mp4` (jalan tol, Arah A) dan `video_uji3.mp4` (jalan kota, Arah B),
dengan zona uji. Kepadatan rata-rata: A **24,8 SMP**, B **4,1 SMP**. Arus jenuh 3 SMP/s.

| Metode | Tunda A (s/SMP) | Tunda B | **Tunda gabungan** | Hijau rata A / B |
|---|---|---|---|---|
| Fixed-time | 14,7 | 10,4 | **14,1** | 27 / 27 s |
| Proporsional | 6,2 | 17,1 | **7,7** | 35 / 10 s |
| **Fuzzy** | 5,0 | 18,5 | **7,0** | 35 / 8 s |

→ Fuzzy mengurangi tunda gabungan **±50%** dibanding fixed-time (proporsional ±45%).
Arah B (sepi) menunggu sedikit lebih lama — trade-off yang wajar.

**Uji sensitivitas arus jenuh (dijalankan SEBELUM perbaikan semesta output fuzzy):**

| Arus jenuh | Fixed-time | Proporsional | Fuzzy (versi lama) |
|---|---|---|---|
| 2 SMP/s | 21,4 | 16,7 | 18,0 |
| 3 SMP/s | 14,1 | 7,7 | 9,1 |
| 4 SMP/s | 12,5 | 5,4 | 6,3 |

Fixed-time selalu terburuk. Sensitivitas untuk fuzzy versi akhir **belum diulang**.

### 5.2 EKSPERIMEN UTAMA (data pemilik proyek — pakai ini di laporan)
Rekaman kepadatan **312 detik (±5,2 menit)**, mode live Fuzzy, parameter bawaan
(Bagian 4.5). Kepadatan rata-rata: **Arah A 12,5 SMP** (min 4,1 – maks 21,7; umumnya
PADAT), **Arah B 7,6 SMP** (min 2,5 – maks 12,2; umumnya LANCAR). Kepadatan kedua arah
berubah-ubah sepanjang waktu (bukan konstan).

| Metode | Tunda A (s/SMP) | Tunda B | **Tunda gabungan** | Antrean maks A / B (SMP) | Sisa antrean | SMP lewat | Hijau rata A / B | Jumlah fase |
|---|---|---|---|---|---|---|---|---|
| Fixed-time | 19,69 | 10,42 | **16,18** | 59,1 / 30,5 | 26,0 | 599,4 | 27,0 / 27,0 s | 11 |
| Proporsional | 8,70 | 18,99 | **12,59** | 40,4 / 42,9 | 29,3 | 596,1 | 34,7 / 20,6 s | 10 |
| **Fuzzy** | 7,05 | 15,76 | **10,35** | 29,2 / 40,6 | 21,4 | 604,0 | 27,1 / 16,7 s | 13 |

**Temuan:**
- Fuzzy menurunkan tunda gabungan **36%** dibanding fixed-time dan **18%** dibanding
  proporsional; proporsional menurunkan 22% dibanding fixed-time.
- Arah A (padat): tunda turun dari 19,7 → 7,1 s/SMP (**−64%**), antrean maksimum turun
  dari 59,1 → 29,2 SMP (**−51%**).
- Trade-off: Arah B (lebih sepi) menunggu lebih lama (10,4 → 15,8 s/SMP) karena
  fixed-time memberi B hijau 27 s yang sebagian terbuang. Secara total tetap lebih baik.
- Fuzzy juga paling sedikit menyisakan antrean di akhir (21,4 SMP) dan meloloskan
  kendaraan paling banyak (604 SMP) — tidak sekadar memindahkan tunda.
- Fuzzy memakai fase lebih pendek dan lebih sering (13 fase vs 10–11): bereaksi lebih
  cepat terhadap perubahan kepadatan, sehingga tidak ada arah yang merah terlalu lama.
- Log `fase_hijau.csv` menunjukkan durasi hijau disesuaikan berkali-kali dalam satu fase
  (mis. fase 1: rencana awal 19,7 s → aktual 30,4 s karena Arah A makin padat);
  bukti mekanisme evaluasi ulang bekerja.
- Grafik `grafik_antrean.png`: puncak antrean Arah A fixed-time (biru) ±55–59 SMP
  berulang, fuzzy ±20–29 SMP.

**Uji sensitivitas (rekaman yang sama, tunda gabungan s/SMP; fuzzy versi akhir):**

| Variasi | Fixed-time | Proporsional | Fuzzy | Fuzzy vs fixed |
|---|---|---|---|---|
| arus jenuh 2 SMP/s | 38,67 | 28,94 | **28,38** | −27% |
| arus jenuh 3 SMP/s (bawaan) | 16,18 | 12,59 | **10,35** | −36% |
| arus jenuh 4 SMP/s | 12,05 | 10,48 | **8,43** | −30% |
| tempuh zona 7 s | 35,91 | 25,03 | **22,88** | −36% |
| tempuh zona 15 s | 11,48 | 9,83 | **7,96** | −31% |

→ **Urutan metode tidak berubah di semua variasi: Fuzzy < Proporsional < Fixed-time.**
Angka absolut sangat bergantung pada asumsi (kondisi jenuh, arus jenuh 2, semua tunda
besar dan selisih fuzzy–proporsional tinggal 2%), tetapi kesimpulan perbandingannya
kokoh.

*(Catatan: video yang dipakai pada eksperimen ini perlu disebutkan di laporan oleh
pemilik proyek; zona tersimpan di `zona.json`.)*

### 5.3 Kinerja sistem
- Tampilan 30 fps; deteksi ±12–16 kali/detik per arah (OpenVINO GPU, imgsz 960).
- Laptop: Intel Core Ultra 7 155H, tanpa GPU NVIDIA.

---

## 6. Asumsi & keterbatasan (untuk Bab Pembahasan)
1. **Antrean adalah hasil model, bukan pengamatan.** Video tidak bereaksi terhadap lampu.
2. Kedatangan diperkirakan dari kepadatan (q = N / T), bukan dihitung per kendaraan.
3. Waktu tempuh zona, arus jenuh, dan waktu hilang adalah **asumsi**; angka absolut
   bergantung padanya, yang bermakna adalah **perbandingan antar metode**.
4. Video uji bukan rekaman simpang sungguhan (video_uji adalah jalan tol).
5. Hanya dua fase; tidak ada belok kanan, pejalan kaki, atau koordinasi antar-simpang.
6. Ambang padat/macet belum dikalibrasi; nilai emp perlu dicek ke PKJI 2023.
7. YOLO26n pra-latih COCO (tidak dilatih ulang untuk kendaraan Indonesia); akurasi
   deteksi belum diukur dengan data berlabel (precision/recall).
8. Pengendali melihat kepadatan di zona, bukan panjang antrean sebenarnya.
9. Simulator sederhana; penelitian serius biasanya memakai simulator mikroskopik
   (mis. SUMO).

---

## 7. Yang perlu dilakukan sebelum/selama menulis laporan
1. ~~Jalankan eksperimen utama ≥ 5 menit~~ — **SELESAI** (312 s, lihat 5.2).
2. ~~Uji sensitivitas~~ — **SELESAI** (arus jenuh 2/3/4, tempuh zona 7/10/15; lihat 5.2).
   Opsional: rekaman lebih panjang (10 menit) atau video lain untuk memperkuat.
3. **Kalibrasi ambang** padat/macet (SMP) dari rekaman; catat alasannya.
4. Verifikasi nilai emp terhadap **PKJI 2023**.
5. (Opsional) Ukur akurasi deteksi: label 30–50 frame, hitung precision/recall/MAE.
6. Coba versi web di Chrome/Edge biasa (WebGPU) dan di HP; catat ms/deteksi untuk laporan.

---

## 8. Berkas keluaran (folder `results/`)
| Berkas | Isi |
|---|---|
| `permintaan.csv` | rekaman kepadatan A & B tiap 0,5 s (bahan evaluasi) |
| `evaluasi.csv` | metrik tiga metode |
| `grafik_tunda.png` | batang rata-rata tunda per arah & gabungan |
| `grafik_antrean.png` | panjang antrean terhadap waktu, per arah, tiga metode |
| `fuzzy_keanggotaan.png` | fungsi keanggotaan input & output fuzzy |
| `fase_hijau.csv` | log setiap fase hijau (rencana, aktual, penyesuaian, kepadatan) |

Berkas lain: `zona.json` (zona per video), `yolo26n_openvino_model/` (model OpenVINO).

---

## 9. Saran kerangka laporan
1. Pendahuluan — latar belakang, rumusan masalah, tujuan, batasan.
2. Tinjauan pustaka — lampu fixed-time vs adaptif, YOLO, SMP (MKJI/PKJI), logika fuzzy
   Mamdani, teori antrean & hukum Little.
3. Metodologi — Bagian 2 & 4 dokumen ini (arsitektur, deteksi, SMP, fuzzy, pembanding,
   model antrean, prosedur evaluasi, parameter).
4. Implementasi — aplikasi, zona, optimasi kinerja (3.4–3.7 sebagai cerita rekayasa:
   masalah → diagnosis terukur → solusi).
5. Hasil & pembahasan — tabel/grafik evaluasi, sensitivitas, contoh keputusan fuzzy
   (tab Simulasi keputusan), keterbatasan (Bagian 6).
6. Kesimpulan & saran — mis. kalibrasi, simpang 4 arah, reinforcement learning,
   simulator SUMO, pelatihan ulang model untuk kendaraan lokal.
