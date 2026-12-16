// Halaman Info: panduan pemakaian dan penjelasan rinci algoritma perhitungan
// (terjemahan src/ui/info.py). Angka contoh memakai pengaturan yang sedang terisi.
import { BBM_PER_BERHENTI_L, CO2_KG_PER_L, EFISIENSI, EMP, ENERGI_MJ_PER_L, HILANG_AWAL,
  IDLE_L_PER_JAM, JENIS, JENIS_BBM, KECEPATAN_KMJ, KOMPOSISI_AWAL, MASSA_KG, PengendaliFuzzy,
  hijauProporsional, statusDari } from "./logika.js";

const MIN = "−", X = "×", P_ = "→";
const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const g = (x) => String(Number(x.toPrecision(6)));                 // seperti {:g}
const f = (x) => (Math.abs(x - Math.round(x * 100) / 100) < 1e-9 ? g(x) : x.toFixed(2));
const rumus = (s) => `<pre class="rumus">${esc(s)}</pre>`;
const kecil = (s) => `<p class="kecil">${s}</p>`;
const dl = (baris) => `<dl class="def">${baris.map(([a, b]) => `<dt>${a}</dt><dd>${b}</dd>`).join("")}</dl>`;
const L = (s, n) => String(s).padEnd(n);
const R = (s, n) => String(s).padStart(n);

function rumusKepadatan(p, fz, x) {
  const P = p.ambang_padat, M = p.ambang_macet, h = 0.5 * P, mu = fz.kepadatan(x), Xs = f(x);
  const r = x <= h ? `${Xs} ≤ ${f(h)}  ${P_} 1` : x >= P ? `${Xs} ≥ ${f(P)}  ${P_} 0`
    : `(${f(P)} ${MIN} ${Xs}) / (${f(P)} ${MIN} ${f(h)})`;
  const s = x <= h || x >= M ? `di luar ${f(h)}–${f(M)}  ${P_} 0`
    : x <= P ? `(${Xs} ${MIN} ${f(h)}) / (${f(P)} ${MIN} ${f(h)})`
      : `(${f(M)} ${MIN} ${Xs}) / (${f(M)} ${MIN} ${f(P)})`;
  const t = x <= P ? `${Xs} ≤ ${f(P)}  ${P_} 0` : x >= M ? `${Xs} ≥ ${f(M)}  ${P_} 1`
    : `(${Xs} ${MIN} ${f(P)}) / (${f(M)} ${MIN} ${f(P)})`;
  return [["rendah", r, mu.rendah], ["sedang", s, mu.sedang], ["tinggi", t, mu.tinggi]];
}

function tabMulai() {
  return `<h3>Mulai cepat</h3><ol>
<li>Pada Arah A dan Arah B, tekan <b>Video</b> lalu pilih rekaman dari perangkat, atau
<b>Kamera</b> untuk kamera langsung (webcam laptop, kamera HP, atau kamera USB). Satu kamera boleh
dipakai untuk kedua arah saat uji coba.</li>
<li>Gambar <b>zona</b> (area hitung) dengan menarik titik-titik sudutnya. Klik/ketuk garis tepi
untuk menambah titik; klik kanan atau ketuk dua kali pada titik untuk menghapus. Zona tersimpan
otomatis di browser ini per nama video.</li>
<li>Pilih <b>Metode</b> pengendali, lalu tekan <b>Mulai</b>. Pertama kali, model YOLO (±10 MB)
diunduh dulu.</li>
<li>Biarkan berjalan beberapa menit, lalu tekan <b>Berhenti</b>. Kepadatan selama simulasi direkam.</li>
<li>Tekan <b>Evaluasi</b> untuk membandingkan ketiga metode pada rekaman yang sama.</li></ol>
<h3>Membaca panel</h3>${dl([
    ["Lampu & angka besar", "sisa waktu lampu saat ini. Pada arah merah, angka bertanda ~ adalah perkiraan (bisa berubah karena evaluasi ulang)."],
    ["Status", "LANCAR / PADAT / MACET menurut kepadatan."],
    ["Kendaraan", "jumlah kendaraan di zona saat ini dan nilai SMP-nya."],
    ["Kepadatan", "rata-rata SMP di zona selama jendela waktu. Inilah masukan pengendali."],
    ["Antrean", "panjang antrean menurut model antrean (lihat tab Evaluasi)."],
    ["Rencana hijau", "durasi hijau yang sedang direncanakan (hanya untuk arah yang hijau)."],
    ["Bingkai video", "warnanya mengikuti lampu arah tersebut."]])}
<h3>Urutan kerja program</h3>${rumus(`video/kamera ${P_} deteksi YOLO ${P_} kendaraan di zona ${P_} SMP ${P_} kepadatan (rata-rata jendela)
${P_} pengendali (durasi hijau) ${P_} lampu simulasi ${P_} model antrean ${P_} evaluasi`)}
<p>Deteksi berjalan di browser Anda sendiri (ONNX Runtime Web): memakai GPU lewat WebGPU bila
tersedia, bila tidak memakai CPU (WASM). Video dan kamera tidak dikirim ke server mana pun.</p>
<p>Tab berikutnya menjelaskan rumus tiap tahap secara rinci.</p>`;
}

