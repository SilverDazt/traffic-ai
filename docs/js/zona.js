// Editor zona deteksi (poligon): tarik titik untuk memindah sudut, klik/ketuk garis tepi
// untuk menambah titik, klik kanan atau ketuk dua kali pada titik untuk menghapus (min. 3).
// Zona disimpan di localStorage per nama video / kamera.

const KUNCI = "traffic-ai:zona";

export function semuaZona() {
  try { return JSON.parse(localStorage.getItem(KUNCI)) || {}; } catch { return {}; }
}

export function muatZona(nama) {
  const z = semuaZona()[nama];
  return Array.isArray(z) && z.length >= 3 ? z : null;
}

export function simpanZona(nama, titik) {
  const semua = semuaZona();
  if (titik) semua[nama] = titik.map(([x, y]) => [Math.round(x), Math.round(y)]);
  else delete semua[nama];
  localStorage.setItem(KUNCI, JSON.stringify(semua));
}

/** Gabungkan zona dari file JSON (ekspor web, atau zona.json aplikasi desktop yang
 *  kuncinya path lengkap -> diambil nama filenya saja). Hasil: jumlah zona. */
export function imporZona(teks) {
  const data = JSON.parse(teks);
  const semua = semuaZona();
  let n = 0;
  for (const [k, v] of Object.entries(data)) {
    if (!Array.isArray(v) || v.length < 3) continue;
    semua[k.split(/[\\/]/).pop()] = v;
    n += 1;
  }
  localStorage.setItem(KUNCI, JSON.stringify(semua));
  return n;
}

/** Buka editor. sumber = {nama, live, url | stream}. Hasil Promise: titik, null (tanpa
 *  zona), atau undefined (batal). */
