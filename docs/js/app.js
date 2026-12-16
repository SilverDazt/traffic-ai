// Halaman utama: sumber video/kamera, zona, simulasi, evaluasi, dan info.
import { HILANG_AWAL, KOLOM_FASE, NAMA_ARAH, PARAMETER_AWAL, PengendaliFuzzy, URUTAN_EVAL,
  bacaPermintaan, csvEvaluasi, csvPermintaan, evaluasi, keCsv, perJam } from "./logika.js";
import { Arah } from "./arah.js";
import { Mesin } from "./mesin.js";
import { buatGrafik } from "./grafik.js";
import { isiInfo } from "./info.js";
import { bukaEditorZona, imporZona, muatZona, semuaZona, simpanZona } from "./zona.js";

// Palet kategorikal tervalidasi (aman buta warna untuk 3 seri), sama dengan versi desktop.
const WARNA_METODE = { "Fixed-time": "#257de0", Proporsional: "#f47230", Fuzzy: "#00b894" };
const WARNA_LAMPU = { merah: "#ff2a2a", kuning: "#ffc400", hijau: "#2ee05a" };
const WARNA_STATUS = { lancar: "#2fbf52", padat: "#f0a020", macet: "#ff4d4d" };
const WARNA_ZONA = "#ffd700";
const K_PARAM = "traffic-ai:parameter", K_REKAMAN = "traffic-ai:permintaan";

// Isian pengaturan: [grup, [[kunci, label, keterangan, langkah]]]
const PENGATURAN = [
  ["Lampu", [
    ["siklus", "Siklus (s)", "Siklus acuan. Fixed-time: hijau tiap arah = (siklus − 2 × kuning) / 2. Proporsional: total hijau yang dibagi.", 1],
    ["kuning", "Kuning (s)", "Durasi lampu kuning.", 1],
    ["hmin", "Hijau min (s)", "Durasi hijau terpendek yang diizinkan.", 1],
    ["hmax", "Hijau maks (s)", "Durasi hijau terpanjang yang diizinkan.", 1],
    ["evaluasi", "Evaluasi (s)", "Selama hijau, durasi dihitung ulang tiap selang ini (hanya Fuzzy & Proporsional).", 0.5]]],
  ["Kepadatan", [
    ["jendela", "Jendela (s)", "Kepadatan = rata-rata SMP di zona selama jendela waktu terakhir ini (meredam naik-turun sesaat).", 1],
    ["ambang_padat", "Padat ≥ (SMP)", "Kepadatan mulai dianggap PADAT. Juga batas himpunan fuzzy.", 1],
    ["ambang_macet", "Macet ≥ (SMP)", "Kepadatan mulai dianggap MACET. Juga batas himpunan fuzzy.", 1]]],
  ["Deteksi", [
    ["imgsz", "Input (px)", "Ukuran gambar untuk YOLO. Lebih besar = kendaraan kecil lebih terdeteksi, tapi lebih lambat. 640 disarankan di browser.", 32],
    ["conf", "Confidence", "Skor minimum agar deteksi diterima (0-1).", 0.05]]],
  ["Model antrean", [
    ["t_zona", "Tempuh zona (s)", "Perkiraan waktu kendaraan melintasi zona. Laju kedatangan = kepadatan / waktu ini.", 1],
    ["arus_jenuh", "Arus jenuh (SMP/s)", "Laju kendaraan keluar saat hijau (kapasitas pendekat).", 0.1]]],
];

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const kartu = $$(".arah");

const st = {
  sumber: [null, null],          // {jenis: "file"|"kamera", nama, url|stream, deviceId}
  zona: [null, null],
  video: [null, null],
  det: null, detPerangkat: null,
  mesin: null, berjalan: false, jeda: false, memuat: false,
  permintaan: null, barisFase: null,
  jam0: 0, t0: 0, panelTerakhir: 0, wake: null,
};

// ================= log & unduhan =================
function catat(s) {
  const log = $("#log");
  log.textContent += s + "\n";
  const baris = log.textContent.split("\n");
  if (baris.length > 600) log.textContent = baris.slice(-500).join("\n");
  log.scrollTop = log.scrollHeight;
}

function unduh(nama, isi, tipe = "text/csv") {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([isi], { type: tipe }));
  a.download = nama;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

