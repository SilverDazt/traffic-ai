// Logika inti (tanpa tampilan): konstanta, fuzzy Mamdani, pengendali lampu,
// model antrean + emisi, dan evaluasi tiga metode.
// Ini terjemahan langsung dari versi Python (src/konfigurasi.py, pengendali.py,
// antrean.py); urutan operasinya dijaga sama agar hasil angkanya identik.

// ---------------- konstanta ----------------
export const KELAS = { 2: "mobil", 3: "motor", 5: "bus", 7: "truk" };   // kelas COCO
export const EMP = { mobil: 1.0, motor: 0.15, bus: 1.3, truk: 1.3 };      // PKJI 2023 (MKJI 1997: motor 0,2)
export const JENIS = ["mobil", "motor", "bus", "truk"];
export const MODE = ["Fuzzy", "Proporsional", "Fixed-time"];
export const URUTAN_EVAL = ["Fixed-time", "Proporsional", "Fuzzy"];
export const NAMA_ARAH = ["Arah A", "Arah B"];
export const HILANG_AWAL = 2.0;
export const PARAMETER_AWAL = {
  siklus: 60, kuning: 3, hmin: 8, hmax: 35, evaluasi: 1, jendela: 5,
  ambang_padat: 10, ambang_macet: 20, imgsz: 640, conf: 0.2, t_zona: 10, arus_jenuh: 3,
};

// Estimasi emisi (ASUMSI, kisaran umum literatur; kutip sumbernya di laporan)
export const JENIS_BBM = { mobil: "bensin", motor: "bensin", bus: "solar", truk: "solar" };
export const IDLE_L_PER_JAM = { mobil: 0.8, motor: 0.15, bus: 2.5, truk: 2.0 };
export const CO2_KG_PER_L = { bensin: 2.35, solar: 2.69 };   // US EPA: 8.887 / 10.180 g per galon
export const MASSA_KG = { mobil: 1200, motor: 150, bus: 12000, truk: 10000 };
export const KECEPATAN_KMJ = 40;
export const EFISIENSI = { bensin: 0.20, solar: 0.30 };
export const ENERGI_MJ_PER_L = { bensin: 34.2, solar: 38.6 };
// BBM ekstra tiap berhenti = ½·m·v² / (efisiensi × energi per liter)
export const BBM_PER_BERHENTI_L = Object.fromEntries(JENIS.map((j) => [j,
  0.5 * MASSA_KG[j] * (KECEPATAN_KMJ / 3.6) ** 2
  / (EFISIENSI[JENIS_BBM[j]] * ENERGI_MJ_PER_L[JENIS_BBM[j]] * 1e6)]));
export const KOMPOSISI_AWAL = { mobil: 25, motor: 70, bus: 2, truk: 3 };   // % jumlah

export function statusDari(kepadatan, p) {
  if (kepadatan >= p.ambang_macet) return "macet";
  if (kepadatan >= p.ambang_padat) return "padat";
  return "lancar";
}

const jumlahkan = (xs) => xs.reduce((a, b) => a + b, 0);

// ---------------- fuzzy Mamdani ----------------
const turun = (x, a, b) => (x <= a ? 1.0 : x >= b ? 0.0 : (b - x) / (b - a));
const naik = (x, a, b) => (x <= a ? 0.0 : x >= b ? 1.0 : (x - a) / (b - a));
function segitiga(x, a, b, c) {
  const kiri = b > a ? (x - a) / (b - a) : 1.0;
  const kanan = c > b ? (c - x) / (c - b) : 1.0;
  return Math.max(0.0, Math.min(kiri, kanan));
}

export class PengendaliFuzzy {
  static ATURAN = [   // [kepadatan hijau, kepadatan merah, durasi hijau]
    ["rendah", "rendah", "pendek"],
    ["rendah", "sedang", "pendek"],
    ["rendah", "tinggi", "pendek"],
    ["sedang", "rendah", "panjang"],
    ["sedang", "sedang", "sedang"],
    ["sedang", "tinggi", "pendek"],
    ["tinggi", "rendah", "panjang"],
    ["tinggi", "sedang", "panjang"],
    ["tinggi", "tinggi", "sedang"],
  ];
  static N_TITIK = 201;

  constructor(p) { this.p = p; }

