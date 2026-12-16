// Satu arah persimpangan: sumber video/kamera, deteksi pada zona, kepadatan,
// dan tampilan tertunda + pelacak (terjemahan src/arah.py).
import { EMP, JENIS } from "./logika.js";

export const TUNDA_MIN = 0.4, TUNDA_AWAL = 0.8, TUNDA_MAKS = 2.0;
const LEBAR_SIMPAN = 640;        // lebar frame yang disimpan untuk tampilan tertunda

const pusat = (b) => [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2];

/** Pelacak ringan KHUSUS TAMPILAN (tidak memengaruhi hitungan kepadatan).
 *  Deteksi baru dicocokkan dengan posisi prediksi tiap jejak; karena tampilan
 *  ditunda, kotak pada frame yang tampil bisa diinterpolasi. */
export class PelacakTampil {
  static HILANG_MAKS = 2;
  static AMBANG = 0.8;
  static AMBANG_BARU = 1.6;

  constructor(horizon) {
    this.horizon = horizon;
    this.jejak = new Map();      // id -> {obs: [[t, kotak4, label, dalam]], v: [vx, vy], hilang}
    this.waktuDet = [];
    this._id = 0;
  }

  _prediksi(j, t) {
    const [t0, b] = j.obs[j.obs.length - 1];
    const dx = j.v[0] * (t - t0), dy = j.v[1] * (t - t0);
    return [b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy];
  }

  tambah(t, kotak) {
    this.waktuDet.push(t);
    const aktif = [...this.jejak.keys()];
    const calon = [];
    for (const k of aktif) {
      const j = this.jejak.get(k);
      const pb = this._prediksi(j, t), pc = pusat(pb);
      kotak.forEach((d, n) => {
        const dc = pusat(d);
        const ukuran = Math.max(pb[2] - pb[0], pb[3] - pb[1], d[2] - d[0], d[3] - d[1], 1.0);
        let jarak = Math.hypot(pc[0] - dc[0], pc[1] - dc[1]) / ukuran;
        if (j.obs[j.obs.length - 1][2] !== d[4]) jarak += 0.3;    // kelas bisa berkedip
        if (jarak < (j.obs.length > 1 ? PelacakTampil.AMBANG : PelacakTampil.AMBANG_BARU))
          calon.push([jarak, k, n]);
      });
    }
    calon.sort((a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2]);
    const pakaiJ = new Set(), pakaiD = new Set();
    for (const [, k, n] of calon) {                  // pasangan terdekat lebih dulu
      if (pakaiJ.has(k) || pakaiD.has(n)) continue;
      pakaiJ.add(k); pakaiD.add(n);
      const j = this.jejak.get(k), d = kotak[n];
      const [t0, b0] = j.obs[j.obs.length - 1];
      if (t > t0) {
        const c0 = pusat(b0), c1 = pusat(d);
        const v = [(c1[0] - c0[0]) / (t - t0), (c1[1] - c0[1]) / (t - t0)];
        j.v = [0.6 * v[0] + 0.4 * j.v[0], 0.6 * v[1] + 0.4 * j.v[1]];
      }
      j.obs.push([t, d.slice(0, 4), d[4], d[5]]);
      j.hilang = 0;
    }
    for (const k of aktif) if (!pakaiJ.has(k)) this.jejak.get(k).hilang += 1;
    kotak.forEach((d, n) => {
      if (!pakaiD.has(n))
        this.jejak.set(++this._id, { obs: [[t, d.slice(0, 4), d[4], d[5]]], v: [0, 0], hilang: 0 });
    });
    while (this.waktuDet.length && t - this.waktuDet[0] > this.horizon) this.waktuDet.shift();
    for (const [k, j] of this.jejak) {
      j.obs = j.obs.filter((o) => t - o[0] <= this.horizon);
      if (!j.obs.length || (j.hilang > PelacakTampil.HILANG_MAKS && t - j.obs[j.obs.length - 1][0] > 1.0))
        this.jejak.delete(k);
    }
  }

  /** Kotak semua kendaraan pada waktu tf -> [kotak, sudah ada deteksi sesudah tf?] */
  kotakPada(tf) {
    const w = this.waktuDet;
    if (!w.length) return [[], false];
    const adaSesudah = w[w.length - 1] > tf;
    const sel = w.slice(1).map((b, i) => b - w[i]).sort((a, b) => a - b);
    const selang = sel.length ? sel[Math.floor(sel.length / 2)] : 0.3;   // median selang
    const hasil = [];
    for (const j of this.jejak.values()) {
      let o1 = null, o2 = null;
      for (const o of j.obs) {
        if (o[0] <= tf + 1e-9) o1 = o;
        else { o2 = o; break; }
      }
      if (o1 && o2) {                                // interpolasi
        if (o2[0] - o1[0] > 3.5 * selang) continue;
        const f = (tf - o1[0]) / (o2[0] - o1[0]);
        const b = [0, 1, 2, 3].map((k) => o1[1][k] + (o2[1][k] - o1[1][k]) * f);
        const o = f < 0.5 ? o1 : o2;
        hasil.push([...b, o[2], o[3]]);
      } else if (o1) {                               // ekstrapolasi gerak
        const umur = tf - o1[0];
        if ((adaSesudah && umur > 0.5 * selang) || umur > 2.0 * selang) continue;
        const dx = j.v[0] * umur, dy = j.v[1] * umur, b = o1[1];
        hasil.push([b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy, o1[2], o1[3]]);
      } else if (o2 && o2[0] - tf <= 0.5 * selang) { // kendaraan baru muncul
        hasil.push([...o2[1], o2[2], o2[3]]);
      }
    }
    return [hasil, adaSesudah];
  }
}

