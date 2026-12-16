// Mesin simulasi: dua arah + pengendali lampu + model antrean, mengikuti jam
// dinding (waktu simulasi = waktu nyata). Terjemahan src/mesin.py.
import { ModelAntrean, NAMA_ARAH, Pengendali, statusDari } from "./logika.js";

const DT = 1 / 30;               // langkah simulasi (detik)

export class Mesin {
  constructor(p, arah, det) {
    this.p = p;
    this.arah = arah;
    this.det = det;
    this.t = 0.0;
    this.ctl = new Pengendali(p, () => this.arah.map((a) => a.rata2(this.t)));
    this.antrean = new ModelAntrean(p);
    this.permintaan = [];        // [waktu, kepadatan A, B, komposisi A, B] tiap 0,5 s
    this.barisFase = [];         // baris CSV fase hijau
    this.teks = [];
    this.henti = false;
    this.jeda = false;
    this._ambilPesan();
  }

  _ambilPesan() {
    for (const [baris, teks] of this.ctl.pesan) {
      if (baris) this.barisFase.push(baris);
      this.teks.push(teks);
    }
    this.ctl.pesan.length = 0;
  }

  ambilTeks() {
    const t = this.teks;
    this.teks = [];
    return t;
  }

  langkah() {
    this.t += DT;
    this.ctl.tick(DT);
    const d = this.arah.map((a) => a.rata2(this.t));
    const komp = this.arah.map((a) => a.komposisi(this.t));
    this.antrean.tick(DT, d, this.ctl, komp);
    const akhir = this.permintaan[this.permintaan.length - 1];
    if (!akhir || this.t - akhir[0] >= 0.5 - 1e-9)
      this.permintaan.push([Math.round(this.t * 100) / 100, d[0], d[1], ...komp[0], ...komp[1]]);
    this._ambilPesan();
  }

  /** Maju sampai waktu simulasi `target`. */
  majuSampai(target) {
    while (this.t + DT <= target + 1e-9) this.langkah();
  }

  /** Deteksi bergantian untuk kedua arah memakai satu model (berjalan di latar). */
  async loopDeteksi(galat) {
    let i = 0;
    while (!this.henti) {
      if (this.jeda) { await new Promise((r) => setTimeout(r, 50)); continue; }
      try {
        await this.arah[i].deteksi(this.det, this.t);
      } catch (e) {
        galat(e);
        await new Promise((r) => setTimeout(r, 200));
      }
      i = 1 - i;
      await new Promise((r) => setTimeout(r, 0));   // beri giliran ke tampilan
    }
  }

  keadaan(i) {
    const a = this.arah[i], c = this.ctl;
    const r2 = a.rata2(this.t), lampu = c.lampu(i);
    return { lampu, sisa: c.hitungMundur(i), count: a.count, smp: a.smp, rata2: r2,
             status: statusDari(r2, this.p), antrean: this.antrean.antrean[i],
             target: lampu === "hijau" ? c.target : null };
  }

  info() {
    const c = this.ctl;
    const fase = c.kuning ? `${NAMA_ARAH[c.fase]} kuning`
      : `${NAMA_ARAH[c.fase]} hijau ${c.tHijau.toFixed(0)}/${c.target.toFixed(0)} s`;
    const m = Math.floor(this.t / 60), d = Math.floor(this.t % 60);
    return `Siklus ${c.siklus} · ${fase} · ${String(m).padStart(2, "0")}:${String(d).padStart(2, "0")}`;
  }

  ringkasan() {
    const bagian = this.arah.map((a, k) => {
      if (!a.durDet.length) return null;
      const ms = 1000 * a.durDet.reduce((s, x) => s + x, 0) / a.durDet.length;
      const laju = a.durDet.length / Math.max(this.t, 1e-6);
      const interp = 100 * a.nInterp / Math.max(a.nTampil, 1);
      return `${NAMA_ARAH[k]}: ${ms.toFixed(0)} ms/deteksi, ${laju.toFixed(1)} deteksi/detik, ` +
        `kotak terinterpolasi ${interp.toFixed(0)}%, tunda tampil ${a.tunda.toFixed(2)} s`;
    }).filter(Boolean);
    const h = this.antrean.hasil();
    return `Kecepatan deteksi (${this.det.backend}) -> ${bagian.join("; ")}\n` +
      `Antrean simulasi (${this.p.mode}, ${this.t.toFixed(0)} s): rata-rata tunda ` +
      `A ${h.A.tunda.toFixed(1)} s/SMP, B ${h.B.tunda.toFixed(1)} s/SMP, gabungan ` +
      `${h.total.tunda.toFixed(1)} s/SMP; antrean maks A ${h.A.antrean_maks.toFixed(1)}, ` +
      `B ${h.B.antrean_maks.toFixed(1)} SMP; estimasi CO2 ${h.total.co2.toFixed(2)} kg ` +
      `(${h.total.berhenti.toFixed(0)} kendaraan berhenti)`;
  }

  tutup() {
    this.henti = true;
    for (const a of this.arah) a.tutup();
  }
}