  kepadatan(x) {
    const P = this.p.ambang_padat, M = this.p.ambang_macet;
    return { rendah: turun(x, 0.5 * P, P), sedang: segitiga(x, 0.5 * P, P, M), tinggi: naik(x, P, M) };
  }

  durasi(y) {
    const lo = this.p.hmin, hi = this.p.hmax;
    const mid = (lo + hi) / 2, w = (hi - lo) / 2;
    return { pendek: segitiga(y, lo - w, lo, mid), sedang: segitiga(y, lo, mid, hi),
             panjang: segitiga(y, mid, hi, hi + w) };
  }

  /** Semua langkah perhitungan (dipakai juga untuk penjelasan di halaman Info). */
  rinci(kHijau, kMerah) {
    const mg = this.kepadatan(kHijau), mr = this.kepadatan(kMerah);
    const aturan = PengendaliFuzzy.ATURAN.map(([g, r, o]) => [g, r, o, mg[g], mr[r], Math.min(mg[g], mr[r])]);
    const kuat = {};
    for (const o of ["pendek", "sedang", "panjang"]) {
      const ws = aturan.filter((a) => a[2] === o).map((a) => a[5]);
      kuat[o] = ws.length ? Math.max(...ws) : 0.0;
    }
    const lo = this.p.hmin, hi = this.p.hmax;
    const lebar = (hi - lo) / 2;
    const y0 = lo - lebar, y1 = hi + lebar;
    let atas = 0.0, bawah = 0.0;
    if (Object.values(kuat).some((w) => w > 0)) {
      const N = PengendaliFuzzy.N_TITIK;
      for (let k = 0; k < N; k++) {
        const y = y0 + (y1 - y0) * k / (N - 1);
        const d = this.durasi(y);
        let mu = -Infinity;
        for (const [o, w] of Object.entries(kuat)) if (w > 0) mu = Math.max(mu, Math.min(w, d[o]));
        atas += y * mu;
        bawah += mu;
      }
    }
    const mentah = bawah > 0 ? atas / bawah : (lo + hi) / 2;
    return { mu_hijau: mg, mu_merah: mr, aturan, kuat, semesta: [y0, y1], atas, bawah, mentah,
             hasil: Math.min(hi, Math.max(lo, mentah)) };
  }

  /** -> [durasi hijau, [[hijau, merah, keluaran, kekuatan]] terkuat dulu] */
  hitung(kHijau, kMerah) {
    const r = this.rinci(kHijau, kMerah);
    const aktif = r.aturan.filter((a) => a[5] > 0).map((a) => [a[0], a[1], a[2], a[5]]);
    aktif.sort((a, b) => b[3] - a[3]);
    return [r.hasil, aktif];
  }
}

export function hijauProporsional(total, kHijau, kMerah) {
  const s = kHijau + kMerah;
  return s <= 0 ? total / 2 : total * kHijau / s;
}

// ---------------- pengendali lampu ----------------
const f1 = (x) => x.toFixed(1), f0 = (x) => x.toFixed(0);
const t6 = (x) => x.toFixed(1).padStart(6);

export const KOLOM_FASE = ["fase_ke", "siklus", "arah_hijau", "mode", "mulai_detik",
  "hijau_rencana_awal", "hijau_aktual", "jumlah_penyesuaian", "rata2_A_awal", "rata2_B_awal",
  "rata2_A_akhir", "rata2_B_akhir", "status_A_akhir", "status_B_akhir"];

/** Urutan fase: A hijau -> A kuning -> B hijau -> B kuning -> ...
 *  Fuzzy/Proporsional: hijau direncanakan saat lampu berganti, lalu dievaluasi ulang
 *  tiap `evaluasi` detik (bisa dipotong/diperpanjang dalam [hmin, hmax]). */
export class Pengendali {
  constructor(p, densFn) {
    this.p = p;
    this.densFn = densFn;
    this.fuzzy = new PengendaliFuzzy(p);
    this.aturanAktif = [];
    this.t = 0.0;
    this.siklus = 0;
    this.nomorFase = 0;
    this.pesan = [];             // [baris CSV atau null, teks log]
    this._mulaiHijau(0);
  }