/** Titik di dalam poligon (ray casting). */
export function dalamPoligon(x, y, poli) {
  let dalam = false;
  for (let i = 0, j = poli.length - 1; i < poli.length; j = i++) {
    const [xi, yi] = poli[i], [xj, yj] = poli[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) dalam = !dalam;
  }
  return dalam;
}

/** Satu arah. `video` sudah siap diputar (file atau kamera). */
export class Arah {
  constructor(video, p, zona, live) {
    this.video = video;
    this.p = p;
    this.live = live;
    const w = video.videoWidth, h = video.videoHeight;
    this.ukuran = [w, h];
    this.count = 0; this.smp = 0;
    this.win = [];               // [waktu, SMP, jumlah per jenis]
    this.riwayat = [];           // waktu deteksi (untuk mengatur tunda)
    this.frames = [];            // [waktu, ImageBitmap] untuk tampilan tertunda
    this.pelacak = new PelacakTampil(TUNDA_MAKS + 2.0);
    this.durDet = [];
    this.tunda = TUNDA_AWAL;
    this._lag = [];
    this.nTampil = 0; this.nInterp = 0;
    this.skala = Math.min(1, LEBAR_SIMPAN / w);
    this.ukuranKecil = [Math.max(1, Math.round(w * this.skala)), Math.max(1, Math.round(h * this.skala))];
    if (zona && zona.length >= 3) {
      this.poli = zona;
      const xs = zona.map((q) => q[0]), ys = zona.map((q) => q[1]);
      const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
      const m = 0.05 * Math.max(x1 - x0, y1 - y0);
      const a = Math.trunc(Math.max(0, x0 - m)), b = Math.trunc(Math.max(0, y0 - m));
      const c = Math.trunc(Math.min(w, x1 + m)), d = Math.trunc(Math.min(h, y1 + m));
      this.potong = { x: a, y: b, w: c - a, h: d - b };
    } else {
      this.poli = null;
      this.potong = { x: 0, y: 0, w, h };
    }
  }

  // ---- deteksi ----
  async deteksi(det, waktu) {
    const mulai = performance.now();
    const hasil = await det.deteksi(this.video, this.potong, this.p.imgsz, this.p.conf);
    const kotak = hasil.map(([a, b, c, d, lab]) =>
      [a, b, c, d, lab, !this.poli || dalamPoligon((a + c) / 2, d, this.poli)]);  // titik tengah-bawah
    const diZona = kotak.filter((k) => k[5]);
    const smp = diZona.reduce((s, k) => s + EMP[k[4]], 0);
    this.durDet.push((performance.now() - mulai) / 1000);
    this.count = diZona.length; this.smp = smp;
    this.win.push([waktu, smp, JENIS.map((j) => diZona.filter((k) => k[4] === j).length)]);
    this.riwayat.push(waktu);
    while (this.riwayat.length && waktu - this.riwayat[0] > TUNDA_MAKS + 2.0) this.riwayat.shift();
    this.pelacak.tambah(waktu, kotak);
  }

  _pangkas(t) {
    while (this.win.length && t - this.win[0][0] > this.p.jendela) this.win.shift();
  }

  /** Kepadatan = rata-rata SMP di zona selama jendela waktu terakhir. */
  rata2(t) {
    this._pangkas(t);
    return this.win.length ? this.win.reduce((s, w) => s + w[1], 0) / this.win.length : 0.0;
  }

  /** Rata-rata jumlah kendaraan per jenis (urutan JENIS) dalam jendela. */
  komposisi(t) {
    this._pangkas(t);
    const n = Math.max(this.win.length, 1);
    return JENIS.map((_, k) => this.win.reduce((s, w) => s + w[2][k], 0) / n);
  }

  // ---- tampilan ----
  async simpanFrame(t) {
    try {
      const bmp = await createImageBitmap(this.video, {
        resizeWidth: this.ukuranKecil[0], resizeHeight: this.ukuranKecil[1], resizeQuality: "low" });
      this.frames.push([t, bmp]);
      this.frames.sort((a, b) => a[0] - b[0]);
      const tAkhir = this.frames[this.frames.length - 1][0];
      while (this.frames.length > 1 && tAkhir - this.frames[0][0] > TUNDA_MAKS + 0.5)
        this.frames.shift()[1].close();
    } catch { /* frame belum siap */ }
  }

  _aturTunda(t) {
    if (!this.riwayat.length) return;
    this._lag.push([t, t - this.riwayat[this.riwayat.length - 1]]);
    while (this._lag.length && t - this._lag[0][0] > 2.0) this._lag.shift();
    const target = Math.min(TUNDA_MAKS, Math.max(TUNDA_MIN, Math.max(...this._lag.map((l) => l[1])) + 0.12));
    this.tunda += Math.max(-0.004, Math.min(0.02, target - this.tunda));
  }

  /** [frame tertunda (ImageBitmap) atau null, kotak untuk frame itu (koordinat asli)] */
  tampil(t) {
    if (!this.frames.length) return [null, []];
    this._aturTunda(t);
    const target = t - this.tunda;
    let [tf, img] = this.frames[0];
    for (const [w, fr] of this.frames) {
      if (w > target + 1e-9) break;
      tf = w; img = fr;
    }
    const [kotak, interp] = this.pelacak.kotakPada(tf);
    this.nTampil += 1;
    this.nInterp += interp ? 1 : 0;
    return [img, kotak];
  }

  tutup() {
    for (const [, b] of this.frames) b.close();
    this.frames = [];
  }
}
