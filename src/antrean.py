"""Model antrean, estimasi emisi, dan evaluasi tiga metode pada rekaman yang sama.

Video tidak bereaksi terhadap lampu simulasi, jadi dampak lampu diukur dengan
model antrean deterministik (fluida) yang memakai kepadatan hasil deteksi.
"""
import csv
import os

from konfigurasi import (BBM_PER_BERHENTI_L, CO2_KG_PER_L, CSV_EVALUASI, CSV_PERMINTAAN,
                         EMP, HILANG_AWAL, IDLE_L_PER_JAM, JENIS, JENIS_BBM, KOMPOSISI_AWAL,
                         MODE, NAMA_ARAH, URUTAN_EVAL, WARNA_METODE)
from pengendali import Pengendali, PengendaliFuzzy


def kendaraan_per_smp(jumlah):
    """Dari jumlah kendaraan per jenis (urutan JENIS) -> berapa kendaraan tiap jenis
    yang terkandung dalam 1 SMP antrean. Tanpa data: pakai KOMPOSISI_AWAL."""
    if not jumlah or sum(jumlah) <= 0:
        jumlah = [KOMPOSISI_AWAL[j] for j in JENIS]
    smp = sum(n * EMP[j] for n, j in zip(jumlah, JENIS))
    return [n / smp for n in jumlah]


class ModelAntrean:
    """Antrean tiap arah dalam SMP.

    - Kedatangan q = kepadatan / waktu tempuh zona (q = k x v).
    - Keberangkatan: arus jenuh saat hijau/kuning, kecuali HILANG_AWAL detik pertama hijau.
    - Tunda rata-rata = integral antrean terhadap waktu / jumlah kedatangan (hukum Little).
    - Kendaraan BERHENTI bila datang saat arahnya tidak dilayani atau masih ada antrean.
    - Emisi: BBM idle selama menunggu + BBM untuk berakselerasi lagi setelah berhenti.
    """

    def __init__(self, p):
        self.p = p
        self.antrean, self.tunda = [0.0, 0.0], [0.0, 0.0]
        self.datang, self.pergi, self.maks = [0.0, 0.0], [0.0, 0.0], [0.0, 0.0]
        self.idle = [[0.0] * len(JENIS) for _ in range(2)]     # kendaraan-detik menunggu
        self.henti = [[0.0] * len(JENIS) for _ in range(2)]    # jumlah kendaraan berhenti
        self.pakai_asumsi = False        # True bila komposisi tidak tersedia

    def tick(self, dt, dens, ctl, komposisi=(None, None)):
        for i in range(2):
            masuk = dens[i] / self.p["t_zona"] * dt
            dilayani = i == ctl.fase and (ctl.kuning or ctl.t_hijau >= HILANG_AWAL)
            berhenti = masuk if (not dilayani or self.antrean[i] > 1e-6) else 0.0
            self.antrean[i] += masuk
            self.datang[i] += masuk
            if dilayani:
                keluar = min(self.antrean[i], self.p["arus_jenuh"] * dt)
                self.antrean[i] -= keluar
                self.pergi[i] += keluar
            self.tunda[i] += self.antrean[i] * dt
            self.maks[i] = max(self.maks[i], self.antrean[i])
            if not komposisi[i] or sum(komposisi[i]) <= 0:
                self.pakai_asumsi = True
            per_smp = kendaraan_per_smp(komposisi[i])
            for k, n in enumerate(per_smp):
                self.idle[i][k] += self.antrean[i] * dt * n
                self.henti[i][k] += berhenti * n

    def _emisi(self, arah):
        """(kendaraan berhenti, BBM liter, CO2 kg) untuk daftar arah."""
        henti = bbm = co2 = 0.0
        for i in arah:
            for k, j in enumerate(JENIS):
                liter = (self.idle[i][k] / 3600 * IDLE_L_PER_JAM[j]
                         + self.henti[i][k] * BBM_PER_BERHENTI_L[j])
                henti += self.henti[i][k]
                bbm += liter
                co2 += liter * CO2_KG_PER_L[JENIS_BBM[j]]
        return henti, bbm, co2

    def hasil(self):
        """Metrik per arah ('A', 'B') dan gabungan ('total')."""
        def bagi(a, b):
            return a / b if b > 1e-9 else 0.0
        out = {}
        for i, k in enumerate("AB"):
            henti, bbm, co2 = self._emisi([i])
            out[k] = {"tunda": bagi(self.tunda[i], self.datang[i]),
                      "antrean_maks": self.maks[i], "sisa": self.antrean[i],
                      "lewat": self.pergi[i], "datang": self.datang[i],
                      "berhenti": henti, "bbm": bbm, "co2": co2}
        henti, bbm, co2 = self._emisi([0, 1])
        out["total"] = {"tunda": bagi(sum(self.tunda), sum(self.datang)),
                        "antrean_maks": max(self.maks), "sisa": sum(self.antrean),
                        "lewat": sum(self.pergi), "datang": sum(self.datang),
                        "berhenti": henti, "bbm": bbm, "co2": co2}
        out["komposisi_asumsi"] = self.pakai_asumsi
        return out