function tabSmp(p) {
  return `<h3>Apa itu SMP?</h3>
<p><b>SMP (Satuan Mobil Penumpang)</b> menyetarakan berbagai jenis kendaraan dengan satu mobil
penumpang, karena tiap jenis memakai ruang jalan dan waktu hijau yang berbeda. Nilai pengalinya
disebut <b>emp</b> (ekivalensi mobil penumpang). Nilai yang dipakai: simpang bersinyal, pendekat
terlindung (MKJI 1997 / PKJI 2023).</p>
${dl(Object.entries(EMP).map(([j, v]) => [j[0].toUpperCase() + j.slice(1), `${g(v)} SMP`]))}
<h3>Langkah 1 — Deteksi kendaraan</h3>
<p>Frame terbaru dikirim ke YOLO26n. Agar kendaraan tampak lebih besar, hanya kotak pembatas zona
(ditambah margin 5%) yang dikirim, diperkecil ke sisi terpanjang ${g(p.imgsz)} px. Deteksi diterima
bila skornya ≥ ${g(p.conf)}; kelas yang dihitung: mobil, motor, bus, truk.</p>
<h3>Langkah 2 — Apakah kendaraan di dalam zona?</h3>
<p>Yang diuji adalah titik <b>tengah-bawah</b> kotak (tempat ban menyentuh jalan), bukan seluruh kotak:</p>
${rumus("titik = ((x1 + x2) / 2 , y2)\ndihitung jika titik berada di dalam poligon zona")}
<h3>Langkah 3 — SMP satu frame</h3>
${rumus("SMP_frame = Σ emp(jenis kendaraan) untuk semua kendaraan di zona")}
${kecil("Contoh: 4 mobil + 10 motor + 1 bus = 4×1,0 + 10×0,2 + 1×1,3 = 7,3 SMP")}
<h3>Langkah 4 — Kepadatan (masukan pengendali)</h3>
<p>Jumlah kendaraan di satu frame naik-turun (kendaraan tertutup, deteksi berkedip), jadi dipakai
rata-rata semua deteksi dalam <b>jendela ${g(p.jendela)} detik</b> terakhir:</p>
${rumus(`Kepadatan = (SMP_1 + SMP_2 + … + SMP_n) / n
n = jumlah deteksi dalam ${g(p.jendela)} s terakhir`)}
${kecil(`Contoh: 4 deteksi terakhir 7,3 · 8,1 · 6,9 · 7,7 SMP ${P_} kepadatan = 30,0 / 4 = 7,5 SMP`)}
<h3>Langkah 5 — Status kepadatan</h3>
${dl([["LANCAR", `kepadatan &lt; ${g(p.ambang_padat)} SMP`],
    ["PADAT", `${g(p.ambang_padat)} ≤ kepadatan &lt; ${g(p.ambang_macet)} SMP`],
    ["MACET", `kepadatan ≥ ${g(p.ambang_macet)} SMP`]])}
${kecil("Ambang ini juga menjadi batas himpunan fuzzy (tab Metode). Sebaiknya dikalibrasi dari rekaman lokasi sendiri dan dicatat di laporan.")}`;
}

