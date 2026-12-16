"""Konstanta, parameter bawaan, dan fungsi kecil yang dipakai bersama."""

# ---- model deteksi ----
MODEL = "yolo26n.pt"
MODEL_OV = "yolo26n_openvino_model"      # ekspor OpenVINO (dibuat otomatis bila openvino ada)
IOU = 0.7
KELAS = {2: "mobil", 3: "motor", 5: "bus", 7: "truk"}   # kelas COCO yang dihitung

# Ekivalensi mobil penumpang (emp), simpang bersinyal, pendekat terlindung
# (PKJI 2023; MKJI 1997 memakai motor 0,2). Kepadatan dihitung dalam SMP.
EMP = {"mobil": 1.0, "motor": 0.15, "bus": 1.3, "truk": 1.3}
JENIS = ("mobil", "motor", "bus", "truk")   # urutan kolom komposisi

# ---- estimasi emisi (ASUMSI: kisaran umum literatur, kutip sumbernya di laporan) ----
JENIS_BBM = {"mobil": "bensin", "motor": "bensin", "bus": "solar", "truk": "solar"}
IDLE_L_PER_JAM = {"mobil": 0.8, "motor": 0.15, "bus": 2.5, "truk": 2.0}   # BBM saat mesin idle
CO2_KG_PER_L = {"bensin": 2.35, "solar": 2.69}                           # US EPA: 8.887 / 10.180 g per galon
# BBM ekstra tiap berhenti = energi untuk berakselerasi lagi ke kecepatan semula:
#   ½·m·v² / (efisiensi mesin × energi per liter). Mengabaikan gesekan, jadi konservatif.
MASSA_KG = {"mobil": 1200, "motor": 150, "bus": 12000, "truk": 10000}
KECEPATAN_KMJ = 40
EFISIENSI = {"bensin": 0.20, "solar": 0.30}
ENERGI_MJ_PER_L = {"bensin": 34.2, "solar": 38.6}
BBM_PER_BERHENTI_L = {
    j: 0.5 * MASSA_KG[j] * (KECEPATAN_KMJ / 3.6) ** 2
    / (EFISIENSI[JENIS_BBM[j]] * ENERGI_MJ_PER_L[JENIS_BBM[j]] * 1e6)
    for j in JENIS}
# Komposisi kendaraan (% jumlah) bila rekaman lama tidak menyimpan komposisi.
KOMPOSISI_AWAL = {"mobil": 25, "motor": 70, "bus": 2, "truk": 3}

# ---- pengendali ----
MODE = ["Fuzzy", "Proporsional", "Fixed-time"]
URUTAN_EVAL = ["Fixed-time", "Proporsional", "Fuzzy"]   # urutan di tabel & grafik
NAMA_ARAH = ["Arah A", "Arah B"]
HILANG_AWAL = 2.0          # detik pertama hijau: kendaraan baru mulai bergerak

PARAMETER_AWAL = dict(siklus=60, kuning=3, hmin=8, hmax=35, evaluasi=1, jendela=5,
                      ambang_padat=10, ambang_macet=20, imgsz=960, conf=0.2, t_zona=10,
                      arus_jenuh=3)

# ---- berkas ----
CSV_LOG = "results/fase_hijau.csv"
CSV_PERMINTAAN = "results/permintaan.csv"   # kepadatan tiap 0,5 s (bahan evaluasi)
CSV_EVALUASI = "results/evaluasi.csv"
FILE_ZONA = "zona.json"                     # zona deteksi per sumber video/kamera

# ---- tampilan ----
# Video ditampilkan sedikit tertunda agar kotak bisa diinterpolasi; besarnya adaptif.
TUNDA_MIN, TUNDA_AWAL, TUNDA_MAKS = 0.4, 0.8, 2.0
WARNA_STATUS_HEX = {"lancar": "#1e9e3a", "padat": "#e08a00", "macet": "#d62828"}
WARNA_LAMPU_HEX = {"merah": "#ff2a2a", "kuning": "#ffc400", "hijau": "#2ee05a"}
WARNA_LAMPU_MATI = "#3a3a3a"
WARNA_LAMPU_BGR = {"merah": (40, 40, 230), "kuning": (0, 196, 255), "hijau": (90, 224, 46)}
WARNA_ZONA_BGR = (0, 215, 255)
WARNA_KOTAK_AWAL = "#0096ff"
# Grafik: palet kategorikal tervalidasi (aman buta warna untuk 3 seri).
WARNA_METODE = {"Fixed-time": "#257de0", "Proporsional": "#f47230", "Fuzzy": "#00b894"}


def hex_ke_bgr(h):
    h = h.lstrip("#")
    return int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16)


def status_dari(kepadatan, p):
    if kepadatan >= p["ambang_macet"]:
        return "macet"
    if kepadatan >= p["ambang_padat"]:
        return "padat"
    return "lancar"
