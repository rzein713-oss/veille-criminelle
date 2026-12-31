"""Rattrapage : récupère, par lots quotidiens, les décisions criminelles et pénales publiées avant le lancement du site,
en remontant jusqu'en 1877 (API officielle de CanLII, métadonnées seulement).

- Respecte les limites de CanLII : au plus RATTRAPAGE_BUDGET requêtes par exécution (3 500 par défaut, sur 5 000 permises
  par jour, ce qui laisse de la marge à la collecte quotidienne), une requête à la fois, 0,6 s entre chaque.
- Progresse du plus récent au plus ancien, tribunal par tribunal, par tranches d'un an.
- Retient où il s'est arrêté dans data/rattrapage.json : chaque nuit reprend exactement là.
- Les décisions récupérées sont classées à leur date (elles n'apparaissent pas comme « nouveautés »).
"""
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import collect  # noqa: E402
import store as datastore  # noqa: E402

ETAT = os.path.join(datastore.DATA_DIR, "rattrapage.json")
DEBUT = os.environ.get("RATTRAPAGE_DEBUT", "1877-01-01")
BUDGET = int(os.environ.get("RATTRAPAGE_BUDGET", "3500"))
PART_HISTORIQUE = 0.2  # part du budget réservée à l'historique judiciaire des décisions d'appel
DBS = collect.API_DBS + [(d, c) for d, c, _ in collect.AUTRES_DBS]
# les cours d'appel des autres provinces : tout l'historique disponible sur CanLII, comme le Québec (après lui)
AUTRES_DEBUT = os.environ.get("RATTRAPAGE_AUTRES_DEBUT", DEBUT)
log = collect.log


class Epuise(Exception):
    pass