# ---- rekaman permintaan, tiap 0,5 s ----
# (waktu, kepadatan A, kepadatan B, A_mobil, A_motor, A_bus, A_truk, B_mobil, ...)
# Rekaman lama hanya 3 kolom pertama (tanpa komposisi).
KOLOM_PERMINTAAN = (["waktu_detik", "kepadatan_A_smp", "kepadatan_B_smp"]
                    + [f"{a}_{j}" for a in "AB" for j in JENIS])


def simpan_permintaan(seri, path=None):
    path = path or CSV_PERMINTAAN
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(KOLOM_PERMINTAAN[:len(seri[0])] if seri else KOLOM_PERMINTAAN)
        w.writerows([b[0]] + [round(x, 3) for x in b[1:]] for b in seri)


def muat_permintaan(path=None):
    with open(path or CSV_PERMINTAAN, encoding="utf-8") as f:
        baris = list(csv.reader(f))[1:]
    return [tuple(float(x) for x in b) for b in baris if b]


def komposisi_dari(baris):
    """Komposisi (A, B) dari satu baris rekaman, atau (None, None) untuk rekaman lama."""
    n = len(JENIS)
    if len(baris) < 3 + 2 * n:
        return None, None
    return baris[3:3 + n], baris[3 + n:3 + 2 * n]


# ---- evaluasi ----
def simulasikan(seri, p, mode, dt=0.1):
    """Putar ulang rekaman dengan satu metode -> (metrik, jejak antrean tiap 1 s).
    Semua metode menerima permintaan yang SAMA persis, jadi perbandingannya adil."""
    q = dict(p, mode=mode)
    kini = [seri[0][1], seri[0][2]]
    ctl = Pengendali(q, lambda: list(kini))
    model = ModelAntrean(q)
    jejak, hijau = [], {0: [], 1: []}
    k, t, t_sampel = 0, 0.0, 0.0
    fase_lama = ctl.nomor_fase
    while t < seri[-1][0]:
        t += dt
        while k + 1 < len(seri) and seri[k + 1][0] <= t:
            k += 1
        kini[:] = seri[k][1:3]
        i_lama, th_lama = ctl.fase, ctl.t_hijau
        ctl.tick(dt)
        if ctl.nomor_fase != fase_lama:              # satu fase hijau selesai
            hijau[i_lama].append(th_lama)
            fase_lama = ctl.nomor_fase
        model.tick(dt, kini, ctl, komposisi_dari(seri[k]))
        ctl.pesan.clear()
        if t >= t_sampel:
            jejak.append((t, model.antrean[0], model.antrean[1]))
            t_sampel += 1.0
    h = model.hasil()
    h["hijau_rata"] = [sum(v) / len(v) if v else 0.0 for v in (hijau[0], hijau[1])]
    h["jumlah_fase"] = ctl.nomor_fase
    h["durasi"] = seri[-1][0]
    return h, jejak