  _rencana(i) {
    const p = this.p;
    const total = p.siklus - 2 * p.kuning;
    const d = this.densFn();
    if (p.mode === "Fixed-time") return [total / 2, d];
    if (p.mode === "Fuzzy") {
      const [g, aktif] = this.fuzzy.hitung(d[i], d[1 - i]);
      this.aturanAktif = aktif;
      return [g, d];
    }
    return [Math.min(p.hmax, Math.max(p.hmin, hijauProporsional(total, d[i], d[1 - i]))), d];
  }

  _mulaiHijau(i) {
    if (i === 0) this.siklus += 1;
    this.nomorFase += 1;
    this.fase = i; this.kuning = false;
    const [target, d] = this._rencana(i);
    this.target = target;
    this.sisa = this.rencanaAwal = target;
    this.tHijau = this.tEval = 0.0;
    this.tMulai = this.t; this.dAwal = d; this.nUbah = 0;
    const p = this.p;
    let teks = `[${t6(this.t)}s] ${NAMA_ARAH[i]} HIJAU, rencana ${f0(target)}s | kepadatan A ` +
      `${f1(d[0])} SMP (${statusDari(d[0], p)}), B ${f1(d[1])} SMP (${statusDari(d[1], p)})`;
    if (p.mode === "Fuzzy" && this.aturanAktif.length) {
      teks += "\n           fuzzy: " + this.aturanAktif.slice(0, 3)
        .map(([g, r, o, w]) => `hijau ${g} & merah ${r} -> ${o} (${w.toFixed(2)})`).join("; ");
    }
    this.pesan.push([null, teks]);
  }

  _evaluasi() {
    let [baru, d] = this._rencana(this.fase);
    baru = Math.max(baru, this.tHijau);               // tidak bisa kurang dari yang sudah berjalan
    if (Math.abs(baru - this.target) < 1.0) return;   // abaikan perubahan kecil (anti goyang)
    const lama = this.target;
    this.target = baru;
    this.sisa = this.target - this.tHijau;
    this.nUbah += 1;
    const arah = baru > lama ? "diperpanjang" : "dipotong";
    this.pesan.push([null, `[${t6(this.t)}s]   hijau ${NAMA_ARAH[this.fase]} ${arah}: ` +
      `${f0(lama)}s -> ${f0(baru)}s (kepadatan A ${f1(d[0])}, B ${f1(d[1])})`]);
  }

  _akhiriHijau() {
    const p = this.p, d = this.densFn(), i = this.fase;
    const r1 = (x) => Math.round(x * 10) / 10;
    const baris = [this.nomorFase, this.siklus, NAMA_ARAH[i], p.mode, r1(this.tMulai),
      r1(this.rencanaAwal), r1(this.tHijau), this.nUbah, r1(this.dAwal[0]), r1(this.dAwal[1]),
      r1(d[0]), r1(d[1]), statusDari(d[0], p), statusDari(d[1], p)];
    this.pesan.push([baris, `[${t6(this.t)}s] ${NAMA_ARAH[i]} selesai hijau setelah ` +
      `${f0(this.tHijau)}s (rencana awal ${f0(this.rencanaAwal)}s)`]);
  }

  tick(dt) {
    this.t += dt;
    this.sisa -= dt;
    if (!this.kuning) {
      this.tHijau += dt;
      this.tEval += dt;
      if (this.p.mode !== "Fixed-time" && this.tHijau >= this.p.hmin && this.tEval >= this.p.evaluasi) {
        this.tEval = 0.0;
        this._evaluasi();
      }
    }
    while (this.sisa <= 1e-9) {
      const lebih = -this.sisa;
      if (!this.kuning) {
        this._akhiriHijau();
        this.kuning = true;
        this.sisa = this.p.kuning - lebih;
      } else {
        this._mulaiHijau(1 - this.fase);
        this.sisa -= lebih;
      }
    }
  }

  lampu(i) {
    if (i !== this.fase) return "merah";
    return this.kuning ? "kuning" : "hijau";
  }

  /** Sisa waktu lampu; untuk arah merah ini perkiraan (bisa berubah). */
  hitungMundur(i) {
    if (i === this.fase) return Math.max(0.0, this.sisa);
    return Math.max(0.0, this.sisa + (this.kuning ? 0.0 : this.p.kuning));
  }
}