export function bukaEditorZona(sumber, titikAwal) {
  return new Promise((selesai) => {
    const dlg = document.getElementById("dlg-zona");
    const kanvas = dlg.querySelector("canvas");
    const ctx = kanvas.getContext("2d");
    const geser = dlg.querySelector("#zona-geser");
    const beku = dlg.querySelector("#zona-beku");
    dlg.querySelector("#zona-judul").textContent = `Atur zona — ${sumber.nama}`;
    dlg.querySelector("#zona-baris-geser").hidden = sumber.live;
    dlg.querySelector("#zona-baris-beku").hidden = !sumber.live;
    beku.checked = false;

    const video = document.createElement("video");
    video.muted = true; video.playsInline = true;
    if (sumber.live) video.srcObject = sumber.stream; else video.src = sumber.url;
    let titik = null, w = 0, h = 0, skala = 1, drag = -1, ketukTerakhir = [0, -1], animasi = 0;

    const persegi = () => {
      const mx = w * 0.15, my = h * 0.15;
      return [[mx, my], [w - mx, my], [w - mx, h - my], [mx, h - my]];
    };
    const ukurKanvas = () => {
      const lebar = Math.min(dlg.querySelector(".zona-kanvas").clientWidth || 800, 1100);
      const tinggiMaks = window.innerHeight * 0.62;
      skala = Math.min(lebar / w, tinggiMaks / h);
      const dpr = window.devicePixelRatio || 1;
      kanvas.style.width = `${w * skala}px`; kanvas.style.height = `${h * skala}px`;
      kanvas.width = Math.round(w * skala * dpr); kanvas.height = Math.round(h * skala * dpr);
      ctx.setTransform(dpr * skala, 0, 0, dpr * skala, 0, 0);
    };
    const gambar = () => {
      if (!w) return;
      ctx.drawImage(video, 0, 0, w, h);
      ctx.fillStyle = "rgba(0,0,0,0.25)";
      ctx.fillRect(0, 0, w, h);
      ctx.beginPath();
      titik.forEach(([x, y], n) => (n ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
      ctx.closePath();
      ctx.save();
      ctx.clip();
      ctx.drawImage(video, 0, 0, w, h);        // bagian dalam zona tampil terang
      ctx.restore();
      ctx.fillStyle = "rgba(255,215,0,0.12)";
      ctx.fill();
      ctx.strokeStyle = "#ffd700";
      ctx.lineWidth = 2 / skala;
      ctx.stroke();
      const r = 7 / skala;
      for (const [x, y] of titik) {
        ctx.beginPath();
        ctx.arc(x, y, r, 0, 2 * Math.PI);
        ctx.fillStyle = "#ffd700";
        ctx.fill();
        ctx.strokeStyle = "#000";
        ctx.lineWidth = 1.5 / skala;
        ctx.stroke();
      }
    };
    const loopLive = () => {
      if (!beku.checked) gambar();
      animasi = requestAnimationFrame(loopLive);
    };
    const posisi = (e) => {
      const r = kanvas.getBoundingClientRect();
      return [(e.clientX - r.left) / skala, (e.clientY - r.top) / skala];
    };
    const radius = (e) => (e.pointerType === "touch" ? 18 : 10) / skala;
    const titikDekat = (x, y, rad) => {
      let terbaik = -1, jarak = rad;
      titik.forEach(([px, py], n) => {
        const d = Math.hypot(px - x, py - y);
        if (d <= jarak) { jarak = d; terbaik = n; }
      });
      return terbaik;
    };
    const tepiDekat = (x, y, rad) => {
      let terbaik = -1, jarak = rad;
      titik.forEach(([ax, ay], n) => {
        const [bx, by] = titik[(n + 1) % titik.length];
        const L = (bx - ax) ** 2 + (by - ay) ** 2 || 1;
        const t = Math.max(0, Math.min(1, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / L));
        const d = Math.hypot(ax + t * (bx - ax) - x, ay + t * (by - ay) - y);
        if (d <= jarak) { jarak = d; terbaik = n; }
      });
      return terbaik;
    };
    const hapus = (n) => {
      if (n >= 0 && titik.length > 3) { titik.splice(n, 1); gambar(); }
    };

    kanvas.onpointerdown = (e) => {
      if (e.button === 2) return;
      const [x, y] = posisi(e), rad = radius(e);
      let n = titikDekat(x, y, rad);
      if (n >= 0) {
        const kini = performance.now();
        if (ketukTerakhir[1] === n && kini - ketukTerakhir[0] < 350) {   // ketuk dua kali
          hapus(n);
          ketukTerakhir = [0, -1];
          return;
        }
        ketukTerakhir = [kini, n];
      } else {
        const t = tepiDekat(x, y, rad);
        if (t < 0) return;
        titik.splice(t + 1, 0, [x, y]);
        n = t + 1;
        gambar();
      }
      drag = n;
      kanvas.setPointerCapture(e.pointerId);
    };
    kanvas.onpointermove = (e) => {
      const [x, y] = posisi(e);
      if (drag >= 0) {
        titik[drag] = [Math.max(0, Math.min(w - 1, x)), Math.max(0, Math.min(h - 1, y))];
        gambar();
      } else {
        const rad = radius(e);
        kanvas.style.cursor = titikDekat(x, y, rad) >= 0 ? "move" : tepiDekat(x, y, rad) >= 0 ? "copy" : "default";
      }
    };
    kanvas.onpointerup = kanvas.onpointercancel = () => { drag = -1; };
    kanvas.oncontextmenu = (e) => {
      e.preventDefault();
      const [x, y] = posisi(e);
      hapus(titikDekat(x, y, radius(e)));
    };
    geser.oninput = () => {
      if (video.duration) video.currentTime = (geser.value / 1000) * video.duration;
    };
    video.onseeked = gambar;

    const tutup = (hasil) => {
      cancelAnimationFrame(animasi);
      window.removeEventListener("resize", onResize);
      video.pause();
      video.removeAttribute("src"); video.srcObject = null;
      dlg.close();
      selesai(hasil);
    };
    const onResize = () => { ukurKanvas(); gambar(); };
    dlg.querySelector("#zona-reset").onclick = () => { titik = persegi(); gambar(); };
    dlg.querySelector("#zona-tanpa").onclick = () => tutup(null);
    dlg.querySelector("#zona-batal").onclick = () => tutup(undefined);
    dlg.querySelector("#zona-simpan").onclick = () => tutup(titik.map(([x, y]) => [Math.round(x), Math.round(y)]));
    dlg.oncancel = (e) => { e.preventDefault(); tutup(undefined); };

    video.onloadeddata = () => {
      w = video.videoWidth; h = video.videoHeight;
      titik = titikAwal ? titikAwal.map(([x, y]) => [x, y]) : persegi();
      ukurKanvas();
      if (sumber.live) { video.play(); loopLive(); }
      else { geser.value = 0; video.currentTime = 0.001; }
      gambar();
    };
    window.addEventListener("resize", onResize);
    dlg.showModal();
    if (sumber.live) video.play().catch(() => {});
  });
}