def main():
    key = os.environ.get("CANLII_API_KEY")
    if not key:
        log("Aucune clé CanLII : rattrapage impossible.")
        return
    etat = json.load(open(ETAT, encoding="utf-8")) if os.path.exists(ETAT) else {}
    etat.setdefault("debut", DEBUT)
    lancement = etat.setdefault("lancement", collect.TODAY.isoformat())
    curseurs = etat.setdefault("tribunaux", {})
    debut_de = lambda d: AUTRES_DEBUT if d in collect.AUTRES else etat["debut"]  # noqa: E731
    for db, _ in DBS:
        curseurs.setdefault(db, {"avant": collect.TODAY.isoformat() if db in collect.AUTRES else lancement, "offset": 0, "vus": []})
    restants = [db for db, _ in DBS if curseurs[db]["avant"] > debut_de(db)]
    if not restants:
        log("Rattrapage terminé : tout l'historique depuis", etat["debut"], "est récupéré.")
        return

    store = datastore.load()
    refs = {i.get("reference") for i in store["items"] if i.get("reference")}
    known = {i["id"] for i in store["items"]}
    budget = {"n": int(BUDGET * (1 - PART_HISTORIQUE))}
    echecs = {"n": 0}
    ajouts = 0

    def api(path, **params):
        if budget["n"] <= 0:
            raise Epuise()
        budget["n"] -= 1
        time.sleep(0.6)
        q = urllib.parse.urlencode({**params, "api_key": key})
        try:
            return json.loads(collect.fetch(f"https://api.canlii.org/v1/caseBrowse/{collect.langue(path.split('/')[0])}/{path}?{q}", tries=2))
        except Exception as e:  # noqa: BLE001
            if getattr(e, "code", None) in (401, 403, 429):
                raise Epuise() from e  # quota quotidien de CanLII atteint ou clé refusée : on s'arrête et on reprendra demain
            raise

    def api_v1(path):
        if budget["n"] <= 0:
            raise Epuise()
        budget["n"] -= 1
        time.sleep(0.6)
        try:
            return json.loads(collect.fetch(f"https://api.canlii.org/v1/{path}?{urllib.parse.urlencode({'api_key': key})}", tries=2))
        except Exception as e:  # noqa: BLE001
            if getattr(e, "code", None) in (401, 403, 429):
                raise Epuise() from e
            raise

    courts = dict(DBS)
    try:
        while True:
            restants = [db for db, _ in DBS if curseurs[db]["avant"] > debut_de(db)]
            if not restants:
                break
            # le Québec et la Cour suprême d'abord, puis les autres provinces;
            # dans chaque groupe, le tribunal le moins avancé d'abord : tous remontent le temps ensemble
            groupe = [d for d in restants if d not in collect.AUTRES] or restants
            db = max(groupe, key=lambda d: curseurs[d]["avant"])
            c = curseurs[db]
            fin = dt.date.fromisoformat(c["avant"])
            debut = max(dt.date(fin.year - 1, fin.month, min(fin.day, 28)), dt.date.fromisoformat(debut_de(db)))
            try:
                page = api(f"{db}/", offset=c["offset"], resultCount=10000,
                           decisionDateAfter=(debut - dt.timedelta(days=1)).isoformat(), decisionDateBefore=fin.isoformat())
            except Epuise:
                raise
            except Exception as e:  # noqa: BLE001
                if getattr(e, "code", None) in (400, 404):  # base inexistante chez CanLII : on la met de côté
                    log(courts[db], f"({db}) : base introuvable chez CanLII, ignorée")
                    c.update(avant=debut_de(db), offset=0, vus=[])
                    continue
                raise
            cases = page.get("cases", [])
            vus = set(c["vus"])
            for case in cases:
                title = case.get("title", "")
                ref = re.sub(r"\s*\(CanLII\)\s*$", "", case.get("citation", ""))
                if not collect.titre_criminel(db, title) or ref in refs or ref in vus:
                    continue
                cid = case.get("caseId")
                case_id = (cid.get(collect.langue(db)) or next(iter(cid.values()), "")) if isinstance(cid, dict) else cid
                if not case_id:
                    continue
                try:
                    meta = api(f"{db}/{case_id}/")
                except Epuise:
                    raise
                except Exception as e:  # noqa: BLE001
                    log("métadonnées", ref, "échec:", type(e).__name__)
                    echecs["n"] += 1
                    if echecs["n"] >= 5:
                        raise Epuise() from e  # CanLII ne répond plus correctement : arrêt propre, reprise demain
                    continue  # non marquée comme vue : elle sera redemandée
                echecs["n"] = 0
                vus.add(ref)
                c["vus"] = sorted(vus)
                classification = collect.clean(meta.get("keywords", ""))
                tribunal = courts[db]
                if db == "qccq" and re.search(r"LSJPA|adolescent", title + classification, re.I):
                    tribunal = "Chambre de la jeunesse"
                date = meta.get("decisionDate", "") or debut.isoformat()
                item = {"col": "decisions", "titre": title, "reference": ref, "tribunal": tribunal, "date": date,
                        "resume": collect.cut(classification, 1500), "url": meta.get("longUrl") or case.get("longUrl", ""),
                        "source": "CanLII", "archive": True, **({"hors_qc": True} if db in collect.AUTRES else {})}
                iid = "decisions:" + collect.ident(item)
                if iid in known:
                    continue
                item["id"], item["trouve_le"] = iid, date
                store["items"].append(item)
                known.add(iid)
                refs.add(ref)
                ajouts += 1
            if len(cases) >= 10000:
                c["offset"] += 10000  # tranche très chargée : page suivante
            else:
                c.update(avant=debut.isoformat(), offset=0, vus=[])
                log(f"{courts[db]} : décisions jusqu'au {debut.isoformat()} parcourues")
    except Epuise:
        log("Budget quotidien CanLII atteint : reprise à la prochaine exécution.")
    except Exception as e:  # noqa: BLE001
        log("Rattrapage interrompu :", type(e).__name__, e)

    # historique judiciaire des décisions d'appel, avec ce qui reste du budget de la nuit
    budget["n"] += int(BUDGET * PART_HISTORIQUE)
    try:
        n = collect.lier_historique(store["items"], lambda path: api_v1(path), max(0, budget["n"]))
        log(f"Historique judiciaire : {n} décisions d'appel reliées")
    except Epuise:
        pass
    except Exception as e:  # noqa: BLE001
        log("Historique judiciaire interrompu :", type(e).__name__)

    etat["derniere_execution"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")
    etat.setdefault("journal", []).append({"date": collect.TODAY.isoformat(), "requetes": BUDGET - budget["n"], "ajouts": ajouts,
                                           "positions": {db: curseurs[db]["avant"] for db, _ in DBS}})
    etat["journal"] = etat["journal"][-60:]
    with open(ETAT, "w", encoding="utf-8") as f:
        json.dump(etat, f, ensure_ascii=False, indent=1)
    log(f"Rattrapage : {ajouts} décisions trouvées, {BUDGET - budget['n']} requêtes utilisées")
    collect.traiter(store, ajouts)


if __name__ == "__main__":
    main()