// ================= pengaturan =================
function bangunPengaturan() {
  let simpan = {};
  try { simpan = JSON.parse(localStorage.getItem(K_PARAM)) || {}; } catch { /* abaikan */ }
  const wadah = $("#isian");
  for (const [judul, isian] of PENGATURAN) {
    const fs = document.createElement("fieldset");
    fs.className = "grup";
    fs.innerHTML = `<legend>${judul}</legend><div class="baris-isian"></div>`;
    const baris = $(".baris-isian", fs);
    for (const [kunci, label, tip, langkah] of isian) {
      const l = document.createElement("label");
      l.title = tip;
      l.innerHTML = `${label}<input type="number" id="p-${kunci}" step="${langkah}" value="${simpan[kunci] ?? PARAMETER_AWAL[kunci]}">`;
      baris.append(l);
    }
    if (judul === "Deteksi") {
      baris.insertAdjacentHTML("beforeend", `
        <label title="Otomatis: WebGPU (GPU) bila tersedia, bila tidak WASM (CPU).">Perangkat
          <select id="p-perangkat"><option value="otomatis">Otomatis</option><option value="webgpu">WebGPU (GPU)</option><option value="wasm">WASM (CPU)</option></select></label>
        <label title="Warna kotak deteksi (bisa diganti saat berjalan).">Warna<input type="color" id="p-warna" value="${simpan.warna || "#0096ff"}"></label>
        <label class="cek"><input type="checkbox" id="p-kotak" ${simpan.kotak === false ? "" : "checked"}> Kotak</label>
        <label class="cek"><input type="checkbox" id="p-ulang" ${simpan.ulang === false ? "" : "checked"}> Ulang video</label>`);
      $("#p-perangkat", baris).value = simpan.perangkat || "otomatis";
    }
    wadah.append(fs);
  }
  if (simpan.mode) $("#mode").value = simpan.mode;
  wadah.addEventListener("change", simpanPengaturan);
  $("#mode").addEventListener("change", simpanPengaturan);
  if (window.innerWidth > 900) $("#pengaturan").open = true;
}

function bacaIsian() {
  const p = {};
  for (const [, isian] of PENGATURAN) for (const [k] of isian) p[k] = Number($(`#p-${k}`).value);
  return Object.assign(p, { perangkat: $("#p-perangkat").value, warna: $("#p-warna").value,
    kotak: $("#p-kotak").checked, ulang: $("#p-ulang").checked, mode: $("#mode").value });
}

function simpanPengaturan() {
  localStorage.setItem(K_PARAM, JSON.stringify(bacaIsian()));
}

function parameter() {
  const p = bacaIsian();
  if (Object.values(p).some((v) => typeof v === "number" && !Number.isFinite(v)))
    throw new Error("Semua parameter harus berupa angka.");
  p.imgsz = Math.max(32, Math.round(p.imgsz / 32) * 32);
  const total = p.siklus - 2 * p.kuning;
  if (total <= 0 || p.hmin * 2 > total || p.hmin > p.hmax || p.evaluasi <= 0)
    throw new Error("Parameter tidak masuk akal: pastikan siklus − 2×kuning > 0, hijau min × 2 ≤ siklus − 2×kuning, hijau min ≤ hijau maks, dan evaluasi > 0.");
  if (p.t_zona <= 0 || p.arus_jenuh <= 0) throw new Error("Waktu tempuh zona dan arus jenuh harus > 0.");
  if (p.ambang_padat >= p.ambang_macet) throw new Error("Ambang padat harus lebih kecil daripada ambang macet.");
  if (p.jendela <= 0 || p.conf <= 0 || p.conf >= 1) throw new Error("Jendela harus > 0 dan confidence di antara 0 dan 1.");
  return p;
}

// ================= panel lampu =================
function bangunPanel(el) {
  el.innerHTML = `<div class="lampu"><i class="merah"></i><i class="kuning"></i><i class="hijau"></i></div>
    <div class="waktu"><div class="angka">--</div><div class="ket">&nbsp;</div></div>
    <div class="nilai"><span class="st">–</span>
      <span class="lbl">Kendaraan</span><b data-k="kend">–</b><span class="lbl">Kepadatan</span><b data-k="pad">–</b>
      <span class="lbl">Antrean</span><b data-k="ant">–</b><span class="lbl">Rencana hijau</span><b data-k="ren">–</b></div>`;
}

function isiPanel(i, k) {
  const el = $(".panel", kartu[i]);
  for (const l of $$(".lampu i", el)) l.classList.toggle("nyala", l.classList.contains(k.lampu));
  const detik = Math.ceil(k.sisa - 1e-6);
  const angka = $(".angka", el);
  angka.textContent = k.lampu === "merah" ? `~${detik}` : `${detik}`;
  angka.style.color = WARNA_LAMPU[k.lampu];
  $(".ket", el).textContent = { hijau: "SISA HIJAU", kuning: "SISA KUNING", merah: "HIJAU DALAM" }[k.lampu];
  const s = $(".st", el);
  s.textContent = k.status.toUpperCase();
  s.style.color = WARNA_STATUS[k.status];
  $('[data-k="kend"]', el).textContent = `${k.count}  (${k.smp.toFixed(1)} SMP)`;
  $('[data-k="pad"]', el).textContent = `${k.rata2.toFixed(1)} SMP`;
  $('[data-k="ant"]', el).textContent = `${k.antrean.toFixed(1)} SMP`;
  $('[data-k="ren"]', el).textContent = k.target != null ? `${k.target.toFixed(0)} s` : "–";
}

