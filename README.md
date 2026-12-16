# Traffic AI — Lampu Lalu Lintas Adaptif

Prototipe sekaligus simulasi lampu lalu lintas yang durasi hijaunya menyesuaikan kepadatan
kendaraan. Kendaraan dideteksi dengan **YOLO26n**, kepadatan dihitung dalam **SMP**
(MKJI 1997 / PKJI 2023), lalu durasi hijau ditentukan dengan **logika fuzzy Mamdani**.
Sebagai pembanding tersedia metode **Proporsional** dan **Fixed-time**. Dampaknya diukur dengan
model antrean (tunda, panjang antrean) dan estimasi emisi CO₂ kendaraan yang tertahan.

Ada dua versi dengan logika yang sama:

| Versi | Folder | Jalan di |
|---|---|---|
| **Web** | `docs/` | Browser (Chrome/Edge/Firefox/Safari, laptop atau HP). Deteksi berjalan di perangkat pengguna lewat ONNX Runtime Web (WebGPU bila ada, bila tidak WASM/CPU). Tanpa server. |
| Desktop | `src/` | Python + Tkinter, deteksi lewat OpenVINO/PyTorch. |

## Versi web

### Fitur
- Sumber video: file rekaman dari perangkat, atau kamera (webcam / kamera HP). Satu kamera boleh
  dipakai untuk kedua arah.
- Editor zona hitung (poligon) dengan mouse atau sentuhan; zona disimpan di browser dan bisa
  diekspor/diimpor (termasuk `zona.json` dari versi desktop).
- Panel lampu dengan hitung mundur, status LANCAR/PADAT/MACET, kepadatan, antrean, rencana hijau.
- Evaluasi tiga metode pada rekaman yang sama: tabel tunda & antrean, dampak lingkungan
  (kendaraan berhenti, BBM, CO₂), grafik interaktif, unduh CSV & PNG.
- Rekaman `permintaan.csv` dari versi desktop bisa dimuat dan dievaluasi di web (hasilnya identik).
- Halaman Info berisi penjelasan rumus langkah demi langkah dan simulasi keputusan interaktif.

### Menjalankan di komputer sendiri
Halaman harus dibuka lewat server (bukan klik ganda `index.html`), karena memakai ES module dan
memuat model:

```bash
cd docs
python -m http.server 8000
```

Lalu buka <http://localhost:8000>. Kamera hanya bisa dipakai di `localhost` atau `https`.
Untuk mencoba tanpa kamera, pakai video contoh `videos/video_uji.mp4` (unduh dari repo ini) untuk
kedua arah.

### Publikasi ke GitHub Pages
1. Push repo ini ke GitHub.
2. Di repo: **Settings → Pages → Build and deployment → Source: Deploy from a branch**.
3. Pilih branch `main` dan folder **`/docs`**, lalu **Save**.
4. Setelah 1–2 menit situs tersedia di `https://<username>.github.io/<nama-repo>/`.

Catatan:
- Model `docs/model/yolo26n.onnx` (±10 MB) diunduh browser saat pertama kali menekan Mulai, lalu
  disimpan di cache browser.
- ONNX Runtime Web dimuat dari CDN jsDelivr, jadi perlu koneksi internet saat pertama kali.
- GitHub Pages tidak mengaktifkan *cross-origin isolation*, jadi mode WASM berjalan satu thread.
  Di laptop/HP dengan WebGPU (Chrome/Edge terbaru), deteksi jauh lebih cepat.
- Video dan kamera diproses di browser pengguna dan tidak diunggah ke mana pun.

### Publikasi ke Vercel (disarankan, deteksi CPU ±3× lebih cepat)
1. Push repo ini ke GitHub.
2. Di <https://vercel.com> → **Add New → Project** → impor repo ini.
3. **Root Directory: `docs`**, Framework Preset: **Other**, Build Command dan Output Directory
   dikosongkan → **Deploy**.

`docs/vercel.json` mengirim header *cross-origin isolation* (COOP/COEP), sehingga mode WASM bisa
memakai beberapa thread. Hasil uji pada laptop yang sama: ±90 ms/deteksi dengan header (seperti di Vercel)
vs ±270 ms tanpa header (seperti di GitHub Pages). WebGPU tidak terpengaruh.

### Struktur `docs/`
```
index.html          halaman utama
css/gaya.css        tampilan (responsif untuk HP)
js/logika.js        konstanta, fuzzy, pengendali lampu, model antrean & emisi, evaluasi
js/deteksi.js       YOLO26n di browser (praproses & NMS seperti Ultralytics)
js/arah.js          satu arah: deteksi di zona, kepadatan, tampilan tertunda + pelacak
js/mesin.js         simulasi waktu nyata (dua arah + pengendali + antrean)
js/zona.js          editor zona
js/grafik.js        grafik kanvas
js/info.js          halaman Info
js/app.js           antarmuka
model/yolo26n.onnx  model deteksi
vercel.json         header untuk Vercel (diabaikan GitHub Pages)
```

## Versi desktop

```bash
python -m venv venv
venv\Scripts\pip install ultralytics openvino opencv-python pillow matplotlib
venv\Scripts\python src\app_traffic.py
```

Hasil (log fase hijau, rekaman kepadatan, evaluasi, grafik) disimpan di `results/`.

## Pengujian
Folder `tes_web/` berisi halaman uji yang membandingkan hasil versi web dengan versi Python:
`uji_logika.html` (fuzzy, pengendali, antrean, evaluasi) dan `uji_deteksi.html` (kotak deteksi
YOLO di browser vs ONNX di Python). Buka lewat server dari folder akar repo, misalnya
<http://localhost:8000/tes_web/uji_logika.html>.
