"""Stockage des éléments du site, conservé à vie.

- data/items/AAAA-MM.json : un fichier par mois d'ajout (date de la décision pour les archives du rattrapage),
  pour que le site ne télécharge que les mois dont il a besoin, même avec un historique remontant à 1877.
- data/praticien/AAAA.json : fiches abrégées des décisions, par année de la décision (version Praticien).
- data/sujets.json : catalogue des sujets (nombre de décisions par sujet, par année et tribunaux présents).
- data/index.json : date de mise à jour, totaux et liste des mois disponibles.

Seuls les fichiers dont le contenu change sont réécrits.
"""
import datetime as dt
import glob
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
ITEMS_DIR = os.path.join(DATA_DIR, "items")
PRO_DIR = os.path.join(DATA_DIR, "praticien")
INDEX = os.path.join(DATA_DIR, "index.json")


def load():
    items, meta, seen = [], {}, set()
    paths = sorted(glob.glob(os.path.join(ITEMS_DIR, "*.json")))
    # anciens formats (un fichier par année, ou un seul fichier) : fusionnés puis retirés à la sauvegarde
    paths += sorted(glob.glob(os.path.join(DATA_DIR, "items-*.json"))) + glob.glob(os.path.join(DATA_DIR, "items.json"))
    for path in paths:
        with open(path, encoding="utf-8") as f:
            for i in json.load(f).get("items", []):
                if i["id"] not in seen:
                    seen.add(i["id"])
                    items.append(i)
    if os.path.exists(INDEX):
        with open(INDEX, encoding="utf-8") as f:
            meta = json.load(f)
    return {"items": items, "mis_a_jour": meta.get("mis_a_jour")}


def _write(path, obj, indent=None):
    """Écrit le fichier seulement si son contenu change (garde l'historique git léger)."""
    txt = json.dumps(obj, ensure_ascii=False, indent=indent, separators=None if indent is not None else (",", ":"))
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            if f.read() == txt:
                return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(txt)


def mois(i):
    m = (i.get("trouve_le") or "")[:7]
    return m if len(m) == 7 else "0000-00"


