"""Jendela Info: panduan pemakaian dan penjelasan rinci algoritma perhitungan.

Semua angka contoh memakai pengaturan yang sedang terisi di jendela utama.
"""
import tkinter as tk
from tkinter import ttk

from konfigurasi import (BBM_PER_BERHENTI_L, CO2_KG_PER_L, EFISIENSI, EMP, ENERGI_MJ_PER_L,
                         HILANG_AWAL, IDLE_L_PER_JAM, JENIS, JENIS_BBM, KECEPATAN_KMJ,
                         KOMPOSISI_AWAL, MASSA_KG, status_dari)
from pengendali import PengendaliFuzzy, hijau_proporsional

MINUS, KALI, PANAH = "\u2212", "\u00d7", "\u2192"


def _tulis(t, *bagian):
    """bagian: teks biasa atau (teks, tag)."""
    for b in bagian:
        t.insert("end", *(b if isinstance(b, tuple) else (b,)))


def _gaya_teks(t):
    t.tag_configure("h", font=("Segoe UI", 12, "bold"), spacing1=10, spacing3=4)
    t.tag_configure("h2", font=("Segoe UI", 10, "bold"), spacing1=6, spacing3=2)
    t.tag_configure("b", font=("Segoe UI", 10, "bold"))
    t.tag_configure("kecil", font=("Segoe UI", 9), foreground="#666666")
    t.tag_configure("rumus", font=("Consolas", 10), background="#f3f3f3", lmargin1=12,
                    lmargin2=12)
    t.tag_configure("aktif", font=("Consolas", 10, "bold"), foreground="#0b7a3e",
                    background="#f3f3f3", lmargin1=12, lmargin2=12)
    t.tag_configure("redup", font=("Consolas", 10), foreground="#9a9a9a",
                    background="#f3f3f3", lmargin1=12, lmargin2=12)


def _f(x):
    """Angka ringkas: 5 bukan 5.0, 2.5 tetap 2.5."""
    return f"{x:g}" if abs(x - round(x, 2)) < 1e-9 else f"{x:.2f}"