// ================= gambar layar =================
function gambarLayar(i, img, iw, ih, kotak, lampu) {
  const kanvas = $("canvas", kartu[i]);
  const dpr = window.devicePixelRatio || 1;
  const W = Math.round(kanvas.clientWidth * dpr), H = Math.round(kanvas.clientHeight * dpr);
  if (!W || !H) return;
  if (kanvas.width !== W || kanvas.height !== H) { kanvas.width = W; kanvas.height = H; }
  const ctx = kanvas.getContext("2d");
  ctx.fillStyle = "#000";
  ctx.fillRect(0, 0, W, H);
  if (!iw || !ih) return;
  const s = Math.min(W / iw, H / ih), ox = (W - iw * s) / 2, oy = (H - ih * s) / 2;
  if (img) ctx.drawImage(img, ox, oy, iw * s, ih * s);
  const z = st.zona[i];
  if (z) {
    ctx.beginPath();
    z.forEach(([x, y], n) => (n ? ctx.lineTo(ox + x * s, oy + y * s) : ctx.moveTo(ox + x * s, oy + y * s)));
    ctx.closePath();
    ctx.fillStyle = "rgba(255,215,0,0.12)";
    ctx.fill();
    ctx.strokeStyle = WARNA_ZONA;
    ctx.lineWidth = 1.5 * dpr;
    ctx.stroke();
  }
  if (kotak && $("#p-kotak").checked) {
    const warna = $("#p-warna").value;
    ctx.strokeStyle = warna;
    ctx.fillStyle = warna;
    ctx.lineWidth = 1.5 * dpr;
    ctx.font = `${11 * dpr}px system-ui, sans-serif`;
    ctx.textBaseline = "bottom";
    for (const [x1, y1, x2, y2, lab, dalam] of kotak) {
      if (!dalam) continue;              // di luar zona: tidak dihitung, tidak digambar
      ctx.strokeRect(ox + x1 * s, oy + y1 * s, (x2 - x1) * s, (y2 - y1) * s);
      ctx.fillText(lab, ox + x1 * s, Math.max(12 * dpr, oy + y1 * s - 2 * dpr));
    }
  }
  if (lampu) {
    ctx.strokeStyle = WARNA_LAMPU[lampu];
    ctx.lineWidth = 6 * dpr;
    ctx.strokeRect(3 * dpr, 3 * dpr, W - 6 * dpr, H - 6 * dpr);
  }
}

// ================= sumber & zona =================
function kunciZona(s) {
  return s.jenis === "kamera" ? `kamera:${s.nama}` : s.nama;
}

function lepasSumber(i) {
  const s = st.sumber[i];
  if (!s) return;
  if (s.jenis === "file") URL.revokeObjectURL(s.url);
  else if (!st.sumber.some((o, k) => k !== i && o?.stream === s.stream)) s.stream.getTracks().forEach((t) => t.stop());
  st.video[i]?.remove();
  st.video[i] = null;
  st.sumber[i] = null;
}

async function pasangSumber(i, s) {
  lepasSumber(i);
  st.sumber[i] = s;
  const v = document.createElement("video");
  v.muted = true; v.playsInline = true; v.preload = "auto";
  if (s.jenis === "file") v.src = s.url; else v.srcObject = s.stream;
  $("#video-sumber").append(v);
  st.video[i] = v;
  try {
    await new Promise((ok, gagal) => {
      v.onloadeddata = ok;
      v.onerror = () => gagal(new Error("Video tidak bisa dibuka (format tidak didukung browser?). Coba MP4 H.264."));
    });
  } catch (e) {
    catat(`${NAMA_ARAH[i]}: ${e.message}`);
    alert(e.message);
    lepasSumber(i);
    perbaruiSumber(i);
    return;
  }
  if (s.jenis === "kamera") v.play().catch(() => {});
  st.zona[i] = muatZona(kunciZona(s));
  perbaruiSumber(i);
  catat(`${NAMA_ARAH[i]}: ${s.nama} (${v.videoWidth}×${v.videoHeight})`);
  if (!st.zona[i]) aturZona(i);
}

function perbaruiSumber(i) {
  const s = st.sumber[i], k = kartu[i];
  $(".sumber", k).textContent = s ? s.nama : "Belum ada video";
  $(".sumber", k).title = s ? s.nama : "";
  $(".b-zona", k).disabled = !s || st.berjalan;
  $(".ket-zona", k).textContent = s ? (st.zona[i] ? `Zona: ${st.zona[i].length} titik` : "Zona: seluruh frame") : "";
  $(".kosong", k).hidden = !!s;
}

async function aturZona(i) {
  const s = st.sumber[i];
  if (!s) return;
  const hasil = await bukaEditorZona({ nama: s.nama, live: s.jenis === "kamera", url: s.url, stream: s.stream }, st.zona[i]);
  if (hasil === undefined) return;               // batal
  st.zona[i] = hasil;
  simpanZona(kunciZona(s), hasil);
  perbaruiSumber(i);
}

