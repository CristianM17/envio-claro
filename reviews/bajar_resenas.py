"""Descarga las reseñas de Google Play de Belo y deja un resumen compacto para analizar.

Uso:
    pip install google-play-scraper
    python bajar_resenas.py <app_id>        # ej: python bajar_resenas.py com.belo.app
El app_id está en la URL de Play Store: play.google.com/store/apps/details?id=<app_id>
Genera: resenas_negativas.csv (1-2 estrellas) y resenas_negativas.txt (texto corto para pasarle a Claude).
"""
import csv
import sys

from google_play_scraper import Sort, reviews

app_id = sys.argv[1]
rows = []
for score in (1, 2):
    for lang, country in (("es", "ar"), ("es", "co"), ("pt", "br"), ("es", "mx")):
        result, _ = reviews(app_id, lang=lang, country=country, sort=Sort.NEWEST,
                            count=200, filter_score_with=score)
        for r in result:
            rows.append({"pais": country, "estrellas": r["score"], "fecha": r["at"].date().isoformat(),
                         "likes": r["thumbsUpCount"], "texto": (r["content"] or "").replace("\n", " ")})

# quitar duplicados (la misma reseña aparece en varios países) y ordenar por relevancia
seen, uniq = set(), []
for r in sorted(rows, key=lambda x: (-x["likes"], x["fecha"]), reverse=False):
    if r["texto"] not in seen:
        seen.add(r["texto"])
        uniq.append(r)

with open("resenas_negativas.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(uniq[0].keys()) if uniq else ["texto"])
    w.writeheader()
    w.writerows(uniq)

# versión corta para Claude: máximo 150 reseñas, 300 caracteres cada una
with open("resenas_negativas.txt", "w", encoding="utf-8") as f:
    for r in uniq[:150]:
        f.write(f"[{r['estrellas']}★ {r['fecha']} {r['pais']} 👍{r['likes']}] {r['texto'][:300]}\n")

print(f"{len(uniq)} reseñas negativas únicas -> resenas_negativas.csv / .txt")