function tabMetode(p, fz) {
  const total = p.siklus - 2 * p.kuning;
  const P = p.ambang_padat, M = p.ambang_macet, lo = p.hmin, hi = p.hmax;
  const mid = (lo + hi) / 2, w = (hi - lo) / 2, h = 0.5 * P;
  const batas = (v) => f(Math.min(hi, Math.max(lo, v)));
  const tabel = [
    ["rendah(x) =", "1", `jika x ≤ ${f(h)}`],
    ["", `(${f(P)} ${MIN} x) / ${f(P - h)}`, `jika ${f(h)} < x < ${f(P)}`],
    ["", "0", `jika x ≥ ${f(P)}`],
    ["sedang(x) =", `(x ${MIN} ${f(h)}) / ${f(P - h)}`, `jika ${f(h)} < x ≤ ${f(P)}`],
    ["", `(${f(M)} ${MIN} x) / ${f(M - P)}`, `jika ${f(P)} < x < ${f(M)}`],
    ["", "0", "selain itu"],
    ["tinggi(x) =", "0", `jika x ≤ ${f(P)}`],
    ["", `(x ${MIN} ${f(P)}) / ${f(M - P)}`, `jika ${f(P)} < x < ${f(M)}`],
    ["", "1", `jika x ≥ ${f(M)}`]].map(([a, b, c]) => L(a, 12) + L(b, 24) + c).join("\n");
  return `<h3>Kapan keputusan dibuat?</h3>
<p>Urutan lampu: A hijau ${P_} A kuning (${g(p.kuning)} s) ${P_} B hijau ${P_} B kuning ${P_} A hijau …</p>
${dl([["1. Saat lampu berganti", "durasi hijau arah berikutnya dihitung dari kepadatan terbaru kedua arah."],
    ["2. Selama hijau berjalan", "(hanya Fuzzy &amp; Proporsional) rencana dihitung ulang:"]])}
${rumus(`setiap ${g(p.evaluasi)} s, setelah hijau berjalan ≥ ${g(lo)} s:
    baru = hitung durasi dari kepadatan TERBARU
    baru = max(baru, waktu hijau yang sudah berjalan)
    jika |baru − rencana| < 1 s : abaikan   (anti goyang)
    selain itu rencana = baru  (dipotong / diperpanjang)`)}
${dl([["3. Hitung mundur arah merah", "= sisa hijau arah lain + kuning. Karena rencana bisa berubah, angkanya ditandai ~ (perkiraan)."]])}
<h3>1. Fixed-time (pembanding)</h3><p>Hijau tetap, tidak melihat kepadatan.</p>
${rumus(`hijau = (siklus ${MIN} 2 ${X} kuning) / 2 = (${g(p.siklus)} ${MIN} 2${X}${g(p.kuning)}) / 2 = ${g(total / 2)} s`)}
<h3>2. Proporsional</h3><p>Total waktu hijau satu siklus dibagi sebanding kepadatan.</p>
${rumus(`hijau_i = ${g(total)} ${X} K_i / (K_A + K_B)
lalu dibatasi: jika < ${g(lo)} s ${P_} ${g(lo)} s ; jika > ${g(hi)} s ${P_} ${g(hi)} s
jika K_A + K_B = 0 ${P_} ${g(total / 2)} s`)}
${kecil(`Contoh: K_A = 12, K_B = 4 ${P_} hijau_A = ${g(total)} ${X} 12 / 16 = ${f(total * 12 / 16)} s ${P_} dibatasi ${batas(total * 12 / 16)} s; hijau_B = ${g(total)} ${X} 4 / 16 = ${f(total * 4 / 16)} s ${P_} ${batas(total * 4 / 16)} s`)}
<p>Kelemahannya: hanya melihat perbandingan, bukan seberapa padat. 2 vs 1 SMP dan 20 vs 10 SMP menghasilkan hijau yang sama.</p>
<h3>3. Logika Fuzzy (Mamdani)</h3>
<p>Dua masukan: kepadatan arah yang akan <b>HIJAU</b> dan arah yang <b>MERAH</b> (menunggu). Satu
keluaran: durasi hijau. Prosesnya empat langkah:</p>
<h4>Langkah 1 — Fuzzifikasi</h4>
<p>Kepadatan x (SMP) diubah menjadi derajat keanggotaan 0–1 pada tiga himpunan:</p>
${rumus(tabel)}
${kecil("Contoh x = 12 SMP: " + rumusKepadatan(p, fz, 12).map(([n, , v]) => `${n} = ${f(v)}`).join("  "))}
<div id="grafik-fuzzy" class="grafik-info"></div>
<h4>Langkah 2 — Inferensi (9 aturan JIKA–MAKA)</h4>
<p>Kekuatan tiap aturan = <b>min</b>(derajat hijau, derajat merah), karena dihubungkan dengan DAN:</p>
${rumus(PengendaliFuzzy.ATURAN.map(([a, b, o], n) => `R${n + 1}  JIKA hijau ${L(a, 6)} DAN merah ${L(b, 6)} MAKA durasi ${o}`).join("\n"))}
${kecil(`Logika aturannya: arah hijau sepi ${P_} hijau pendek; arah hijau lebih padat dari yang menunggu ${P_} hijau panjang; keduanya sama padat ${P_} sedang.`)}
<h4>Langkah 3 — Agregasi</h4><p>Aturan dengan keluaran sama digabung dengan <b>max</b>:</p>
${rumus("kuat(pendek)  = max(R1, R2, R3, R6)\nkuat(sedang)  = max(R5, R9)\nkuat(panjang) = max(R4, R7, R8)")}
<h4>Langkah 4 — Defuzzifikasi (centroid)</h4><p>Himpunan keluaran berbentuk segitiga (detik):</p>
${rumus(`pendek  = segitiga(${f(lo - w)}, ${f(lo)}, ${f(mid)})    puncak di hijau min
sedang  = segitiga(${f(lo)}, ${f(mid)}, ${f(hi)})    puncak di tengah
panjang = segitiga(${f(mid)}, ${f(hi)}, ${f(hi + w)})    puncak di hijau maks`)}
<p>Tiap segitiga dipotong setinggi kekuatannya, lalu digabung (max) menjadi satu bentuk. Durasi
hijau = titik berat bentuk itu, dihitung pada ${PengendaliFuzzy.N_TITIK} titik y dari ${f(lo - w)} s
sampai ${f(hi + w)} s:</p>
${rumus(`μ(y)   = max( min(kuat(o), o(y)) )  untuk o = pendek, sedang, panjang
hijau  = Σ y·μ(y) / Σ μ(y)
lalu dibatasi ke [${g(lo)}, ${g(hi)}] s`)}
${kecil(`Semesta keluaran sengaja diperlebar setengah rentang di kedua sisi (${f(lo - w)}–${f(hi + w)} s). Tanpa itu, titik berat tidak pernah bisa mencapai ${g(lo)} s atau ${g(hi)} s.`)}
<p><b>Lihat contoh dengan angka lengkap di tab Simulasi keputusan.</b></p>`;
}