async function pilihKamera(i) {
  const dlg = $("#dlg-kamera"), daftar = $("#kamera-daftar"), galat = $("#kamera-galat");
  galat.hidden = true;
  daftar.innerHTML = "<option value=''>Meminta izin kamera…</option>";
  $("#kamera-pakai").disabled = true;
  dlg.returnValue = "";
  dlg.showModal();
  const ditutup = new Promise((r) => dlg.addEventListener("close", () => r(dlg.returnValue), { once: true }));
  try {
    if (!navigator.mediaDevices?.getUserMedia)
      throw new Error("Kamera tidak tersedia. Buka halaman lewat https (GitHub Pages) atau http://localhost.");
    const punya = st.sumber.find((o) => o?.jenis === "kamera");
    if (!punya) {                                // minta izin dulu agar nama kamera terlihat
      const s = await navigator.mediaDevices.getUserMedia({ video: true });
      s.getTracks().forEach((t) => t.stop());
    }
    const dev = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === "videoinput");
    if (!dev.length) throw new Error("Tidak ada kamera yang ditemukan.");
    daftar.innerHTML = dev.map((d, n) => `<option value="${d.deviceId}">${d.label || `Kamera ${n + 1}`}</option>`).join("");
    const belakang = dev.find((d) => /back|belakang|rear|environment/i.test(d.label));
    if (belakang) daftar.value = belakang.deviceId;
    $("#kamera-pakai").disabled = false;
  } catch (e) {
    galat.textContent = e.name === "NotAllowedError" ? "Izin kamera ditolak. Izinkan kamera di pengaturan situs browser." : e.message;
    galat.hidden = false;
    daftar.innerHTML = "";
  }
  if ((await ditutup) !== "pakai" || !daftar.value) return;
  const id = daftar.value, nama = daftar.selectedOptions[0].textContent;
  try {
    const lain = st.sumber.find((o, k) => k !== i && o?.jenis === "kamera" && o.deviceId === id);
    const stream = lain ? lain.stream : await navigator.mediaDevices.getUserMedia({
      video: { deviceId: { exact: id }, width: { ideal: 1280 }, height: { ideal: 720 } } });
    await pasangSumber(i, { jenis: "kamera", nama, stream, deviceId: id });
  } catch (e) {
    catat(`Kamera gagal dibuka: ${e.message}`);
    alert(`Kamera gagal dibuka: ${e.message}`);
  }
}

// ================= simulasi =================
function aturTombol() {
  const jalan = st.berjalan || st.memuat;
  $("#b-mulai").disabled = jalan;
  $("#b-jeda").disabled = !st.berjalan;
  $("#b-stop").disabled = !st.berjalan;
  $("#b-jeda").textContent = st.jeda ? "▶ Lanjut" : "Jeda";
  for (const el of ["#b-eval", "#b-muat", "#mode"]) $(el).disabled = jalan;
  for (const k of kartu) {
    $(".tombol", k).classList.toggle("mati", jalan);
    $(".b-kamera", k).disabled = jalan;
  }
  for (const i of [0, 1]) perbaruiSumber(i);
  $("#b-unduh-perm").disabled = !st.permintaan;
  $("#b-unduh-fase").disabled = !st.barisFase?.length;
  for (const id of ["imgsz", "perangkat"]) $(`#p-${id}`).disabled = jalan;
}

const tunggu = (el, ev) => new Promise((r) => el.addEventListener(ev, r, { once: true }));

async function mulai() {
  if (!st.sumber.every(Boolean)) { alert("Pilih video atau kamera untuk Arah A dan Arah B dulu."); return; }
  let p;
  try { p = parameter(); } catch (e) { alert(e.message); return; }
  st.memuat = true;
  aturTombol();
  $("#status").textContent = "Memuat…";
  let m;
  try {
    if (!st.det || st.detPerangkat !== p.perangkat) {
      catat("Memuat model YOLO26n (±10 MB, hanya pertama kali)…");
      const { Detektor } = await import("./deteksi.js");
      st.det = await Detektor.buat("model/yolo26n.onnx", p.perangkat);
      st.detPerangkat = p.perangkat;
    }
    for (const [i, v] of st.video.entries()) {
      if (st.sumber[i].jenis !== "file") continue;
      v.loop = p.ulang;
      if (v.currentTime > 0.01) { v.currentTime = 0; await tunggu(v, "seeked"); }
    }
    await Promise.all(st.video.map((v) => v.play()));
    const arah = st.video.map((v, i) => new Arah(v, p, st.zona[i], st.sumber[i].jenis === "kamera"));
    for (const a of arah) await a.deteksi(st.det, 0);      // deteksi awal
    m = new Mesin(p, arah, st.det);
  } catch (e) {
    catat(`Gagal memulai: ${e.message}`);
    alert(`Gagal memulai: ${e.message}`);
    st.video.forEach((v) => v?.pause());
    st.memuat = false;
    $("#status").textContent = "Siap";
    aturTombol();
    return;
  }
  st.mesin = m; st.p = p;
  st.memuat = false; st.berjalan = true; st.jeda = false;
  st.jam0 = performance.now(); st.t0 = 0;
  catat(`Simulasi dimulai (${p.mode}). Deteksi memakai: ${st.det.backend}, input ${p.imgsz} px.`);
  m.loopDeteksi((e) => catat(`Deteksi gagal: ${e.message}`));
  m.arah.forEach((a, i) => {                     // simpan setiap frame baru untuk tampilan tertunda
    const v = st.video[i];
    if (!("requestVideoFrameCallback" in v)) return;
    const cb = () => {
      if (m.henti) return;
      if (!st.jeda) a.simpanFrame(m.t);
      v.requestVideoFrameCallback(cb);
    };
    v.requestVideoFrameCallback(cb);
  });
  kunciLayar(true);
  aturTombol();
}

