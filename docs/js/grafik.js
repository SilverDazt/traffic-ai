// Grafik kanvas sederhana (batang berkelompok & garis) dengan tooltip saat kursor di atasnya.
// Gaya: tanda tipis, grid samar, warna = identitas metode, teks memakai warna teks.

const TEKS_1 = "#1f2328", TEKS_2 = "#5b6370", GRID = "#e7e9ed", DASAR = "#9aa1ab";
const HURUF = "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif";

function tickBagus(maks, n = 5) {
  if (!(maks > 0)) return [0, 1];
  const kasar = maks / n;
  const pangkat = 10 ** Math.floor(Math.log10(kasar));
  const langkah = [1, 2, 2.5, 5, 10].map((k) => k * pangkat).find((s) => s >= kasar);
  const atas = Math.ceil(maks / langkah) * langkah;
  const t = [];
  for (let v = 0; v <= atas + 1e-9; v += langkah) t.push(Number(v.toFixed(10)));
  return t;
}

const fmtSumbu = (v) => (Math.abs(v) >= 100 || Number.isInteger(v) ? v.toFixed(0) : String(Number(v.toFixed(2))));

function rounded(ctx, x, y, w, h, r) {           // batang: ujung atas membulat, dasar rata
  r = Math.min(r, w / 2, h);
  ctx.beginPath();
  ctx.moveTo(x, y + h);
  ctx.lineTo(x, y + r);
  ctx.arcTo(x, y, x + r, y, r);
  ctx.lineTo(x + w - r, y);
  ctx.arcTo(x + w, y, x + w, y + r, r);
  ctx.lineTo(x + w, y + h);
  ctx.closePath();
  ctx.fill();
}

/** Buat grafik di dalam `wadah`. spek.jenis = "batang" | "garis". */
export function buatGrafik(wadah, spek) {
  wadah.innerHTML = "";
  wadah.classList.add("grafik");
  const kanvas = document.createElement("canvas");
  const tip = document.createElement("div");
  tip.className = "tip";
  tip.hidden = true;
  wadah.append(kanvas, tip);
  const g = { kanvas, spek, area: [], hit: [] };

  const gambar = () => {
    const W = Math.max(300, Math.min(800, wadah.clientWidth || 720));
    const H = spek.tinggi ? spek.tinggi(W) : Math.round(W * 0.5);
    const dpr = Math.max(2, window.devicePixelRatio || 1);
    kanvas.width = W * dpr; kanvas.height = H * dpr;
    kanvas.style.width = `${W}px`; kanvas.style.height = `${H}px`;
    const ctx = kanvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, W, H);
    g.W = W; g.H = H; g.hit = []; g.area = [];
    // judul + legenda
    ctx.fillStyle = TEKS_1;
    ctx.font = `600 14px ${HURUF}`;
    ctx.textBaseline = "top";
    ctx.fillText(spek.judul, 12, 10);
    let y = 34;
    const legenda = spek.legenda || [];
    if (legenda.length >= 2) {
      ctx.font = `12px ${HURUF}`;
      let x = 12;
      for (const { nama, warna } of legenda) {
        ctx.fillStyle = warna;
        ctx.fillRect(x, y + 2, 10, 10);
        ctx.fillStyle = TEKS_2;
        ctx.fillText(nama, x + 15, y);
        x += 15 + ctx.measureText(nama).width + 18;
      }
      y += 22;
    }
    if (spek.jenis === "batang") gambarBatang(ctx, g, y);
    else gambarGaris(ctx, g, y);
  };

  // ---- tooltip ----
  kanvas.addEventListener("pointermove", (e) => {
    const r = kanvas.getBoundingClientRect();
    const x = e.clientX - r.left, y = e.clientY - r.top;
    const isi = spek.jenis === "batang" ? hoverBatang(g, x, y) : hoverGaris(g, x, y);
    if (!isi) { tip.hidden = true; return; }
    tip.innerHTML = isi;
    tip.hidden = false;
    const tw = tip.offsetWidth;
    tip.style.left = `${Math.min(x + 14, g.W - tw - 4)}px`;
    tip.style.top = `${Math.max(0, y - 10)}px`;
  });
  kanvas.addEventListener("pointerleave", () => {
    tip.hidden = true;
    if (g.silang != null) { g.silang = null; gambar(); }
  });
  g.gambar = gambar;
  g.png = (nama) => kanvas.toBlob((b) => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(b);
    a.download = nama;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  });
  gambar();
  return g;
}