function tabEvaluasi(p) {
  const T = p.t_zona, S = p.arus_jenuh, K = 12.0, q = K / T;
  const merah = (p.siklus - 2 * p.kuning) / 2 + p.kuning, tumpuk = q * merah;
  const habis = S > q ? tumpuk / (S - q) : Infinity;
  const v = KECEPATAN_KMJ / 3.6, mobil = BBM_PER_BERHENTI_L.mobil;
  const barisEmisi = JENIS.map((j) => `${L(j, 7)}${L(JENIS_BBM[j], 8)}${R(g(IDLE_L_PER_JAM[j]), 6)} L/jam   ` +
    `${R(MASSA_KG[j], 6)} kg   ${R((BBM_PER_BERHENTI_L[j] * 1000).toFixed(1), 6)} ml`).join("\n");
  return `<h3>Mengapa perlu model antrean?</h3>
<p>Video adalah rekaman, jadi kendaraan di dalamnya tidak benar-benar berhenti mengikuti lampu
simulasi. Untuk mengukur dampak lampu, dipakai model antrean (model fluida deterministik) yang
memakai kepadatan hasil deteksi sebagai permintaan.</p>
<h3>Rumus tiap langkah (dt = 0,1 detik), untuk tiap arah</h3>
${rumus(`datang  = K / T_zona ${X} dt             K = kepadatan saat itu, T_zona = ${g(T)} s
Q       = Q + datang                  Q = antrean (SMP)
jika hijau (setelah ${g(HILANG_AWAL)} s pertama) atau kuning:
    keluar = min(Q, S ${X} dt)            S = arus jenuh = ${g(S)} SMP/s
    Q      = Q ${MIN} keluar
tunda_total = tunda_total + Q ${X} dt`)}
<h4>Hasil akhir</h4>
${rumus(`tunda rata-rata  = tunda_total / Σ datang      (detik per SMP)
antrean maks     = Q terbesar selama simulasi
sisa antrean     = Q pada akhir simulasi
tunda gabungan   = (tunda_total A + B) / (Σ datang A + B)`)}
${kecil("Rumus tunda ini mengikuti hukum Little: luas di bawah kurva antrean dibagi jumlah kendaraan yang datang.")}
<h4>Asal rumus</h4>
${dl([["Kedatangan", `kendaraan di zona (K) melintas zona dalam T_zona detik, jadi tiap detik datang K / T_zona (hubungan arus = kepadatan ${X} kecepatan).`],
    ["Keberangkatan", `saat hijau, paling banyak ${g(S)} SMP/s bisa lewat. ${g(HILANG_AWAL)} s pertama hijau tidak ada yang lewat (waktu kendaraan mulai bergerak).`]])}
<h4>Contoh angka (K = ${f(K)} SMP)</h4>
${rumus(`kedatangan q = ${f(K)} / ${g(T)} = ${f(q)} SMP/s
Fixed-time: merah ± ${f(merah)} s ${P_} antrean menumpuk ${f(q)} ${X} ${f(merah)} = ${f(tumpuk)} SMP
` + (S > q ? `saat hijau antrean berkurang ${f(S)} ${MIN} ${f(q)} = ${f(S - q)} SMP/s ${P_} habis setelah ${f(tumpuk)} / ${f(S - q)} ≈ ${habis.toFixed(0)} s (+ ${g(HILANG_AWAL)} s waktu hilang)`
    : "kedatangan ≥ arus jenuh: antrean tidak pernah habis"))}
<h3>Cara evaluasi</h3>
<p>Selama simulasi, kepadatan kedua arah direkam tiap 0,5 detik (bisa diunduh sebagai
permintaan.csv). Tombol <b>Evaluasi</b> memutar ulang rekaman yang sama persis dengan ketiga metode,
masing-masing dengan pengendali dan model antrean di atas. Karena permintaannya identik, perbedaan
hasil murni berasal dari metodenya. Semakin kecil tunda dan antrean, semakin baik. Rekaman dari
aplikasi desktop (results/permintaan.csv) juga bisa dimuat.</p>
<h3>Membaca hasil</h3>
${dl([["Tunda (s/SMP)", "rata-rata lama menunggu tiap kendaraan."],
    ["Antrean maks", "antrean terpanjang selama simulasi."],
    ["Sisa antrean", "kendaraan yang masih menunggu di akhir."],
    ["Hijau rata", "rata-rata durasi hijau yang diberikan."],
    ["Kendaraan berhenti", "kendaraan yang terpaksa berhenti (lihat di bawah)."],
    ["CO₂ per jam", "estimasi emisi kendaraan tertahan, disetarakan per jam agar rekaman berbeda panjang bisa dibandingkan."]])}
<h3>Estimasi emisi CO₂ (dampak lingkungan)</h3>
<p>Tujuan sistem ini adalah mengurangi kemacetan, dan dengan itu mengurangi BBM yang terbuang karena
lampu merah yang tidak sesuai. Ada dua sumber pemborosan yang dihitung dari model antrean:</p>
${dl([["1. Mesin idle saat menunggu", "semakin lama dan semakin panjang antrean, semakin banyak BBM terbakar tanpa bergerak."],
    ["2. Berhenti lalu jalan lagi", "kendaraan yang berhenti harus berakselerasi lagi ke kecepatan semula."]])}
<h4>Langkah 1 — Komposisi kendaraan</h4>
<p>Antrean dihitung dalam SMP, padahal emisi tiap jenis berbeda. Jumlah kendaraan per jenis di zona
(hasil deteksi, rata-rata jendela) ikut direkam, lalu dipakai untuk mengubah SMP menjadi jumlah kendaraan:</p>
${rumus("kendaraan jenis j per 1 SMP = n_j / Σ (n_k × emp_k)")}
${kecil("Rekaman lama tanpa data jenis kendaraan memakai komposisi asumsi: " + Object.entries(KOMPOSISI_AWAL).map(([j, x]) => `${j} ${x}%`).join(", ") + ".")}
<h4>Langkah 2 — Waktu idle dan jumlah berhenti</h4>
${rumus(`idle_j     += Q ${X} dt ${X} (kendaraan j per SMP)      (kendaraan-detik)
berhenti_j += datang ${X} (kendaraan j per SMP)
              jika arah sedang merah / waktu hilang, ATAU antrean > 0`)}
${kecil("Kendaraan yang datang saat hijau dan antrean sudah habis tidak berhenti.")}
<h4>Langkah 3 — BBM dan CO₂</h4>
${rumus(`BBM_j = idle_j / 3600 × konsumsi_idle_j + berhenti_j × BBM_per_berhenti_j
CO₂  = Σ BBM_j × faktor emisi (bensin ${g(CO2_KG_PER_L.bensin)}, solar ${g(CO2_KG_PER_L.solar)} kg CO₂/L)`)}
<p><b>BBM per berhenti</b> dihitung dari energi kinetik yang harus dibangkitkan lagi:</p>
${rumus(`BBM_per_berhenti = ½ m v² / (efisiensi mesin ${X} energi per liter)
contoh mobil: ½ ${X} ${MASSA_KG.mobil} ${X} ${v.toFixed(1)}² / (${g(EFISIENSI.bensin)} ${X} ${g(ENERGI_MJ_PER_L.bensin)} MJ) = ${(mobil * 1000).toFixed(1)} ml`)}
${kecil(`Rumus ini mengabaikan gesekan dan hambatan udara, jadi hasilnya cenderung di bawah nilai sebenarnya (konservatif). Kecepatan acuan ${KECEPATAN_KMJ} km/jam.`)}
<h4>Nilai yang dipakai (asumsi, ubah di js/logika.js)</h4>
${rumus(`${L("jenis", 7)}${L("BBM", 8)}${R("idle", 6)}${" ".repeat(9)}${R("massa", 6)}${" ".repeat(6)}BBM/berhenti\n` + barisEmisi)}
${kecil("Kisaran umum dari literatur; cantumkan sumber yang Anda pakai di laporan.")}
<h3>Asumsi &amp; keterbatasan</h3>
<p>Waktu tempuh zona, arus jenuh, waktu hilang, konsumsi BBM, dan faktor emisi adalah asumsi yang
perlu dicatat. Angka absolut bergantung pada asumsi itu; yang paling bermakna adalah perbandingan
antar metode. Emisi hanya menghitung kendaraan TERTAHAN di simpang, bukan seluruh perjalanan.
Rekaman disarankan ≥ 5 menit.</p>`;
}

