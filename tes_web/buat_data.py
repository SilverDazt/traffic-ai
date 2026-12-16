"""Buat data uji + hasil yang diharapkan dari versi Python untuk dicocokkan dengan logika.js."""
import json, math, random, sys
sys.path.insert(0, "src")
import antrean, konfigurasi as k
from pengendali import PengendaliFuzzy
antrean.CSV_EVALUASI = sys.argv[1]
random.seed(1)
seri = []
for t in range(600):
    a = 12 + 9*math.sin(t*0.5/40) + 3*math.sin(t*0.5/7); b = 7 + 5*math.cos(t*0.5/55)
    seri.append([round(t*0.5, 2), a, b, a*0.5, a*1.8, a*0.03, a*0.05, b*0.5, b*1.8, b*0.03, b*0.05])
seri_lama = [r[:3] for r in seri]
kasus = []
for nama, s, ubah in (("komposisi", seri, {}), ("lama", seri_lama, {}),
                      ("jenuh2", seri, {"arus_jenuh": 2}), ("zona7", seri, {"t_zona": 7, "hmax": 40})):
    p = dict(k.PARAMETER_AWAL, **ubah)
    kasus.append({"nama": nama, "p": p, "seri": s,
                  "hasil": {m: list(v) for m, v in antrean.evaluasi(s, p).items()}})
p = dict(k.PARAMETER_AWAL)
fz = PengendaliFuzzy(p)
pasangan = [(random.uniform(0, 35), random.uniform(0, 35)) for _ in range(2000)]
fuzzy = [[a, b, *fz.hitung(a, b)] for a, b in pasangan]
with open("tes_web/data_uji.js", "w") as f:
    f.write("export default " + json.dumps({"kasus": kasus, "fuzzy": fuzzy, "bbm": k.BBM_PER_BERHENTI_L}))
print("ok")