def save(store, changed=True):
    import sujets
    decisions = [i for i in store["items"] if i.get("col") == "decisions"]
    # Historique judiciaire : chaîne complète du dossier (ex. CSC → Cour d'appel → première instance) et décisions ultérieures
    par_ref = {i.get("reference"): i for i in decisions if i.get("reference")}

    def chaine(i, vus=None):
        vus = vus or {i.get("reference")}
        out = []
        for h in i.get("historique") or []:
            if h["ref"] in vus:
                continue
            vus.add(h["ref"])
            out.append(h)
            if h["ref"] in par_ref:
                out += chaine(par_ref[h["ref"]], vus)
        return out
    suites = {}
    for i in decisions:
        i["chaine"] = sorted(chaine(i), key=lambda h: h["ref"])
        for h in i["chaine"]:
            suites.setdefault(h["ref"], []).append({"ref": i.get("reference", ""), "titre": i.get("titre", ""), "url": i.get("url", "")})
    for i in decisions:
        i["suites"] = sorted(suites.get(i.get("reference"), []), key=lambda h: h["ref"])
        if not i["chaine"]:
            i.pop("chaine")
        if not i["suites"]:
            i.pop("suites")
        # mots-clés partagés dans le dossier : une recherche « 10b) » trouve aussi l'arrêt de la CSC du même dossier
        lies = [par_ref[h["ref"]] for h in i.get("chaine", []) + i.get("suites", []) if h["ref"] in par_ref]
        ctx = " — ".join((x.get("source_resume") or x.get("resume") or "")[:400] for x in lies)
        if ctx:
            i["contexte"] = ctx[:1200]
        else:
            i.pop("contexte", None)
        # sujets : ceux de la décision et ceux de la décision portée en appel (chaîne antérieure seulement)
        anter = " — ".join((par_ref[h["ref"]].get("source_resume") or "") for h in i.get("chaine", []) if h["ref"] in par_ref)
        # classement mis en cache : refait seulement si le texte de la décision ou la liste des sujets a changé
        cle = sujets.VERSION + hashlib.sha1((sujets.texte(i) + "|" + anter).encode()).hexdigest()[:16]
        if i.get("sujets_cle") != cle or "sujets" not in i:
            i["sujets"] = sujets.classer(i, anter)
            i["sujets_cle"] = cle
    _write(os.path.join(DATA_DIR, "sujets.json"), sujets.catalogue(decisions), indent=1)

    # Éléments complets, par mois
    by_month = {}
    for i in store["items"]:
        by_month.setdefault(mois(i), []).append(i)
    for m, arr in by_month.items():
        arr.sort(key=lambda i: (i.get("trouve_le", ""), i.get("date", ""), i["id"]), reverse=True)
        _write(os.path.join(ITEMS_DIR, f"{m}.json"), {"mois": m, "items": arr}, indent=0)
    for path in glob.glob(os.path.join(ITEMS_DIR, "*.json")):
        if os.path.basename(path)[:-5] not in by_month:
            os.remove(path)

    # Version Praticien : fiches abrégées par année de la décision
    noms = sujets.noms()
    by_year = {}
    for i in decisions:
        y = (i.get("date") or i.get("trouve_le") or "0000")[:4]
        by_year.setdefault(y, []).append({
            "id": i["id"], "m": mois(i), "t": i.get("titre", ""), "r": i.get("reference", ""),
            "tb": i.get("tribunal", ""), "d": i.get("date", ""), "u": i.get("url", ""),
            "ro": 1 if i.get("route") else 0, "s": [noms[s] for s in i["sujets"] if s in noms],
            "res": i.get("resultat", ""), "q": i.get("questions", ""),
            # mots-clés pour la recherche (classification SOQUIJ/CanLII et dispositions citées)
            "k": " ".join(x for x in (i.get("source_resume") or i.get("resume", ""), i.get("dispositions", "")) if x)[:500]
                 + (" — " + i["contexte"][:600] if i.get("contexte") else ""),
            **({"h": [[h["ref"], h["url"]] for h in i["chaine"]]} if i.get("chaine") else {}),
            **({"su": [[h["ref"], h["url"]] for h in i["suites"]]} if i.get("suites") else {}),
            **({"en": {"res": i["en"].get("resultat", ""), "q": i["en"].get("questions", "")}} if i.get("en") else {}),
        })
    for y, arr in by_year.items():
        arr.sort(key=lambda r: (r["d"], r["id"]), reverse=True)
        _write(os.path.join(PRO_DIR, f"{y}.json"), {"annee": y, "decisions": arr})
    for path in glob.glob(os.path.join(PRO_DIR, "*.json")):
        if os.path.basename(path)[:-5] not in by_year:
            os.remove(path)

    mis_a_jour = store.get("mis_a_jour")
    if changed or not mis_a_jour:
        mis_a_jour = dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")
    comptes = {}
    for i in store["items"]:
        k = f"{i['col']}-{i.get('domaine') or ''}"
        comptes[k] = comptes.get(k, 0) + 1
    # pour chaque année (date de la décision ou de la publication), les mois de fichier qui en contiennent
    annees = {}
    for i in store["items"]:
        y = (i.get("date") or i.get("trouve_le") or "0000")[:4]
        annees.setdefault(y, set()).add(mois(i))
    index = {
        "mis_a_jour": mis_a_jour,
        "total": len(store["items"]),
        "comptes": comptes,
        "mois": [{"m": m, "n": len(by_month[m])} for m in sorted(by_month, reverse=True)],
        "annees_decisions": sorted(by_year, reverse=True),
        "annees": {y: sorted(annees[y], reverse=True) for y in sorted(annees, reverse=True)},
    }
    _write(INDEX, index, indent=1)
    for path in glob.glob(os.path.join(DATA_DIR, "items-*.json")) + glob.glob(os.path.join(DATA_DIR, "items.json")):
        os.remove(path)