function sumbuY(ctx, x0, x1, y0, y1, ticks, label) {
  const atas = ticks[ticks.length - 1];
  const sy = (v) => y1 - (v / atas) * (y1 - y0);
  ctx.font = `11px ${HURUF}`;
  ctx.textBaseline = "middle";
  ctx.textAlign = "right";
  for (const v of ticks) {
    ctx.strokeStyle = v === 0 ? DASAR : GRID;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(x0, Math.round(sy(v)) + 0.5);
    ctx.lineTo(x1, Math.round(sy(v)) + 0.5);
    ctx.stroke();
    ctx.fillStyle = TEKS_2;
    ctx.fillText(fmtSumbu(v), x0 - 6, sy(v));
  }
  if (label) {
    ctx.save();
    ctx.translate(12, (y0 + y1) / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.textAlign = "center";
    ctx.fillText(label, 0, 0);
    ctx.restore();
  }
  ctx.textAlign = "left";
  return sy;
}

// ---------------- batang berkelompok ----------------
function gambarBatang(ctx, g, yAtas) {
  const s = g.spek;
  const x0 = 58, x1 = g.W - 14, y0 = yAtas + 16, y1 = g.H - 30;
  const maks = Math.max(1e-6, ...s.seri.flatMap((q) => q.nilai));
  const sy = sumbuY(ctx, x0, x1, y0, y1, tickBagus(maks * 1.12), s.ylabel);
  const nk = s.kelompok.length, ns = s.seri.length;
  const lebarK = (x1 - x0) / nk;
  const lebarB = Math.min(56, (lebarK * 0.72 - 2 * (ns - 1)) / ns);
  ctx.textAlign = "center";
  s.kelompok.forEach((nama, k) => {
    const cx = x0 + lebarK * (k + 0.5);
    const kiri = cx - (ns * lebarB + 2 * (ns - 1)) / 2;
    s.seri.forEach((q, n) => {
      const v = q.nilai[k], x = kiri + n * (lebarB + 2), y = sy(v);
      ctx.fillStyle = q.warna;
      if (y1 - y > 0.5) rounded(ctx, x, y, lebarB, y1 - y, 4);
      ctx.fillStyle = TEKS_1;
      ctx.font = `11px ${HURUF}`;
      ctx.textBaseline = "bottom";
      ctx.fillText(s.fmt(v), x + lebarB / 2, y - 3);
      g.hit.push({ x, y: Math.min(y, y1 - 12) - 16, w: lebarB, h: y1 - Math.min(y, y1 - 12) + 16,
                   teks: `<b>${q.nama}</b>${nk > 1 ? ` · ${nama}` : ""}<br>${s.fmt(v)} ${s.satuan || ""}` });
    });
    if (nk > 1 || !s.sembunyiKelompok) {
      ctx.fillStyle = TEKS_2;
      ctx.font = `12px ${HURUF}`;
      ctx.textBaseline = "top";
      ctx.fillText(nama, cx, y1 + 8);
    }
  });
  ctx.textAlign = "left";
}

function hoverBatang(g, x, y) {
  const h = g.hit.find((b) => x >= b.x - 2 && x <= b.x + b.w + 2 && y >= b.y && y <= b.y + b.h);
  return h ? h.teks : null;
}

// ---------------- garis (satu atau beberapa panel) ----------------
function gambarGaris(ctx, g, yAtas) {
  const s = g.spek;
  const np = s.panel.length;
  const kolom = s.susun === "kolom";
  const xKiri = 58, xKanan = g.W - 14, yBawah = g.H - (s.xlabel ? 40 : 26);
  const jarak = 34;
  s.panel.forEach((pn, k) => {
    let x0, x1, y0, y1;
    if (kolom) {
      const lebar = (xKanan - xKiri - (np - 1) * 56) / np;
      x0 = xKiri + k * (lebar + 56); x1 = x0 + lebar; y0 = yAtas + 22; y1 = yBawah;
    } else {
      const tinggi = (yBawah - yAtas - np * 22 - (np - 1) * jarak) / np;
      x0 = xKiri; x1 = xKanan; y0 = yAtas + 22 + k * (tinggi + 22 + jarak); y1 = y0 + tinggi;
    }
    ctx.fillStyle = TEKS_1;
    ctx.font = `600 12px ${HURUF}`;
    ctx.textBaseline = "bottom";
    ctx.fillText(pn.judul, x0 - (kolom ? 40 : 46), y0 - 6);
    const semua = pn.seri.flatMap((q) => q.titik);
    const xmin = pn.xmin ?? Math.min(...semua.map((t) => t[0]));
    const xmax = pn.xmax ?? Math.max(...semua.map((t) => t[0]));
    const ymaks = pn.ymaks ?? Math.max(1e-6, ...semua.map((t) => t[1])) * 1.08;
    const ticks = pn.ticksY || tickBagus(ymaks, 4);
    const sy = sumbuY(ctx, x0, x1, y0, y1, ticks, k === 0 || kolom ? pn.ylabel : "");
    const sx = (v) => x0 + ((v - xmin) / (xmax - xmin || 1)) * (x1 - x0);
    // sumbu x
    if (kolom || k === np - 1) {
      ctx.fillStyle = TEKS_2;
      ctx.font = `11px ${HURUF}`;
      ctx.textBaseline = "top";
      ctx.textAlign = "center";
      const tx = tickBagus(xmax - xmin, kolom ? 4 : 6), langkahX = tx[1] - tx[0];
      for (let v = Math.ceil(xmin / langkahX - 1e-9) * langkahX; v <= xmax + 1e-9; v += langkahX)
        ctx.fillText(fmtSumbu(v), sx(v), y1 + 6);
      if (s.xlabel) ctx.fillText(pn.xlabel || s.xlabel, (x0 + x1) / 2, y1 + 22);
      ctx.textAlign = "left";
    }
    ctx.save();
    ctx.beginPath();
    ctx.rect(x0, y0 - 2, x1 - x0, y1 - y0 + 4);
    ctx.clip();
    ctx.lineWidth = 2;
    ctx.lineJoin = "round";
    for (const q of pn.seri) {
      ctx.strokeStyle = q.warna;
      ctx.beginPath();
      q.titik.forEach(([x, y], n) => (n ? ctx.lineTo(sx(x), sy(y)) : ctx.moveTo(sx(x), sy(y))));
      ctx.stroke();
    }
    ctx.restore();
    g.area.push({ x0, x1, y0, y1, sx, sy, xmin, xmax, pn });
  });
  // garis bantu (crosshair)
  if (g.silang != null) {
    const { k, xv } = g.silang;
    const a = g.area[k];
    if (a) {
      ctx.strokeStyle = DASAR;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(Math.round(a.sx(xv)) + 0.5, a.y0);
      ctx.lineTo(Math.round(a.sx(xv)) + 0.5, a.y1);
      ctx.stroke();
      for (const q of a.pn.seri) {
        const t = terdekat(q.titik, xv);
        if (!t) continue;
        ctx.fillStyle = q.warna;
        ctx.strokeStyle = "#fff";
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(a.sx(t[0]), a.sy(t[1]), 4, 0, 2 * Math.PI);
        ctx.fill();
        ctx.stroke();
      }
    }
  }
}

function terdekat(titik, xv) {
  let lo = 0, hi = titik.length - 1;
  if (hi < 0) return null;
  while (hi - lo > 1) {
    const m = (lo + hi) >> 1;
    if (titik[m][0] < xv) lo = m; else hi = m;
  }
  return Math.abs(titik[lo][0] - xv) <= Math.abs(titik[hi][0] - xv) ? titik[lo] : titik[hi];
}

function hoverGaris(g, x, y) {
  const k = g.area.findIndex((a) => x >= a.x0 && x <= a.x1 && y >= a.y0 - 10 && y <= a.y1 + 10);
  if (k < 0) {
    if (g.silang != null) { g.silang = null; g.gambar(); }
    return null;
  }
  const a = g.area[k];
  const xv = a.xmin + ((x - a.x0) / (a.x1 - a.x0)) * (a.xmax - a.xmin);
  const t0 = terdekat(a.pn.seri[0].titik, xv);
  g.silang = { k, xv: t0[0] };
  g.gambar();
  const s = g.spek;
  return `<b>${a.pn.judul}</b> · ${s.fmtX(t0[0])}<br>` + a.pn.seri.map((q) => {
    const t = terdekat(q.titik, xv);
    return `<span class="sw" style="background:${q.warna}"></span>${q.nama}: ${s.fmtY(t[1])}`;
  }).join("<br>");
}
