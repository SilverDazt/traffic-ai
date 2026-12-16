// Deteksi kendaraan dengan YOLO26n (ONNX) langsung di browser memakai ONNX Runtime Web.
// Urutan perangkat: WebGPU (GPU) -> WASM (CPU). Praproses dan NMS meniru Ultralytics
// (letterbox, ambang confidence, NMS per kelas, IoU 0,7) agar hasilnya sama dengan
// versi desktop.
import * as ort from "https://cdn.jsdelivr.net/npm/onnxruntime-web@1.20.1/dist/ort.webgpu.min.mjs";
import { KELAS } from "./logika.js";

ort.env.wasm.wasmPaths = "https://cdn.jsdelivr.net/npm/onnxruntime-web@1.20.1/dist/";
// Multi-thread WASM butuh "cross-origin isolation" (tidak tersedia di GitHub Pages).
ort.env.wasm.numThreads = self.crossOriginIsolated ? Math.min(4, navigator.hardwareConcurrency || 4) : 1;

const IOU = 0.7, MAKS_DET = 300, PAD = 114;

export class Detektor {
  /** Muat model; `perangkat` = "otomatis" | "webgpu" | "wasm". */
  static async buat(url, perangkat = "otomatis") {
    const pilihan = perangkat === "otomatis" ? ["webgpu", "wasm"] : [perangkat];
    let galat = null;
    for (const ep of pilihan) {
      if (ep === "webgpu" && !navigator.gpu) continue;
      try {
        const sesi = await ort.InferenceSession.create(url, { executionProviders: [ep] });
        const d = new Detektor(sesi, ep === "webgpu" ? "WebGPU (GPU)" : "WASM (CPU)");
        await d.deteksi(d._kanvasUji(), null, 640, 0.2);      // pemanasan
        return d;
      } catch (e) { galat = e; }
    }
    throw new Error(`Model tidak bisa dimuat: ${galat?.message || "perangkat tidak didukung"}`);
  }

  constructor(sesi, backend) {
    this.sesi = sesi;
    this.backend = backend;
    this.kanvas = document.createElement("canvas");
    this.ctx = this.kanvas.getContext("2d", { willReadFrequently: true });
    this.sibuk = Promise.resolve();
  }

  _kanvasUji() {
    const c = document.createElement("canvas");
    c.width = 640; c.height = 360;
    return c;
  }

  /** Deteksi pada `sumber` (video/canvas/gambar), hanya area `potong` {x, y, w, h}
   *  (null = seluruh gambar). Hasil: [[x1, y1, x2, y2, label]] dalam koordinat sumber.
   *  Panggilan berurutan (satu model dipakai bergantian oleh dua arah). */
  deteksi(sumber, potong, imgsz, conf) {
    const kerja = this.sibuk.then(() => this._deteksi(sumber, potong, imgsz, conf));
    this.sibuk = kerja.catch(() => {});
    return kerja;
  }

  async _deteksi(sumber, potong, imgsz, conf) {
    const sw = sumber.videoWidth || sumber.naturalWidth || sumber.width;
    const sh = sumber.videoHeight || sumber.naturalHeight || sumber.height;
    const c = potong || { x: 0, y: 0, w: sw, h: sh };
    // ---- letterbox (seperti Ultralytics, auto=True: padding minimal kelipatan 32) ----
    const r = imgsz / Math.max(c.w, c.h);
    const nw = Math.round(c.w * r), nh = Math.round(c.h * r);
    const dw = (imgsz - nw) % 32, dh = (imgsz - nh) % 32;
    const W = nw + dw, H = nh + dh;
    const kiri = Math.round(dw / 2 - 0.1), atas = Math.round(dh / 2 - 0.1);
    if (this.kanvas.width !== W || this.kanvas.height !== H) {
      this.kanvas.width = W; this.kanvas.height = H;
    }
    const ctx = this.ctx;
    ctx.fillStyle = `rgb(${PAD},${PAD},${PAD})`;
    ctx.fillRect(0, 0, W, H);
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = "medium";
    ctx.drawImage(sumber, c.x, c.y, c.w, c.h, kiri, atas, nw, nh);
    const px = ctx.getImageData(0, 0, W, H).data;
    const n = W * H, masukan = new Float32Array(3 * n);
    for (let i = 0, j = 0; i < n; i++, j += 4) {        // RGBA -> CHW RGB, 0..1
      masukan[i] = px[j] / 255;
      masukan[n + i] = px[j + 1] / 255;
      masukan[2 * n + i] = px[j + 2] / 255;
    }
    const tensor = new ort.Tensor("float32", masukan, [1, 3, H, W]);
    const hasil = await this.sesi.run({ [this.sesi.inputNames[0]]: tensor });
    const keluaran = hasil[this.sesi.outputNames[0]];
    const kotak = this._pascaproses(keluaran.data, keluaran.dims, conf);
    tensor.dispose?.(); keluaran.dispose?.();
    // kembalikan ke koordinat sumber
    return kotak.map(([x1, y1, x2, y2, , cls]) => [
      (x1 - kiri) / r + c.x, (y1 - atas) / r + c.y, (x2 - kiri) / r + c.x, (y2 - atas) / r + c.y,
      KELAS[cls]]);
  }

  /** Keluaran [1, 4+80, N] -> kotak setelah ambang & NMS per kelas. */
  _pascaproses(data, dims, conf) {
    const nk = dims[1] - 4, N = dims[2];
    const calon = [];
    for (let a = 0; a < N; a++) {
      let terbaik = -1, skor = conf;                     // kelas terbaik dari SEMUA kelas
      for (let k = 0; k < nk; k++) {
        const s = data[(4 + k) * N + a];
        if (s > skor) { skor = s; terbaik = k; }
      }
      if (terbaik < 0 || !(terbaik in KELAS)) continue;  // hanya mobil/motor/bus/truk
      const cx = data[a], cy = data[N + a], w = data[2 * N + a], h = data[3 * N + a];
      calon.push([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, skor, terbaik]);
    }
    calon.sort((p, q) => q[4] - p[4]);
    const simpan = [];
    const buang = new Uint8Array(calon.length);
    for (let i = 0; i < calon.length && simpan.length < MAKS_DET; i++) {
      if (buang[i]) continue;
      const a = calon[i];
      simpan.push(a);
      const luasA = (a[2] - a[0]) * (a[3] - a[1]);
      for (let j = i + 1; j < calon.length; j++) {
        const b = calon[j];
        if (buang[j] || b[5] !== a[5]) continue;          // NMS per kelas
        const iw = Math.min(a[2], b[2]) - Math.max(a[0], b[0]);
        const ih = Math.min(a[3], b[3]) - Math.max(a[1], b[1]);
        if (iw <= 0 || ih <= 0) continue;
        const irisan = iw * ih;
        const iou = irisan / (luasA + (b[2] - b[0]) * (b[3] - b[1]) - irisan);
        if (iou > IOU) buang[j] = 1;
      }
    }
    return simpan;
  }
}