function jeda(otomatis = false) {
  if (!st.berjalan) return;
  st.jeda = !st.jeda;
  st.mesin.jeda = st.jeda;
  if (st.jeda) {
    st.video.forEach((v) => v.pause());
    if (otomatis) catat("Dijeda otomatis karena tab/layar tidak aktif. Tekan Lanjut untuk meneruskan.");
  } else {
    st.video.forEach((v) => v.play().catch(() => {}));
    st.jam0 = performance.now();
    st.t0 = st.mesin.t;
  }
  aturTombol();
}

function akhiri(alasan) {
  const m = st.mesin;
  if (!m || !st.berjalan) return;
  st.berjalan = false; st.jeda = false;
  m.tutup();
  st.video.forEach((v, i) => { if (st.sumber[i]?.jenis === "file") v.pause(); });
  for (const t of m.ambilTeks()) catat(t);
  catat(m.ringkasan());
  if (m.permintaan.length) {
    st.permintaan = m.permintaan;
    st.barisFase = m.barisFase;
    try { localStorage.setItem(K_REKAMAN, csvPermintaan(m.permintaan)); } catch { /* penyimpanan penuh */ }
    catat(`Rekaman kepadatan ${m.t.toFixed(0)} s tersimpan di browser. Tekan Evaluasi untuk membandingkan 3 metode.`);
  }
  catat(alasan);
  st.mesin = null;
  $("#status").textContent = "Siap";
  kunciLayar(false);
  aturTombol();
  for (const i of [0, 1]) $(".panel .angka", kartu[i]).style.color = "";
}

async function kunciLayar(nyala) {
  try {
    if (nyala && "wakeLock" in navigator) st.wake = await navigator.wakeLock.request("screen");
    else if (!nyala && st.wake) { await st.wake.release(); st.wake = null; }
  } catch { /* tidak didukung */ }
}

function cekSumberHabis() {
  for (const [i, v] of st.video.entries()) {
    const s = st.sumber[i];
    if (s.jenis === "file" && v.ended && !v.loop) return "Video habis (opsi ulang video mati).";
    if (s.jenis === "kamera" && s.stream.getVideoTracks().every((t) => t.readyState === "ended"))
      return `${s.nama} terputus (tidak ada gambar baru).`;
  }
  return null;
}

// ================= loop tampilan =================
let tSimpanCadangan = 0;
function loop(now) {
  requestAnimationFrame(loop);
  const m = st.mesin;
  if (m && st.berjalan) {
    if (!st.jeda) {
      let target = st.t0 + (now - st.jam0) / 1000;
      if (target - m.t > 1.0) { st.jam0 = now; st.t0 = m.t; target = m.t; }   // tertinggal jauh
      m.majuSampai(target);
      const habis = cekSumberHabis();
      if (habis) { akhiri(habis); return; }
      if (!("requestVideoFrameCallback" in HTMLVideoElement.prototype) && now - tSimpanCadangan > 33) {
        tSimpanCadangan = now;
        m.arah.forEach((a) => a.simpanFrame(m.t));
      }
    }
    m.arah.forEach((a, i) => {
      const [img, kotak] = a.tampil(m.t);
      gambarLayar(i, img, a.ukuran[0], a.ukuran[1], kotak, m.ctl.lampu(i));
    });
    if (now - st.panelTerakhir > 100) {
      st.panelTerakhir = now;
      for (const i of [0, 1]) isiPanel(i, m.keadaan(i));
      $("#status").textContent = m.info() + (st.jeda ? " · dijeda" : "");
    }
    for (const t of m.ambilTeks()) catat(t);
  } else {
    for (const i of [0, 1]) {                    // pratinjau sebelum mulai
      const v = st.video[i];
      gambarLayar(i, v && v.readyState >= 2 ? v : null, v?.videoWidth, v?.videoHeight, null, null);
    }
  }
}