// ---------------- model antrean + emisi ----------------
/** Dari jumlah kendaraan per jenis -> kendaraan tiap jenis dalam 1 SMP antrean. */
export function kendaraanPerSmp(jumlah) {
  if (!jumlah || jumlahkan(jumlah) <= 0) jumlah = JENIS.map((j) => KOMPOSISI_AWAL[j]);
  const smp = jumlahkan(jumlah.map((n, k) => n * EMP[JENIS[k]]));
  return jumlah.map((n) => n / smp);
}

export class ModelAntrean {
  constructor(p) {
    this.p = p;
    this.antrean = [0.0, 0.0]; this.tunda = [0.0, 0.0];
    this.datang = [0.0, 0.0]; this.pergi = [0.0, 0.0]; this.maks = [0.0, 0.0];
    this.idle = [JENIS.map(() => 0.0), JENIS.map(() => 0.0)];    // kendaraan-detik menunggu
    this.henti = [JENIS.map(() => 0.0), JENIS.map(() => 0.0)];   // kendaraan berhenti
    this.pakaiAsumsi = false;
  }

  tick(dt, dens, ctl, komposisi = [null, null]) {
    for (let i = 0; i < 2; i++) {
      const masuk = dens[i] / this.p.t_zona * dt;
      const dilayani = i === ctl.fase && (ctl.kuning || ctl.tHijau >= HILANG_AWAL);
      const berhenti = (!dilayani || this.antrean[i] > 1e-6) ? masuk : 0.0;
      this.antrean[i] += masuk;
      this.datang[i] += masuk;
      if (dilayani) {
        const keluar = Math.min(this.antrean[i], this.p.arus_jenuh * dt);
        this.antrean[i] -= keluar;
        this.pergi[i] += keluar;
      }
      this.tunda[i] += this.antrean[i] * dt;
      this.maks[i] = Math.max(this.maks[i], this.antrean[i]);
      if (!komposisi[i] || jumlahkan(komposisi[i]) <= 0) this.pakaiAsumsi = true;
      const perSmp = kendaraanPerSmp(komposisi[i]);
      for (let k = 0; k < perSmp.length; k++) {
        this.idle[i][k] += this.antrean[i] * dt * perSmp[k];
        this.henti[i][k] += berhenti * perSmp[k];
      }
    }
  }

  _emisi(arah) {
    let henti = 0.0, bbm = 0.0, co2 = 0.0;
    for (const i of arah) {
      JENIS.forEach((j, k) => {
        const liter = this.idle[i][k] / 3600 * IDLE_L_PER_JAM[j] + this.henti[i][k] * BBM_PER_BERHENTI_L[j];
        henti += this.henti[i][k];
        bbm += liter;
        co2 += liter * CO2_KG_PER_L[JENIS_BBM[j]];
      });
    }
    return [henti, bbm, co2];
  }

  hasil() {
    const bagi = (a, b) => (b > 1e-9 ? a / b : 0.0);
    const out = {};
    ["A", "B"].forEach((k, i) => {
      const [henti, bbm, co2] = this._emisi([i]);
      out[k] = { tunda: bagi(this.tunda[i], this.datang[i]), antrean_maks: this.maks[i],
                 sisa: this.antrean[i], lewat: this.pergi[i], datang: this.datang[i],
                 berhenti: henti, bbm, co2 };
    });
    const [henti, bbm, co2] = this._emisi([0, 1]);
    out.total = { tunda: bagi(jumlahkan(this.tunda), jumlahkan(this.datang)),
                  antrean_maks: Math.max(...this.maks), sisa: jumlahkan(this.antrean),
                  lewat: jumlahkan(this.pergi), datang: jumlahkan(this.datang),
                  berhenti: henti, bbm, co2 };
    out.komposisi_asumsi = this.pakaiAsumsi;
    return out;
  }
}

// ---------------- rekaman permintaan & evaluasi ----------------
// Baris rekaman (tiap 0,5 s): [waktu, kepadatan A, kepadatan B, A_mobil..A_truk, B_mobil..B_truk]
// Format CSV-nya sama dengan versi desktop, jadi rekaman bisa dipertukarkan.
export const KOLOM_PERMINTAAN = ["waktu_detik", "kepadatan_A_smp", "kepadatan_B_smp",
  ...["A", "B"].flatMap((a) => JENIS.map((j) => `${a}_${j}`))];