// ---------------- simulasi keputusan (interaktif) ----------------
function tabSimulasi(p) {
  const maks = Math.max(30, p.ambang_macet * 1.5);
  return `<p>Geser kepadatan kedua arah untuk melihat keputusan tiap metode beserta perhitungan lengkapnya.</p>
<div class="sim-geser">
  <label>Kepadatan Arah A <input type="range" id="sim-A" min="0" max="${maks}" step="0.1" value="12"><b id="sim-lA"></b></label>
  <label>Kepadatan Arah B <input type="range" id="sim-B" min="0" max="${maks}" step="0.1" value="3"><b id="sim-lB"></b></label>
  <div>Giliran hijau berikutnya:
    <label><input type="radio" name="sim-g" value="A" checked> Arah A</label>
    <label><input type="radio" name="sim-g" value="B"> Arah B</label></div>
</div>
<div class="tabel-gulir"><table class="tabel"><thead><tr><th>Metode</th><th class="angka">Hijau</th><th>Perhitungan</th></tr></thead>
<tbody id="sim-tabel"></tbody></table></div>
<p id="sim-simpulan" class="simpulan"></p>
<pre id="sim-langkah" class="langkah"></pre>`;
}

function hitungSimulasi(wadah, p, fz) {
  const k = { A: +wadah.querySelector("#sim-A").value, B: +wadah.querySelector("#sim-B").value };
  for (const a of "AB")
    wadah.querySelector(`#sim-l${a}`).textContent = `${k[a].toFixed(1)} SMP · ${statusDari(k[a], p).toUpperCase()}`;
  const gl = wadah.querySelector('input[name="sim-g"]:checked').value, m = gl === "A" ? "B" : "A";
  const total = p.siklus - 2 * p.kuning, lo = p.hmin, hi = p.hmax;
  const mentah = hijauProporsional(total, k[gl], k[m]);
  const prop = Math.min(hi, Math.max(lo, mentah));
  const r = fz.rinci(k[gl], k[m]), fzh = r.hasil;
  const batas = lo <= mentah && mentah <= hi ? "" : ` ${P_} dibatasi ke ${prop.toFixed(0)}`;
  wadah.querySelector("#sim-tabel").innerHTML = [
    ["Fixed-time", `${(total / 2).toFixed(0)} s`, `(${g(p.siklus)} ${MIN} 2${X}${g(p.kuning)}) / 2, tidak melihat kepadatan`],
    ["Proporsional", `${prop.toFixed(0)} s`, `${g(total)} ${X} ${k[gl].toFixed(1)} / (${k[gl].toFixed(1)} + ${k[m].toFixed(1)}) = ${mentah.toFixed(1)}${batas}`],
    ["Fuzzy", `${fzh.toFixed(0)} s`, "4 langkah Mamdani, rinciannya di bawah"],
  ].map((b) => `<tr><td>${b[0]}</td><td class="angka">${b[1]}</td><td>${esc(b[2])}</td></tr>`).join("");
  const kuat = r.aturan.reduce((a, b) => (b[5] > a[5] ? b : a));
  const alasan = kuat[5] > 0 ? ` Aturan terkuat: hijau ${kuat[0]} & merah ${kuat[1]} ${P_} ${kuat[2]} (${kuat[5].toFixed(2)}).` : "";
  wadah.querySelector("#sim-simpulan").textContent = `Arah ${gl} ${statusDari(k[gl], p)} (${k[gl].toFixed(1)} SMP), ` +
    `Arah ${m} ${statusDari(k[m], p)} (${k[m].toFixed(1)} SMP) ${P_} Fuzzy memberi Arah ${gl} hijau ${fzh.toFixed(0)} detik.${alasan}`;

  // langkah demi langkah
  const out = [];
  const baris = (s, aktif) => out.push(`<span class="${aktif ? "aktif" : "redup"}">${esc(s)}</span>`);
  out.push("<b>LANGKAH 1 — Fuzzifikasi</b>");
  for (const [peran, a] of [["hijau", gl], ["merah", m]]) {
    out.push(esc(`Arah ${a} (${peran}) = ${k[a].toFixed(1)} SMP`));
    for (const [nama, rm, v] of rumusKepadatan(p, fz, k[a])) baris(`   ${L(nama, 7)}= ${L(rm, 34)} = ${v.toFixed(2)}`, v > 0);
  }
  out.push("", "<b>LANGKAH 2 — Inferensi: kekuatan = min(μ hijau, μ merah)</b>");
  r.aturan.forEach(([gg, mm, o, a, b, w], n) =>
    baris(`   R${n + 1} hijau ${L(gg, 6)} DAN merah ${L(mm, 6)} ${P_} ${L(o, 7)}: min(${a.toFixed(2)}, ${b.toFixed(2)}) = ${w.toFixed(2)}${w > 0 ? "   ◄ aktif" : ""}`, w > 0));
  out.push("", "<b>LANGKAH 3 — Agregasi: max kekuatan per keluaran</b>");
  for (const [o, w] of Object.entries(r.kuat)) {
    const nomor = r.aturan.map((a, n) => [a, n + 1]).filter(([a]) => a[2] === o);
    baris(`   ${L(o, 8)}= max(R${nomor.map(([, n]) => n).join(", R")}) = max(${nomor.map(([a]) => a[5].toFixed(2)).join(", ")}) = ${w.toFixed(2)}`, w > 0);
  }
  const [y0, y1] = r.semesta;
  out.push("", "<b>LANGKAH 4 — Defuzzifikasi (centroid)</b>");
  if (r.bawah > 0) {
    out.push(esc(`   ${PengendaliFuzzy.N_TITIK} titik y dari ${f(y0)} s sampai ${f(y1)} s`),
      esc(`   Σ y·μ(y) = ${r.atas.toFixed(2)}`), esc(`   Σ μ(y)   = ${r.bawah.toFixed(2)}`),
      esc(`   hijau = ${r.atas.toFixed(2)} / ${r.bawah.toFixed(2)} = ${r.mentah.toFixed(2)} s`));
  } else out.push(esc(`   tidak ada aturan aktif ${P_} nilai tengah ${f((lo + hi) / 2)} s`));
  if (!(lo <= r.mentah && r.mentah <= hi)) out.push(esc(`   dibatasi ke [${g(lo)}, ${g(hi)}] ${P_} ${r.hasil.toFixed(2)} s`));
  baris(`   HASIL: Arah ${gl} mendapat hijau ${r.hasil.toFixed(0)} detik`, true);
  wadah.querySelector("#sim-langkah").innerHTML = out.join("\n");
}