// ================= evaluasi =================
function spekFuzzy(p) {
  const fz = new PengendaliFuzzy(p);
  const warna = Object.values(WARNA_METODE);
  const xmax = p.ambang_macet * 1.4;
  const xs = Array.from({ length: 301 }, (_, k) => (xmax * k) / 300);
  const ys = Array.from({ length: 301 }, (_, k) => p.hmin + ((p.hmax - p.hmin) * k) / 300);
  return {
    jenis: "garis", susun: "kolom", judul: "Fungsi keanggotaan fuzzy",
    legenda: [["rendah / pendek", 0], ["sedang", 1], ["tinggi / panjang", 2]].map(([nama, n]) => ({ nama, warna: warna[n] })),
    tinggi: (W) => Math.max(260, Math.round(W * 0.42)), xlabel: " ",
    fmtX: (x) => x.toFixed(1), fmtY: (y) => `μ = ${y.toFixed(2)}`,
    panel: [
      { judul: "Input: kepadatan (SMP)", xlabel: "kepadatan (SMP)", ylabel: "derajat keanggotaan", ticksY: [0, 0.25, 0.5, 0.75, 1],
        seri: ["rendah", "sedang", "tinggi"].map((lab, n) => ({ nama: lab, warna: warna[n], titik: xs.map((x) => [x, fz.kepadatan(x)[lab]]) })) },
      { judul: "Output: durasi hijau (detik)", xlabel: "durasi hijau (detik)", ylabel: "", ticksY: [0, 0.25, 0.5, 0.75, 1],
        seri: ["pendek", "sedang", "panjang"].map((lab, n) => ({ nama: lab, warna: warna[n], titik: ys.map((y) => [y, fz.durasi(y)[lab]]) })) },
    ],
  };
}

function spekGrafik(nama, hasil, p) {
  const legenda = URUTAN_EVAL.map((m) => ({ nama: m, warna: WARNA_METODE[m] }));
  if (nama === "tunda") {
    return { jenis: "batang", judul: "Rata-rata tunda kendaraan (model antrean)", legenda, ylabel: "detik per SMP",
      kelompok: ["Arah A", "Arah B", "Gabungan"], satuan: "s/SMP", fmt: (v) => v.toFixed(1),
      seri: URUTAN_EVAL.map((m) => ({ nama: m, warna: WARNA_METODE[m],
        nilai: ["A", "B", "total"].map((k) => hasil[m][0][k].tunda) })) };
  }
  if (nama === "antrean") {
    return { jenis: "garis", judul: "Panjang antrean terhadap waktu", legenda, xlabel: "waktu simulasi (detik)",
      tinggi: (W) => Math.max(360, Math.round(W * 0.66)),
      fmtX: (x) => `${x.toFixed(0)} s`, fmtY: (y) => `${y.toFixed(1)} SMP`,
      panel: [0, 1].map((i) => ({ judul: `Antrean ${NAMA_ARAH[i]} (SMP)`, ylabel: i === 0 ? "SMP" : "",
        seri: URUTAN_EVAL.map((m) => ({ nama: m, warna: WARNA_METODE[m], titik: hasil[m][1].map((j) => [j[0], j[1 + i]]) })) })) };
  }
  if (nama === "emisi") {
    const asumsi = URUTAN_EVAL.some((m) => hasil[m][0].komposisi_asumsi);
    return { jenis: "batang", judul: "Estimasi emisi CO₂ kendaraan tertahan (idle + berhenti)" + (asumsi ? " — komposisi asumsi" : ""),
      legenda, ylabel: "kg CO₂ per jam", kelompok: ["CO₂ per jam"], sembunyiKelompok: true, satuan: "kg CO₂/jam",
      fmt: (v) => v.toFixed(2), tinggi: (W) => Math.round(W * 0.46),
      seri: URUTAN_EVAL.map((m) => ({ nama: m, warna: WARNA_METODE[m], nilai: [perJam(hasil[m][0].total.co2, hasil[m][0].durasi)] })) };
  }
  return spekFuzzy(p);
}