class JendelaInfo(tk.Toplevel):
    def __init__(self, induk, p):
        super().__init__(induk)
        self.title("Info \u2014 Traffic AI")
        self.p = p
        self.fuzzy = PengendaliFuzzy(p)
        self.geometry("900x720")
        self.minsize(760, 560)
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=8, pady=8)
        self._tab_mulai(self._halaman(nb, "Mulai cepat"))
        self._tab_smp(self._halaman(nb, "Kepadatan & SMP"))
        self._tab_metode(self._halaman(nb, "Metode"))
        sim = ttk.Frame(nb, padding=10)
        nb.add(sim, text="Simulasi keputusan")
        self._tab_simulasi(sim)
        self._tab_evaluasi(self._halaman(nb, "Evaluasi"))
        ttk.Label(self, style="Kecil.TLabel", padding=(10, 0, 10, 8),
                  text="Angka di panduan ini memakai pengaturan yang sedang terisi di "
                       "jendela utama.").pack(anchor="w")

    def _halaman(self, nb, judul):
        """Tab berisi teks berformat (read-only) dengan scrollbar."""
        fr = ttk.Frame(nb)
        nb.add(fr, text=judul)
        t = tk.Text(fr, wrap="word", font=("Segoe UI", 10), relief="flat", padx=14, pady=10,
                    background="#ffffff", spacing1=2, spacing3=2, tabs=("170",))
        sb = ttk.Scrollbar(fr, command=t.yview)
        t.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        t.pack(fill="both", expand=True)
        _gaya_teks(t)
        t.after_idle(lambda: t.configure(state="disabled"))
        return t

    # ---- rumus keanggotaan (dipakai beberapa tab) ----
    def _rumus_kepadatan(self, x):
        """Baris perhitungan derajat keanggotaan kepadatan x untuk tiap himpunan."""
        P, M = self.p["ambang_padat"], self.p["ambang_macet"]
        h, mu = 0.5 * P, self.fuzzy.kepadatan(x)
        X = _f(x)
        if x <= h:
            r = f"{X} \u2264 {_f(h)}  {PANAH} 1"
        elif x >= P:
            r = f"{X} \u2265 {_f(P)}  {PANAH} 0"
        else:
            r = f"({_f(P)} {MINUS} {X}) / ({_f(P)} {MINUS} {_f(h)})"
        if x <= h or x >= M:
            s = f"di luar {_f(h)}\u2013{_f(M)}  {PANAH} 0"
        elif x <= P:
            s = f"({X} {MINUS} {_f(h)}) / ({_f(P)} {MINUS} {_f(h)})"
        else:
            s = f"({_f(M)} {MINUS} {X}) / ({_f(M)} {MINUS} {_f(P)})"
        if x <= P:
            t = f"{X} \u2264 {_f(P)}  {PANAH} 0"
        elif x >= M:
            t = f"{X} \u2265 {_f(M)}  {PANAH} 1"
        else:
            t = f"({X} {MINUS} {_f(P)}) / ({_f(M)} {MINUS} {_f(P)})"
        return [("rendah", r, mu["rendah"]), ("sedang", s, mu["sedang"]),
                ("tinggi", t, mu["tinggi"])]

    # ================= tab teks =================
    def _tab_mulai(self, t):
        _tulis(t, ("Mulai cepat\n", "h"),
               "1.  Pada Arah A dan Arah B, klik ", ("Video\u2026", "b"),
               " lalu pilih rekaman, atau ", ("Kamera\u2026", "b"),
               " untuk kamera langsung (webcam/USB, atau HP lewat URL aplikasi kamera "
               "IP). Satu kamera boleh dipakai untuk kedua arah saat uji coba.\n",
               "2.  Gambar ", ("zona", "b"), " (area hitung) dengan menarik titik-titik "
               "sudutnya. Klik garis tepi untuk menambah titik, klik kanan untuk "
               "menghapus. Zona tersimpan otomatis per video.\n",
               "3.  Pilih ", ("Metode", "b"), " pengendali, lalu tekan ", ("Mulai", "b"), ".\n",
               "4.  Biarkan berjalan beberapa menit, lalu tekan ", ("Berhenti", "b"),
               ". Kepadatan selama simulasi direkam.\n",
               "5.  Tekan ", ("Evaluasi", "b"), " untuk membandingkan ketiga metode "
               "pada rekaman yang sama.\n",
               ("Membaca panel\n", "h"),
               ("Lampu & angka besar", "b"), "\tsisa waktu lampu saat ini. Pada arah "
               "merah, angka bertanda ~ adalah perkiraan (bisa berubah karena "
               "evaluasi ulang).\n",
               ("Status", "b"), "\tLANCAR / PADAT / MACET menurut kepadatan.\n",
               ("Kendaraan", "b"), "\tjumlah kendaraan di zona saat ini dan nilai SMP-nya.\n",
               ("Kepadatan", "b"), "\trata-rata SMP di zona selama jendela waktu. "
               "Inilah masukan pengendali.\n",
               ("Antrean", "b"), "\tpanjang antrean menurut model antrean (lihat tab "
               "Evaluasi).\n",
               ("Rencana hijau", "b"), "\tdurasi hijau yang sedang direncanakan "
               "(hanya untuk arah yang hijau).\n",
               ("Bingkai video", "b"), "\twarnanya mengikuti lampu arah tersebut.\n",
               ("Urutan kerja program\n", "h"),
               ("video/kamera " + PANAH + " deteksi YOLO " + PANAH + " kendaraan di zona "
                + PANAH + " SMP " + PANAH + " kepadatan (rata-rata jendela)\n"
                + PANAH + " pengendali (durasi hijau) " + PANAH + " lampu simulasi "
                + PANAH + " model antrean " + PANAH + " evaluasi\n", "rumus"),
               "Tab berikutnya menjelaskan rumus tiap tahap secara rinci.\n")

    def _tab_smp(self, t):
        p = self.p
        _tulis(t, ("Apa itu SMP?\n", "h"),
               ("SMP (Satuan Mobil Penumpang)", "b"), " menyetarakan berbagai jenis "
               "kendaraan dengan satu mobil penumpang, karena tiap jenis memakai ruang "
               "jalan dan waktu hijau yang berbeda. Nilai pengalinya disebut ",
               ("emp", "b"), " (ekivalensi mobil penumpang). Nilai yang dipakai: simpang "
               "bersinyal, pendekat terlindung (MKJI 1997 / PKJI 2023).\n\n")
        for jenis, nilai in EMP.items():
            _tulis(t, (f"    {jenis.capitalize()}", "b"), f"\t{nilai:g} SMP\n")
        _tulis(t, ("Langkah 1 \u2014 Deteksi kendaraan\n", "h"),
               "Tiap frame (yang terbaru) dikirim ke YOLO26n. Agar kendaraan tampak lebih "
               "besar, hanya kotak pembatas zona (ditambah margin 5%) yang dikirim, "
               f"diperkecil ke sisi terpanjang {p['imgsz']:g} px. Deteksi diterima bila "
               f"skornya \u2265 {p['conf']:g}; kelas yang dihitung: mobil, motor, bus, truk.\n",
               ("Langkah 2 \u2014 Apakah kendaraan di dalam zona?\n", "h"),
               "Yang diuji adalah titik ", ("tengah-bawah", "b"), " kotak (tempat ban "
               "menyentuh jalan), bukan seluruh kotak:\n",
               ("titik = ((x1 + x2) / 2 , y2)\n"
                "dihitung jika titik berada di dalam poligon zona\n", "rumus"),
               ("Langkah 3 \u2014 SMP satu frame\n", "h"),
               ("SMP_frame = \u03a3 emp(jenis kendaraan) untuk semua kendaraan di zona\n",
                "rumus"),
               ("Contoh: 4 mobil + 10 motor + 1 bus = 4\u00d71,0 + 10\u00d70,2 + 1\u00d71,3 "
                "= 7,3 SMP\n", "kecil"),
               ("Langkah 4 \u2014 Kepadatan (masukan pengendali)\n", "h"),
               "Jumlah kendaraan di satu frame naik-turun (kendaraan tertutup, deteksi "
               "berkedip), jadi dipakai rata-rata semua deteksi dalam ",
               (f"jendela {p['jendela']:g} detik", "b"), " terakhir:\n",
               (f"Kepadatan = (SMP_1 + SMP_2 + \u2026 + SMP_n) / n\n"
                f"n = jumlah deteksi dalam {p['jendela']:g} s terakhir "
                f"(\u00b1 10\u201320 deteksi per detik)\n", "rumus"),
               ("Contoh: 4 deteksi terakhir 7,3 \u00b7 8,1 \u00b7 6,9 \u00b7 7,7 SMP " +
                PANAH + " kepadatan = 30,0 / 4 = 7,5 SMP\n", "kecil"),
               ("Langkah 5 \u2014 Status kepadatan\n", "h"),
               ("    LANCAR", "b"), f"\tkepadatan < {p['ambang_padat']:g} SMP\n",
               ("    PADAT", "b"), f"\t{p['ambang_padat']:g} \u2264 kepadatan < "
               f"{p['ambang_macet']:g} SMP\n",
               ("    MACET", "b"), f"\tkepadatan \u2265 {p['ambang_macet']:g} SMP\n",
               ("\nAmbang ini juga menjadi batas himpunan fuzzy (tab Metode). Sebaiknya "
                "dikalibrasi dari rekaman lokasi sendiri dan dicatat di laporan.\n", "kecil"))

    def _tab_metode(self, t):
        p = self.p
        total = p["siklus"] - 2 * p["kuning"]
        P, M = p["ambang_padat"], p["ambang_macet"]
        lo, hi = p["hmin"], p["hmax"]
        mid, w = (lo + hi) / 2, (hi - lo) / 2
        h = 0.5 * P                      # kepadatan "rendah" penuh sampai titik ini
        _tulis(t, ("Kapan keputusan dibuat?\n", "h"),
               "Urutan lampu: A hijau " + PANAH + f" A kuning ({p['kuning']:g} s) " + PANAH +
               " B hijau " + PANAH + " B kuning " + PANAH + " A hijau \u2026\n",
               ("1. Saat lampu berganti", "b"), "\tdurasi hijau arah berikutnya "
               "dihitung dari kepadatan terbaru kedua arah.\n",
               ("2. Selama hijau berjalan", "b"), "\t(hanya Fuzzy & Proporsional) "
               "rencana dihitung ulang:\n",
               (f"setiap {p['evaluasi']:g} s, setelah hijau berjalan \u2265 {lo:g} s:\n"
                "    baru = hitung durasi dari kepadatan TERBARU\n"
                "    baru = max(baru, waktu hijau yang sudah berjalan)\n"
                "    jika |baru \u2212 rencana| < 1 s : abaikan   (anti goyang)\n"
                "    selain itu rencana = baru  (dipotong / diperpanjang)\n", "rumus"),
               ("3. Hitung mundur arah merah", "b"), "\t= sisa hijau arah lain + kuning. "
               "Karena rencana bisa berubah, angkanya ditandai ~ (perkiraan).\n",

               ("1. Fixed-time (pembanding)\n", "h"),
               "Hijau tetap, tidak melihat kepadatan.\n",
               (f"hijau = (siklus {MINUS} 2 {KALI} kuning) / 2 = ({p['siklus']:g} {MINUS} "
                f"2{KALI}{p['kuning']:g}) / 2 = {total / 2:g} s\n", "rumus"),

               ("2. Proporsional\n", "h"),
               "Total waktu hijau satu siklus dibagi sebanding kepadatan.\n",
               (f"hijau_i = {total:g} {KALI} K_i / (K_A + K_B)\n"
                f"lalu dibatasi: jika < {lo:g} s {PANAH} {lo:g} s ; jika > {hi:g} s "
                f"{PANAH} {hi:g} s\n"
                f"jika K_A + K_B = 0 {PANAH} {total / 2:g} s\n", "rumus"),
               ("Contoh: K_A = 12, K_B = 4 " + PANAH + f" hijau_A = {total:g} {KALI} 12 / 16 "
                f"= {_f(total * 12 / 16)} s " + PANAH + f" dibatasi {_f(min(hi, max(lo, total * 12 / 16)))} s; "
                f"hijau_B = {total:g} {KALI} 4 / 16 = {_f(total * 4 / 16)} s " + PANAH +
                f" {_f(min(hi, max(lo, total * 4 / 16)))} s\n", "kecil"),
               "Kelemahannya: hanya melihat perbandingan, bukan seberapa padat. 2 vs 1 "
               "SMP dan 20 vs 10 SMP menghasilkan hijau yang sama.\n",

               ("3. Logika Fuzzy (Mamdani)\n", "h"),
               "Dua masukan: kepadatan arah yang akan ", ("HIJAU", "b"), " dan arah yang ",
               ("MERAH", "b"), " (menunggu). Satu keluaran: durasi hijau. Prosesnya empat "
               "langkah:\n",
               ("Langkah 1 \u2014 Fuzzifikasi\n", "h2"),
               "Kepadatan x (SMP) diubah menjadi derajat keanggotaan 0\u20131 pada tiga "
               "himpunan:\n",
               ("".join(f"{a:<12}{b:<24}{c}\n" for a, b, c in [
                   ("rendah(x) =", "1", f"jika x \u2264 {_f(h)}"),
                   ("", f"({_f(P)} {MINUS} x) / {_f(P - h)}", f"jika {_f(h)} < x < {_f(P)}"),
                   ("", "0", f"jika x \u2265 {_f(P)}"),
                   ("sedang(x) =", f"(x {MINUS} {_f(h)}) / {_f(P - h)}",
                    f"jika {_f(h)} < x \u2264 {_f(P)}"),
                   ("", f"({_f(M)} {MINUS} x) / {_f(M - P)}", f"jika {_f(P)} < x < {_f(M)}"),
                   ("", "0", "selain itu"),
                   ("tinggi(x) =", "0", f"jika x \u2264 {_f(P)}"),
                   ("", f"(x {MINUS} {_f(P)}) / {_f(M - P)}", f"jika {_f(P)} < x < {_f(M)}"),
                   ("", "1", f"jika x \u2265 {_f(M)}")]), "rumus"))
        _tulis(t, ("Contoh x = 12 SMP: ", "kecil"))
        _tulis(t, ("  ".join(f"{n} = {_f(v)}" for n, _, v in self._rumus_kepadatan(12.0))
                   + "\n", "kecil"),
               ("Langkah 2 \u2014 Inferensi (9 aturan JIKA\u2013MAKA)\n", "h2"),
               "Kekuatan tiap aturan = ", ("min", "b"), "(derajat hijau, derajat merah), "
               "karena dihubungkan dengan DAN:\n")
        for n, (g, m, o) in enumerate(PengendaliFuzzy.ATURAN, 1):
            _tulis(t, (f"R{n}  JIKA hijau {g:<6} DAN merah {m:<6} MAKA durasi {o}\n", "rumus"))
        _tulis(t, ("Logika aturannya: arah hijau sepi " + PANAH + " hijau pendek; arah hijau "
                   "lebih padat dari yang menunggu " + PANAH + " hijau panjang; keduanya "
                   "sama padat " + PANAH + " sedang.\n", "kecil"),
               ("Langkah 3 \u2014 Agregasi\n", "h2"),
               "Aturan dengan keluaran sama digabung dengan ", ("max", "b"), ":\n",
               ("kuat(pendek)  = max(R1, R2, R3, R6)\n"
                "kuat(sedang)  = max(R5, R9)\n"
                "kuat(panjang) = max(R4, R7, R8)\n", "rumus"),
               ("Langkah 4 \u2014 Defuzzifikasi (centroid)\n", "h2"),
               "Himpunan keluaran berbentuk segitiga (detik):\n",
               (f"pendek  = segitiga({_f(lo - w)}, {_f(lo)}, {_f(mid)})    puncak di hijau min\n"
                f"sedang  = segitiga({_f(lo)}, {_f(mid)}, {_f(hi)})    puncak di tengah\n"
                f"panjang = segitiga({_f(mid)}, {_f(hi)}, {_f(hi + w)})    puncak di hijau maks\n",
                "rumus"),
               "Tiap segitiga dipotong setinggi kekuatannya, lalu digabung (max) menjadi satu "
               "bentuk. Durasi hijau = titik berat bentuk itu, dihitung pada "
               f"{PengendaliFuzzy.N_TITIK} titik y dari {_f(lo - w)} s sampai {_f(hi + w)} s:\n",
               (f"\u03bc(y)   = max( min(kuat(o), o(y)) )  untuk o = pendek, sedang, panjang\n"
                f"hijau  = \u03a3 y\u00b7\u03bc(y) / \u03a3 \u03bc(y)\n"
                f"lalu dibatasi ke [{lo:g}, {hi:g}] s\n", "rumus"),
               ("Semesta keluaran sengaja diperlebar setengah rentang di kedua sisi "
                f"({_f(lo - w)}\u2013{_f(hi + w)} s). Tanpa itu, titik berat tidak pernah "
                f"bisa mencapai {lo:g} s atau {hi:g} s.\n", "kecil"),
               ("\nLihat contoh dengan angka lengkap di tab Simulasi keputusan.\n", "b"))

    def _tab_evaluasi(self, t):
        p = self.p
        T, S = p["t_zona"], p["arus_jenuh"]
        K = 12.0
        q = K / T
        merah = (p["siklus"] - 2 * p["kuning"]) / 2 + p["kuning"]
        tumpuk = q * merah
        habis = tumpuk / (S - q) if S > q else float("inf")
        _tulis(t, ("Mengapa perlu model antrean?\n", "h"),
               "Video adalah rekaman, jadi kendaraan di dalamnya tidak benar-benar "
               "berhenti mengikuti lampu simulasi. Untuk mengukur dampak lampu, dipakai "
               "model antrean (model fluida deterministik) yang memakai kepadatan hasil "
               "deteksi sebagai permintaan.\n",
               ("Rumus tiap langkah (dt = 0,1 detik), untuk tiap arah\n", "h"),
               (f"datang  = K / T_zona {KALI} dt             K = kepadatan saat itu, "
                f"T_zona = {T:g} s\n"
                f"Q       = Q + datang                  Q = antrean (SMP)\n"
                f"jika hijau (setelah {HILANG_AWAL:g} s pertama) atau kuning:\n"
                f"    keluar = min(Q, S {KALI} dt)            S = arus jenuh = {S:g} SMP/s\n"
                f"    Q      = Q {MINUS} keluar\n"
                f"tunda_total = tunda_total + Q {KALI} dt\n", "rumus"),
               ("Hasil akhir\n", "h2"),
               ("tunda rata-rata  = tunda_total / \u03a3 datang      (detik per SMP)\n"
                "antrean maks     = Q terbesar selama simulasi\n"
                "sisa antrean     = Q pada akhir simulasi\n"
                "tunda gabungan   = (tunda_total A + B) / (\u03a3 datang A + B)\n", "rumus"),
               ("Rumus tunda ini mengikuti hukum Little: luas di bawah kurva antrean "
                "dibagi jumlah kendaraan yang datang.\n", "kecil"),
               ("Asal rumus\n", "h2"),
               ("Kedatangan", "b"), "\tkendaraan di zona (K) melintas zona dalam T_zona "
               "detik, jadi tiap detik datang K / T_zona (hubungan arus = kepadatan "
               f"{KALI} kecepatan).\n",
               ("Keberangkatan", "b"), f"\tsaat hijau, paling banyak {S:g} SMP/s bisa "
               f"lewat. {HILANG_AWAL:g} s pertama hijau tidak ada yang lewat (waktu "
               "kendaraan mulai bergerak).\n",
               (f"Contoh angka (K = {_f(K)} SMP)\n", "h2"),
               (f"kedatangan q = {_f(K)} / {T:g} = {_f(q)} SMP/s\n"
                f"Fixed-time: merah \u00b1 {_f(merah)} s {PANAH} antrean menumpuk "
                f"{_f(q)} {KALI} {_f(merah)} = {_f(tumpuk)} SMP\n"
                + (f"saat hijau antrean berkurang {_f(S)} {MINUS} {_f(q)} = {_f(S - q)} SMP/s "
                   f"{PANAH} habis setelah {_f(tumpuk)} / {_f(S - q)} \u2248 {habis:.0f} s "
                   f"(+ {HILANG_AWAL:g} s waktu hilang)\n" if S > q else
                   "kedatangan \u2265 arus jenuh: antrean tidak pernah habis\n"), "rumus"),
               ("Cara evaluasi\n", "h"),
               "Selama simulasi, kepadatan kedua arah direkam tiap 0,5 detik "
               "(results/permintaan.csv). Tombol ", ("Evaluasi", "b"), " memutar ulang "
               "rekaman yang sama persis dengan ketiga metode, masing-masing dengan "
               "pengendali dan model antrean di atas. Karena permintaannya identik, "
               "perbedaan hasil murni berasal dari metodenya. Semakin kecil tunda dan "
               "antrean, semakin baik.\n",
               ("Membaca hasil\n", "h"),
               ("Tunda (s/SMP)", "b"), "\trata-rata lama menunggu tiap kendaraan.\n",
               ("Antrean maks", "b"), "\tantrean terpanjang selama simulasi.\n",
               ("Sisa antrean", "b"), "\tkendaraan yang masih menunggu di akhir.\n",
               ("Hijau rata", "b"), "\trata-rata durasi hijau yang diberikan.\n",
               ("Kendaraan berhenti", "b"), "\tkendaraan yang terpaksa berhenti (lihat di "
               "bawah).\n",
               ("CO\u2082 per jam", "b"), "\testimasi emisi kendaraan tertahan, "
               "disetarakan per jam agar rekaman berbeda panjang bisa dibandingkan.\n")
        self._tulis_emisi(t)
        _tulis(t, ("Asumsi & keterbatasan\n", "h"),
               "Waktu tempuh zona, arus jenuh, waktu hilang, konsumsi BBM, dan faktor emisi "
               "adalah asumsi yang perlu dicatat. Angka absolut bergantung pada asumsi itu; "
               "yang paling bermakna adalah perbandingan antar metode. Emisi hanya "
               "menghitung kendaraan TERTAHAN di simpang, bukan seluruh perjalanan. "
               "Rekaman disarankan \u2265 5 menit.\n")

    def _tulis_emisi(self, t):
        baris = "".join(
            f"{j:<7}{JENIS_BBM[j]:<8}{IDLE_L_PER_JAM[j]:>6g} L/jam   "
            f"{MASSA_KG[j]:>6} kg   {BBM_PER_BERHENTI_L[j] * 1000:>6.1f} ml\n" for j in JENIS)
        v = KECEPATAN_KMJ / 3.6
        mobil = BBM_PER_BERHENTI_L["mobil"]
        _tulis(t, ("Estimasi emisi CO\u2082 (dampak lingkungan)\n", "h"),
               "Tujuan sistem ini adalah mengurangi kemacetan, dan dengan itu mengurangi "
               "BBM yang terbuang karena lampu merah yang tidak sesuai. Ada dua sumber "
               "pemborosan yang dihitung dari model antrean:\n",
               ("1. Mesin idle saat menunggu", "b"), "\tsemakin lama dan semakin panjang "
               "antrean, semakin banyak BBM terbakar tanpa bergerak.\n",
               ("2. Berhenti lalu jalan lagi", "b"), "\tkendaraan yang berhenti harus "
               "berakselerasi lagi ke kecepatan semula.\n",
               ("Langkah 1 \u2014 Komposisi kendaraan\n", "h2"),
               "Antrean dihitung dalam SMP, padahal emisi tiap jenis berbeda. Jumlah "
               "kendaraan per jenis di zona (hasil deteksi, rata-rata jendela) ikut direkam, "
               "lalu dipakai untuk mengubah SMP menjadi jumlah kendaraan:\n",
               ("kendaraan jenis j per 1 SMP = n_j / \u03a3 (n_k \u00d7 emp_k)\n", "rumus"),
               ("Rekaman lama tanpa data jenis kendaraan memakai komposisi asumsi: " +
                ", ".join(f"{j} {v_}%" for j, v_ in KOMPOSISI_AWAL.items()) + ".\n", "kecil"),
               ("Langkah 2 \u2014 Waktu idle dan jumlah berhenti\n", "h2"),
               (f"idle_j     += Q {KALI} dt {KALI} (kendaraan j per SMP)      "
                "(kendaraan-detik)\n"
                f"berhenti_j += datang {KALI} (kendaraan j per SMP)\n"
                "              jika arah sedang merah / waktu hilang, ATAU antrean > 0\n",
                "rumus"),
               ("Kendaraan yang datang saat hijau dan antrean sudah habis tidak berhenti.\n",
                "kecil"),
               ("Langkah 3 \u2014 BBM dan CO\u2082\n", "h2"),
               ("BBM_j = idle_j / 3600 \u00d7 konsumsi_idle_j + berhenti_j \u00d7 "
                "BBM_per_berhenti_j\n"
                "CO\u2082  = \u03a3 BBM_j \u00d7 faktor emisi (bensin "
                f"{CO2_KG_PER_L['bensin']:g}, solar {CO2_KG_PER_L['solar']:g} kg CO\u2082/L)\n",
                "rumus"),
               ("BBM per berhenti", "b"), " dihitung dari energi kinetik yang harus "
               "dibangkitkan lagi:\n",
               (f"BBM_per_berhenti = \u00bd m v\u00b2 / (efisiensi mesin {KALI} energi per "
                "liter)\n"
                f"contoh mobil: \u00bd {KALI} {MASSA_KG['mobil']} {KALI} {v:.1f}\u00b2 / "
                f"({EFISIENSI['bensin']:g} {KALI} {ENERGI_MJ_PER_L['bensin']:g} MJ) = "
                f"{mobil * 1000:.1f} ml\n", "rumus"),
               ("Rumus ini mengabaikan gesekan dan hambatan udara, jadi hasilnya cenderung "
                f"di bawah nilai sebenarnya (konservatif). Kecepatan acuan {KECEPATAN_KMJ} "
                "km/jam.\n", "kecil"),
               ("Nilai yang dipakai (asumsi, ubah di src/konfigurasi.py)\n", "h2"),
               (f"{'jenis':<7}{'BBM':<8}{'idle':>6}{'':9}{'massa':>6}{'':6}{'BBM/berhenti'}\n" + baris,
                "rumus"),
               ("Kisaran umum dari literatur; cantumkan sumber yang Anda pakai di laporan.\n",
                "kecil"))

    # ================= tab simulasi keputusan (interaktif) =================
    def _tab_simulasi(self, fr):
        maks = max(30.0, self.p["ambang_macet"] * 1.5)
        ttk.Label(fr, text="Geser kepadatan kedua arah untuk melihat keputusan tiap metode "
                           "beserta perhitungan lengkapnya.",
                  font=("Segoe UI", 10)).grid(row=0, column=0, columnspan=3, sticky="w")
        self.sv = {}
        for n, (kunci, awal) in enumerate([("A", 12.0), ("B", 3.0)]):
            ttk.Label(fr, text=f"Kepadatan Arah {kunci}").grid(row=1 + n, column=0, sticky="w",
                                                               pady=(6, 0))
            var = tk.DoubleVar(value=awal)
            ttk.Scale(fr, from_=0, to=maks, variable=var, length=420,
                      command=lambda _: self._hitung()).grid(row=1 + n, column=1, padx=8,
                                                             pady=(6, 0))
            lbl = ttk.Label(fr, font=("Segoe UI", 10, "bold"))
            lbl.grid(row=1 + n, column=2, sticky="w", pady=(6, 0))
            self.sv[kunci] = (var, lbl)
        self.giliran = tk.StringVar(value="A")
        gf = ttk.Frame(fr)
        gf.grid(row=3, column=0, columnspan=3, sticky="w", pady=(8, 8))
        ttk.Label(gf, text="Giliran hijau berikutnya:").pack(side="left")
        for k in "AB":
            ttk.Radiobutton(gf, text=f"Arah {k}", value=k, variable=self.giliran,
                            command=self._hitung).pack(side="left", padx=8)
        kolom = ("metode", "durasi", "cara")
        self.tabel = ttk.Treeview(fr, columns=kolom, show="headings", height=3)
        for k, j, w in zip(kolom, ("Metode", "Hijau", "Perhitungan"), (110, 70, 620)):
            self.tabel.heading(k, text=j)
            self.tabel.column(k, width=w, anchor="w" if k == "cara" else "center")
        self.tabel.grid(row=4, column=0, columnspan=3, sticky="ew")
        self.kesimpulan = ttk.Label(fr, wraplength=820, justify="left",
                                    font=("Segoe UI", 10, "bold"))
        self.kesimpulan.grid(row=5, column=0, columnspan=3, sticky="w", pady=(8, 4))
        kotak = ttk.Frame(fr)
        kotak.grid(row=6, column=0, columnspan=3, sticky="nsew")
        self.langkah = tk.Text(kotak, wrap="none", font=("Consolas", 10), relief="flat",
                               background="#f3f3f3", padx=8, pady=6, height=12)
        sb = ttk.Scrollbar(kotak, command=self.langkah.yview)
        self.langkah.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.langkah.pack(fill="both", expand=True)
        _gaya_teks(self.langkah)
        fr.columnconfigure(2, weight=1)
        fr.rowconfigure(6, weight=1)
        self._hitung()

    def _hitung(self):
        p = self.p
        k = {a: self.sv[a][0].get() for a in "AB"}
        for a in "AB":
            self.sv[a][1].configure(text=f"{k[a]:.1f} SMP \u00b7 {status_dari(k[a], p).upper()}")
        g = self.giliran.get()
        m = "B" if g == "A" else "A"
        total = p["siklus"] - 2 * p["kuning"]
        lo, hi = p["hmin"], p["hmax"]
        mentah = hijau_proporsional(total, k[g], k[m])
        prop = min(hi, max(lo, mentah))
        r = self.fuzzy.rinci(k[g], k[m])
        fz = r["hasil"]

        self.tabel.delete(*self.tabel.get_children())
        self.tabel.insert("", "end", values=(
            "Fixed-time", f"{total / 2:.0f} s",
            f"({p['siklus']:g} {MINUS} 2{KALI}{p['kuning']:g}) / 2, tidak melihat kepadatan"))
        batas = "" if lo <= mentah <= hi else f" {PANAH} dibatasi ke {prop:.0f}"
        self.tabel.insert("", "end", values=(
            "Proporsional", f"{prop:.0f} s",
            f"{total:g} {KALI} {k[g]:.1f} / ({k[g]:.1f} + {k[m]:.1f}) = {mentah:.1f}{batas}"))
        self.tabel.insert("", "end", values=("Fuzzy", f"{fz:.0f} s",
                                             "4 langkah Mamdani, rinciannya di bawah"))

        terkuat = max(r["aturan"], key=lambda a: a[5])
        alasan = (f" Aturan terkuat: hijau {terkuat[0]} & merah {terkuat[1]} {PANAH} "
                  f"{terkuat[2]} ({terkuat[5]:.2f})." if terkuat[5] > 0 else "")
        self.kesimpulan.configure(text=(
            f"Arah {g} {status_dari(k[g], p)} ({k[g]:.1f} SMP), Arah {m} "
            f"{status_dari(k[m], p)} ({k[m]:.1f} SMP) {PANAH} Fuzzy memberi Arah {g} hijau "
            f"{fz:.0f} detik.{alasan}"))
        self._tulis_langkah(g, m, k, r)

    def _tulis_langkah(self, g, m, k, r):
        """Perhitungan fuzzy langkah demi langkah dengan angka saat ini."""
        t, p = self.langkah, self.p
        lo, hi = p["hmin"], p["hmax"]
        posisi = t.yview()[0]
        t.configure(state="normal")
        t.delete("1.0", "end")
        _tulis(t, ("LANGKAH 1 \u2014 Fuzzifikasi\n", "b"))
        for peran, a in (("hijau", g), ("merah", m)):
            _tulis(t, f"Arah {a} ({peran}) = {k[a]:.1f} SMP\n")
            for nama, rumus, v in self._rumus_kepadatan(k[a]):
                _tulis(t, (f"   {nama:<7}= {rumus:<34} = {v:.2f}\n",
                           "aktif" if v > 0 else "redup"))
        _tulis(t, ("\nLANGKAH 2 \u2014 Inferensi: kekuatan = min(\u03bc hijau, \u03bc merah)\n",
                   "b"))
        tanda = "   \u25c4 aktif"
        for n, (gg, mm, o, a, b, w) in enumerate(r["aturan"], 1):
            _tulis(t, (f"   R{n} hijau {gg:<6} DAN merah {mm:<6} {PANAH} {o:<7}: "
                       f"min({a:.2f}, {b:.2f}) = {w:.2f}{tanda if w > 0 else ''}\n",
                       "aktif" if w > 0 else "redup"))
        _tulis(t, ("\nLANGKAH 3 \u2014 Agregasi: max kekuatan per keluaran\n", "b"))
        nomor = {o: [str(n) for n, a in enumerate(r["aturan"], 1) if a[2] == o]
                 for o in r["kuat"]}
        for o, w in r["kuat"].items():
            isi = ", ".join(f"{r['aturan'][int(n) - 1][5]:.2f}" for n in nomor[o])
            _tulis(t, (f"   {o:<8}= max(R{', R'.join(nomor[o])}) = max({isi}) = {w:.2f}\n",
                       "aktif" if w > 0 else "redup"))
        y0, y1 = r["semesta"]
        _tulis(t, ("\nLANGKAH 4 \u2014 Defuzzifikasi (centroid)\n", "b"))
        if r["bawah"] > 0:
            _tulis(t, (f"   {PengendaliFuzzy.N_TITIK} titik y dari {_f(y0)} s sampai "
                       f"{_f(y1)} s\n"
                       f"   \u03a3 y\u00b7\u03bc(y) = {r['atas']:.2f}\n"
                       f"   \u03a3 \u03bc(y)   = {r['bawah']:.2f}\n"
                       f"   hijau = {r['atas']:.2f} / {r['bawah']:.2f} = {r['mentah']:.2f} s\n",
                       "rumus"))
        else:
            _tulis(t, ("   tidak ada aturan aktif " + PANAH + f" nilai tengah "
                       f"{_f((lo + hi) / 2)} s\n", "rumus"))
        batas = ("" if lo <= r["mentah"] <= hi else
                 f"   dibatasi ke [{lo:g}, {hi:g}] {PANAH} {r['hasil']:.2f} s\n")
        _tulis(t, (batas, "rumus"),
               (f"   HASIL: Arah {g} mendapat hijau {r['hasil']:.0f} detik\n", "aktif"))
        t.configure(state="disabled")
        t.yview_moveto(posisi)
