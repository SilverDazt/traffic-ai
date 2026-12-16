"""Deteksi kendaraan dengan YOLO di proses terpisah (satu proses per arah).

Proses terpisah membuat YOLO tidak berebut GIL dengan pemutar video. Tracking
(ByteTrack) sengaja tidak dipakai: kepadatan hanya butuh JUMLAH kendaraan per
frame, sedangkan tracker membuang deteksi yang belum terkonfirmasi.
"""
import multiprocessing as mp
import os

import cv2
import numpy as np

from konfigurasi import IOU, KELAS, MODEL, MODEL_OV


def siapkan_openvino():
    """Ekspor model ke OpenVINO sekali saja (jauh lebih cepat di CPU/GPU Intel).
    Hasil: path model OpenVINO, atau None bila paket openvino tidak ada."""
    try:
        import openvino  # noqa: F401
    except ImportError:
        return None
    if not os.path.isdir(MODEL_OV):
        from ultralytics import YOLO
        YOLO(MODEL).export(format="openvino", dynamic=True, half=False, verbose=False)
    return MODEL_OV if os.path.isdir(MODEL_OV) else None


def _pekerja(model, model_ov, conf, imgsz, benang, q_in, q_out):
    """Isi proses deteksi. Urutan perangkat: OpenVINO GPU -> OpenVINO CPU -> PyTorch CPU."""
    try:
        import torch
        torch.set_num_threads(benang)
        from ultralytics import YOLO
        uji = np.zeros((imgsz, imgsz, 3), np.uint8)
        yolo, perangkat, nama = None, None, "PyTorch CPU"
        if model_ov:
            for dev, n in (("xpu", "OpenVINO GPU"), ("cpu", "OpenVINO CPU")):
                try:
                    y = YOLO(model_ov, task="detect")
                    y.predict(uji, imgsz=imgsz, device=dev, verbose=False)   # pemanasan
                    yolo, perangkat, nama = y, dev, n
                    break
                except Exception:
                    pass
        if yolo is None:
            yolo = YOLO(model)
            yolo.predict(uji, imgsz=imgsz, verbose=False)
        q_out.put(("siap", nama))
    except Exception as e:
        q_out.put(f"Gagal memuat model: {e}")
        return
    kw = dict(conf=conf, iou=IOU, imgsz=imgsz, classes=list(KELAS), verbose=False)
    if perangkat:
        kw["device"] = perangkat
    while (frame := q_in.get()) is not None:
        try:
            b = yolo.predict(frame, **kw)[0].boxes
            q_out.put([(x1, y1, x2, y2, KELAS[c]) for (x1, y1, x2, y2), c in
                       zip(b.xyxy.tolist(), b.cls.int().tolist())])
        except Exception as e:
            q_out.put(f"Deteksi gagal: {e}")


class Detektor:
    """detektor(frame) -> [(x1, y1, x2, y2, label)] dalam koordinat frame."""

    def __init__(self, p, model_ov=None):
        ctx = mp.get_context("spawn")
        self.imgsz = p["imgsz"]
        self.backend = "?"
        self.siap = False
        benang = max(1, (os.cpu_count() or 4) // 4)
        self.q_in, self.q_out = ctx.Queue(), ctx.Queue()
        self.proc = ctx.Process(target=_pekerja, daemon=True,
                                args=(MODEL, model_ov, p["conf"], self.imgsz, benang,
                                      self.q_in, self.q_out))
        self.proc.start()

    def __call__(self, frame):
        if not self.siap:
            pesan = self.q_out.get(timeout=180)
            if not (isinstance(pesan, tuple) and pesan[0] == "siap"):
                raise RuntimeError(pesan)
            self.backend, self.siap = pesan[1], True
        h, w = frame.shape[:2]
        s = min(1.0, self.imgsz / max(h, w))      # kirim frame yang sudah diperkecil
        if s < 1.0:
            frame = cv2.resize(frame, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
        self.q_in.put(frame)
        hasil = self.q_out.get(timeout=60)
        if isinstance(hasil, str):
            raise RuntimeError(hasil)
        return [(x1 / s, y1 / s, x2 / s, y2 / s, lab) for x1, y1, x2, y2, lab in hasil]

    def tutup(self):
        try:
            self.q_in.put(None)
            self.proc.join(timeout=3)
        finally:
            if self.proc.is_alive():
                self.proc.terminate()