function tampilkanEvaluasi(seri, sumberTeks) {
  if (!seri || seri.length < 4) {
    alert("Belum ada rekaman kepadatan. Jalankan simulasi (disarankan ≥ 5 menit) lalu tekan Berhenti, atau muat permintaan.csv.");
    return;
  }
  let p;
  try { p = parameter(); } catch (e) { alert(e.message); return; }
  const durasi = seri[seri.length - 1][0];
  const hasil = evaluasi(seri, p);
  const sw = (m) => `<span class="sw" style="background:${WARNA_METODE[m]}"></span>${m}`;
  const tunda = Object.fromEntries(URUTAN_EVAL.map((m) => [m, hasil[m][0].total.tunda]));
  const dasar = tunda["Fixed-time"], tMin = Math.min(...Object.values(tunda));
  const terbaik = URUTAN_EVAL.filter((m) => tunda[m] - tMin < 0.05);
  const banding = (nilai, apa) => ["Proporsional", "Fuzzy"].filter(() => nilai["Fixed-time"] > 0).map((m) =>
    `${m} ${nilai[m] <= nilai["Fixed-time"] ? "mengurangi" : "menambah"} ${apa} ${(Math.abs(1 - nilai[m] / nilai["Fixed-time"]) * 100).toFixed(0)}% dibanding Fixed-time`).join("; ");
  const co2 = Object.fromEntries(URUTAN_EVAL.map((m) => [m, perJam(hasil[m][0].total.co2, hasil[m][0].durasi)]));
  const asumsi = URUTAN_EVAL.some((m) => hasil[m][0].komposisi_asumsi);
  const n1 = (x) => x.toFixed(1), n2 = (x) => x.toFixed(2);
  const baris1 = URUTAN_EVAL.map((m) => {
    const h = hasil[m][0];
    return `<tr class="${terbaik.includes(m) ? "terbaik" : ""}"><td>${sw(m)}</td>${[h.A.tunda, h.B.tunda, h.total.tunda,
      h.A.antrean_maks, h.B.antrean_maks, h.total.sisa, h.hijau_rata[0], h.hijau_rata[1]].map((x) => `<td class="angka">${n1(x)}</td>`).join("")}<td class="angka">${h.jumlah_fase}</td></tr>`;
  }).join("");
  const baris2 = URUTAN_EVAL.map((m) => {
    const t = hasil[m][0].total;
    return `<tr><td>${sw(m)}</td><td class="angka">${t.berhenti.toFixed(0)}</td><td class="angka">${n2(t.bbm)}</td><td class="angka">${n2(t.co2)}</td><td class="angka">${n2(co2[m])}</td></tr>`;
  }).join("");
  const th = (xs) => xs.map((x, n) => `<th class="${n ? "angka" : ""}">${x}</th>`).join("");
  const adaFase = sumberTeks === "simulasi" && st.barisFase?.length;
  $("#eval-isi").innerHTML = `<div class="eval">
    <p>Rekaman kepadatan ${durasi.toFixed(0)} detik (${sumberTeks}) diputar ulang dengan tiap metode
      (permintaan sama persis). Model antrean: waktu tempuh zona ${p.t_zona} s, arus jenuh ${p.arus_jenuh} SMP/s,
      waktu hilang awal hijau ${HILANG_AWAL} s.${durasi < 120 ? ` <b>Catatan: rekaman hanya ${durasi.toFixed(0)} s; hasil lebih andal bila ≥ 5 menit.</b>` : ""}</p>
    <div class="tabel-gulir"><table class="tabel"><thead><tr>${th(["Metode", "Tunda A (s/SMP)", "Tunda B (s/SMP)", "Tunda gabungan",
      "Antrean maks A", "Antrean maks B", "Sisa antrean", "Hijau rata A (s)", "Hijau rata B (s)", "Jumlah fase"])}</tr></thead><tbody>${baris1}</tbody></table></div>
    <p class="simpulan">Terbaik: ${terbaik.join(" = ")}. ${banding(tunda, "rata-rata tunda gabungan")}.</p>
    <h3>Dampak lingkungan (estimasi)</h3>
    <div class="tabel-gulir"><table class="tabel"><thead><tr>${th(["Metode", "Kendaraan berhenti", "BBM terbuang (liter)", "CO₂ (kg)", "CO₂ per jam (kg/jam)"])}</tr></thead><tbody>${baris2}</tbody></table></div>
    <p class="simpulan">${banding(co2, "emisi")}${co2["Fixed-time"] > 0 ? "." : ""}</p>
    <p class="kecil">Estimasi dari BBM saat menunggu (idle) + BBM untuk berakselerasi lagi setelah berhenti; faktor emisi &amp;
      konsumsi adalah asumsi (lihat Info → Evaluasi &amp; emisi). Komposisi kendaraan:
      ${asumsi ? "ASUMSI (rekaman tanpa data jenis kendaraan)." : "hasil deteksi pada rekaman."}</p>
    <div class="unduh"><button data-u="evaluasi">evaluasi.csv</button><button data-u="permintaan">permintaan.csv</button>
      ${adaFase ? '<button data-u="fase">fase_hijau.csv</button>' : ""}</div>
    <div class="tab-bar" role="tablist">${[["tunda", "Tunda"], ["antrean", "Antrean"], ["emisi", "Emisi"], ["fuzzy", "Fuzzy"]].map(([k, j], n) =>
      `<button role="tab" data-g="${k}" aria-selected="${n === 0}">${j}</button>`).join("")}</div>
    <div id="eval-grafik"></div>
    <div class="tombol-baris"><button id="b-png">Unduh grafik (PNG)</button></div></div>`;
  const isi = $("#eval-isi");
  $$("[data-u]", isi).forEach((b) => b.addEventListener("click", () => {
    if (b.dataset.u === "evaluasi") unduh("evaluasi.csv", csvEvaluasi(hasil));
    else if (b.dataset.u === "permintaan") unduh("permintaan.csv", csvPermintaan(seri));
    else unduh("fase_hijau.csv", keCsv(KOLOM_FASE, st.barisFase));
  }));
  let g = null, namaG = "tunda";
  const tampilG = (nama) => {
    namaG = nama;
    $$("[data-g]", isi).forEach((b) => b.setAttribute("aria-selected", b.dataset.g === nama));
    g = buatGrafik($("#eval-grafik"), spekGrafik(nama, hasil, p));
  };
  $$("[data-g]", isi).forEach((b) => b.addEventListener("click", () => tampilG(b.dataset.g)));
  $("#b-png", isi).addEventListener("click", () => g?.png(namaG === "fuzzy" ? "fuzzy_keanggotaan.png" : `grafik_${namaG}.png`));
  $("#dlg-eval").showModal();
  tampilG("tunda");
}