export function komposisiDari(baris) {
  const n = JENIS.length;
  if (baris.length < 3 + 2 * n) return [null, null];
  return [baris.slice(3, 3 + n), baris.slice(3 + n, 3 + 2 * n)];
}

/** Putar ulang rekaman dengan satu metode -> [metrik, jejak antrean tiap 1 s]. */
export function simulasikan(seri, p, mode, dt = 0.1) {
  const q = { ...p, mode };
  const kini = [seri[0][1], seri[0][2]];
  const ctl = new Pengendali(q, () => [kini[0], kini[1]]);
  const model = new ModelAntrean(q);
  const jejak = [], hijau = { 0: [], 1: [] };
  let k = 0, t = 0.0, tSampel = 0.0;
  let faseLama = ctl.nomorFase;
  const tAkhir = seri[seri.length - 1][0];
  while (t < tAkhir) {
    t += dt;
    while (k + 1 < seri.length && seri[k + 1][0] <= t) k += 1;
    kini[0] = seri[k][1]; kini[1] = seri[k][2];
    const iLama = ctl.fase, thLama = ctl.tHijau;
    ctl.tick(dt);
    if (ctl.nomorFase !== faseLama) {               // satu fase hijau selesai
      hijau[iLama].push(thLama);
      faseLama = ctl.nomorFase;
    }
    model.tick(dt, kini, ctl, komposisiDari(seri[k]));
    ctl.pesan.length = 0;
    if (t >= tSampel) {
      jejak.push([t, model.antrean[0], model.antrean[1]]);
      tSampel += 1.0;
    }
  }
  const h = model.hasil();
  h.hijau_rata = [hijau[0], hijau[1]].map((v) => (v.length ? jumlahkan(v) / v.length : 0.0));
  h.jumlah_fase = ctl.nomorFase;
  h.durasi = tAkhir;
  return [h, jejak];
}

export function evaluasi(seri, p) {
  const hasil = {};
  for (const m of MODE) hasil[m] = simulasikan(seri, p, m);
  return hasil;
}

export const perJam = (nilai, durasi) => (durasi > 0 ? nilai / durasi * 3600 : 0.0);

// ---------------- CSV ----------------
export function keCsv(header, baris) {
  const sel = (v) => (typeof v === "string" && /[",\n]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v);
  return [header, ...baris].map((b) => b.map(sel).join(",")).join("\n") + "\n";
}

export function csvEvaluasi(hasil) {
  const r = (x, n) => Number(x.toFixed(n));
  const baris = MODE.map((m) => {
    const h = hasil[m][0], t = h.total;
    return [m, r(h.A.tunda, 2), r(h.B.tunda, 2), r(t.tunda, 2), r(h.A.antrean_maks, 1),
      r(h.B.antrean_maks, 1), r(t.sisa, 1), r(t.lewat, 1), r(h.hijau_rata[0], 1),
      r(h.hijau_rata[1], 1), h.jumlah_fase, r(t.berhenti, 1), r(t.bbm, 3), r(t.co2, 3),
      r(perJam(t.co2, h.durasi), 2), h.komposisi_asumsi ? "asumsi" : "rekaman"];
  });
  return keCsv(["metode", "tunda_rata_A_s_per_smp", "tunda_rata_B_s_per_smp", "tunda_rata_gabungan",
    "antrean_maks_A_smp", "antrean_maks_B_smp", "sisa_antrean_akhir_smp", "smp_lewat",
    "hijau_rata_A_s", "hijau_rata_B_s", "jumlah_fase", "kendaraan_berhenti", "bbm_terbuang_liter",
    "co2_kg", "co2_kg_per_jam", "komposisi"], baris);
}

export function csvPermintaan(seri) {
  const n = seri.length ? seri[0].length : KOLOM_PERMINTAAN.length;
  return keCsv(KOLOM_PERMINTAAN.slice(0, n),
    seri.map((b) => [b[0], ...b.slice(1).map((x) => Number(x.toFixed(3)))]));
}

/** Baca CSV rekaman (dari web maupun aplikasi desktop). */
export function bacaPermintaan(teks) {
  const baris = teks.trim().split(/\r?\n/).slice(1);
  return baris.filter((b) => b.trim()).map((b) => b.split(",").map(Number));
}