def evaluasi(seri, p):
    """Bandingkan ketiga metode -> {mode: (metrik, jejak)}; juga ditulis ke CSV_EVALUASI."""
    hasil = {m: simulasikan(seri, p, m) for m in MODE}
    os.makedirs(os.path.dirname(CSV_EVALUASI), exist_ok=True)
    with open(CSV_EVALUASI, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["metode", "tunda_rata_A_s_per_smp", "tunda_rata_B_s_per_smp",
                    "tunda_rata_gabungan", "antrean_maks_A_smp", "antrean_maks_B_smp",
                    "sisa_antrean_akhir_smp", "smp_lewat", "hijau_rata_A_s", "hijau_rata_B_s",
                    "jumlah_fase", "kendaraan_berhenti", "bbm_terbuang_liter", "co2_kg",
                    "co2_kg_per_jam", "komposisi"])
        for m, (h, _) in hasil.items():
            t = h["total"]
            w.writerow([m, round(h["A"]["tunda"], 2), round(h["B"]["tunda"], 2),
                        round(t["tunda"], 2), round(h["A"]["antrean_maks"], 1),
                        round(h["B"]["antrean_maks"], 1), round(t["sisa"], 1),
                        round(t["lewat"], 1), round(h["hijau_rata"][0], 1),
                        round(h["hijau_rata"][1], 1), h["jumlah_fase"],
                        round(t["berhenti"], 1), round(t["bbm"], 3), round(t["co2"], 3),
                        round(per_jam(t["co2"], h["durasi"]), 2),
                        "asumsi" if h["komposisi_asumsi"] else "rekaman"])
    return hasil


def per_jam(nilai, durasi):
    return nilai / durasi * 3600 if durasi > 0 else 0.0


# ---- grafik ----
TEKS_1, TEKS_2, GARIS_GRID = "#191919", "#666666", "#e6e6e6"