// ================= pasang event =================
function pasang() {
  kartu.forEach((k, i) => {
    bangunPanel($(".panel", k));
    $("input[type=file]", k).addEventListener("change", (e) => {
      const f = e.target.files[0];
      e.target.value = "";
      if (f) pasangSumber(i, { jenis: "file", nama: f.name, url: URL.createObjectURL(f) });
    });
    $(".b-kamera", k).addEventListener("click", () => pilihKamera(i));
    $(".b-zona", k).addEventListener("click", () => aturZona(i));
  });
  $("#b-mulai").addEventListener("click", mulai);
  $("#b-jeda").addEventListener("click", () => jeda());
  $("#b-stop").addEventListener("click", () => akhiri("Dihentikan."));
  $("#b-eval").addEventListener("click", () => tampilkanEvaluasi(st.permintaan, st.barisFase ? "simulasi" : "rekaman tersimpan"));
  $("#b-muat").addEventListener("click", () => $("#in-rekaman").click());
  $("#in-rekaman").addEventListener("change", async (e) => {
    const f = e.target.files[0];
    e.target.value = "";
    if (!f) return;
    try {
      const seri = bacaPermintaan(await f.text());
      if (seri.length < 4 || seri.some((b) => b.length < 3 || b.some((x) => !Number.isFinite(x))))
        throw new Error("Format tidak dikenali (butuh kolom waktu_detik, kepadatan_A_smp, kepadatan_B_smp, ...).");
      st.permintaan = seri;
      st.barisFase = null;
      catat(`Rekaman dimuat: ${f.name} (${seri[seri.length - 1][0].toFixed(0)} s).`);
      aturTombol();
      tampilkanEvaluasi(seri, f.name);
    } catch (err) { alert(`Rekaman gagal dimuat: ${err.message}`); }
  });
  $("#b-info").addEventListener("click", () => {
    let p;
    try { p = parameter(); } catch { p = { ...PARAMETER_AWAL }; }
    isiInfo($("#info-isi"), p, (el, q) => buatGrafik(el, spekFuzzy(q)));
    $("#dlg-info").showModal();
  });
  $$(".dlg .tutup").forEach((b) => b.addEventListener("click", () => b.closest("dialog").close()));
  $$("#dlg-eval, #dlg-info").forEach((d) => d.addEventListener("click", (e) => { if (e.target === d) d.close(); }));
  $("#b-unduh-perm").addEventListener("click", () => st.permintaan && unduh("permintaan.csv", csvPermintaan(st.permintaan)));
  $("#b-unduh-fase").addEventListener("click", () => st.barisFase && unduh("fase_hijau.csv", keCsv(KOLOM_FASE, st.barisFase)));
  $("#b-zona-ekspor").addEventListener("click", () => unduh("zona_web.json", JSON.stringify(semuaZona(), null, 1), "application/json"));
  $("#in-zona").addEventListener("change", async (e) => {
    const f = e.target.files[0];
    e.target.value = "";
    if (!f) return;
    try {
      const n = imporZona(await f.text());
      catat(`${n} zona diimpor dari ${f.name}.`);
      st.sumber.forEach((s, i) => { if (s) { st.zona[i] = muatZona(kunciZona(s)); perbaruiSumber(i); } });
    } catch (err) { alert(`Zona gagal diimpor: ${err.message}`); }
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden && st.berjalan && !st.jeda) jeda(true);
  });
  window.addEventListener("beforeunload", (e) => { if (st.berjalan) e.preventDefault(); });
}

bangunPengaturan();
pasang();
try {
  const teks = localStorage.getItem(K_REKAMAN);
  if (teks) {
    st.permintaan = bacaPermintaan(teks);
    catat(`Rekaman kepadatan terakhir (${st.permintaan[st.permintaan.length - 1][0].toFixed(0)} s) dimuat dari browser; tekan Evaluasi untuk membandingkan.`);
  }
} catch { st.permintaan = null; }
aturTombol();
catat(window.isSecureContext ? "Siap. Pilih video atau kamera untuk kedua arah, lalu tekan Mulai."
  : "Peringatan: halaman tidak dibuka lewat https/localhost; kamera tidak akan tersedia.");
requestAnimationFrame(loop);