/** Isi dialog Info. `grafikFuzzy(el, p)` menggambar grafik keanggotaan di tab Metode. */
export function isiInfo(wadah, p, grafikFuzzy) {
  const fz = new PengendaliFuzzy(p);
  const tab = [["Mulai cepat", tabMulai()], ["Kepadatan & SMP", tabSmp(p)], ["Metode", tabMetode(p, fz)],
    ["Simulasi keputusan", tabSimulasi(p)], ["Evaluasi & emisi", tabEvaluasi(p)]];
  wadah.innerHTML = `<div class="tab-bar" role="tablist">${tab.map(([j], n) =>
    `<button role="tab" data-n="${n}" aria-selected="${n === 0}">${j}</button>`).join("")}</div>` +
    tab.map(([, isi], n) => `<section class="tab-isi teks" data-n="${n}" ${n ? "hidden" : ""}>${isi}</section>`).join("");
  let fuzzyDigambar = false;
  wadah.querySelectorAll(".tab-bar button").forEach((b) => b.addEventListener("click", () => {
    wadah.querySelectorAll(".tab-bar button").forEach((x) => x.setAttribute("aria-selected", x === b));
    wadah.querySelectorAll(".tab-isi").forEach((s) => { s.hidden = s.dataset.n !== b.dataset.n; });
    if (b.dataset.n === "2" && !fuzzyDigambar) { fuzzyDigambar = true; grafikFuzzy(wadah.querySelector("#grafik-fuzzy"), p); }
  }));
  const hitung = () => hitungSimulasi(wadah, p, fz);
  wadah.querySelectorAll("#sim-A, #sim-B, input[name=sim-g]").forEach((el) => el.addEventListener("input", hitung));
  hitung();
}