def _gaya_sumbu(ax):
    for sisi in ("top", "right"):
        ax.spines[sisi].set_visible(False)
    for sisi in ("left", "bottom"):
        ax.spines[sisi].set_color("#bbbbbb")
    ax.tick_params(colors=TEKS_2, labelsize=9)
    ax.grid(axis="y", color=GARIS_GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def buat_grafik(hasil, p, folder="results"):
    """Simpan grafik tunda, antrean, emisi, dan keanggotaan fuzzy (PNG) -> dict path."""
    from matplotlib.figure import Figure
    os.makedirs(folder, exist_ok=True)
    warna3 = list(WARNA_METODE.values())
    path = {k: os.path.join(folder, f) for k, f in (("tunda", "grafik_tunda.png"),
                                                    ("antrean", "grafik_antrean.png"),
                                                    ("emisi", "grafik_emisi.png"),
                                                    ("fuzzy", "fuzzy_keanggotaan.png"))}

    # 1) rata-rata tunda per arah & gabungan
    fig = Figure(figsize=(7.2, 3.6), dpi=110)
    ax = fig.add_subplot()
    kelompok = [("Arah A", "A"), ("Arah B", "B"), ("Gabungan", "total")]
    lebar = 0.26
    for n, m in enumerate(URUTAN_EVAL):
        nilai = [hasil[m][0][k]["tunda"] for _, k in kelompok]
        xs = [g + (n - 1) * (lebar + 0.02) for g in range(len(kelompok))]
        bar = ax.bar(xs, nilai, lebar, color=WARNA_METODE[m], label=m)
        ax.bar_label(bar, fmt="%.1f", padding=2, fontsize=8, color=TEKS_1)
    ax.set_xticks(range(len(kelompok)), [k for k, _ in kelompok])
    ax.set_ylabel("detik per SMP", color=TEKS_2, fontsize=9)
    ax.set_title("Rata-rata tunda kendaraan (model antrean)", color=TEKS_1, fontsize=11,
                 loc="left")
    _gaya_sumbu(ax)
    ax.legend(frameon=False, fontsize=9, ncols=3, loc="upper left", bbox_to_anchor=(0, -0.1))
    fig.tight_layout()
    fig.savefig(path["tunda"])

    # 2) panjang antrean terhadap waktu, satu panel per arah
    fig = Figure(figsize=(7.2, 4.7), dpi=110)
    axs = fig.subplots(2, 1, sharex=True)
    for i, ax in enumerate(axs):
        for m in URUTAN_EVAL:
            jejak = hasil[m][1]
            ax.plot([j[0] for j in jejak], [j[1 + i] for j in jejak], color=WARNA_METODE[m],
                    linewidth=1.6, label=m)
        ax.set_title(f"Antrean {NAMA_ARAH[i]} (SMP)", color=TEKS_1, fontsize=10, loc="left")
        _gaya_sumbu(ax)
        ax.set_ylim(bottom=0)
    axs[-1].set_xlabel("waktu simulasi (detik)", color=TEKS_2, fontsize=9)
    fig.legend(*axs[0].get_legend_handles_labels(), frameon=False, fontsize=9, ncols=3,
               loc="upper right")
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(path["antrean"])

    # 3) estimasi emisi CO2 per jam (satu nilai per metode)
    fig = Figure(figsize=(7.2, 3.4), dpi=110)
    ax = fig.add_subplot()
    nilai = [per_jam(hasil[m][0]["total"]["co2"], hasil[m][0]["durasi"]) for m in URUTAN_EVAL]
    bar = ax.bar(URUTAN_EVAL, nilai, 0.55, color=[WARNA_METODE[m] for m in URUTAN_EVAL])
    ax.bar_label(bar, fmt="%.2f", padding=2, fontsize=9, color=TEKS_1)
    ax.set_ylabel("kg CO₂ per jam", color=TEKS_2, fontsize=9)
    ax.set_ylim(0, max(nilai + [1e-6]) * 1.15)          # ruang untuk label di atas batang
    asumsi = any(hasil[m][0]["komposisi_asumsi"] for m in URUTAN_EVAL)
    ax.set_title("Estimasi emisi CO₂ kendaraan tertahan (idle + berhenti)"
                 + (" — komposisi asumsi" if asumsi else ""),
                 color=TEKS_1, fontsize=11, loc="left")
    _gaya_sumbu(ax)
    fig.tight_layout()
    fig.savefig(path["emisi"])

    # 4) fungsi keanggotaan fuzzy
    fz = PengendaliFuzzy(p)
    fig = Figure(figsize=(7.2, 3.3), dpi=110)
    a1, a2 = fig.subplots(1, 2)
    xmax = p["ambang_macet"] * 1.4
    xs = [xmax * k / 300 for k in range(301)]
    for n, lab in enumerate(["rendah", "sedang", "tinggi"]):
        a1.plot(xs, [fz.kepadatan(x)[lab] for x in xs], color=warna3[n], linewidth=2, label=lab)
    a1.set_title("Input: kepadatan (SMP)", color=TEKS_1, fontsize=10, loc="left")
    lo, hi = p["hmin"], p["hmax"]
    ys = [lo + (hi - lo) * k / 300 for k in range(301)]
    for n, lab in enumerate(["pendek", "sedang", "panjang"]):
        a2.plot(ys, [fz.durasi(y)[lab] for y in ys], color=warna3[n], linewidth=2, label=lab)
    a2.set_title("Output: durasi hijau (detik)", color=TEKS_1, fontsize=10, loc="left")
    for ax in (a1, a2):
        _gaya_sumbu(ax)
        ax.set_ylim(0, 1.08)
        ax.set_ylabel("derajat keanggotaan", color=TEKS_2, fontsize=8)
        ax.legend(frameon=False, fontsize=8, ncols=3, loc="upper center",
                  bbox_to_anchor=(0.5, -0.12))
    fig.tight_layout()
    fig.savefig(path["fuzzy"])
    return path
