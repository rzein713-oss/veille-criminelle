#!/usr/bin/env python3
"""Résumés clairs des décisions avec Google Gemini (palier gratuit).

La clé est lue dans GEMINI_API_KEY (secret GitHub), jamais dans le code. Sans clé, si le service
est indisponible ou si la limite quotidienne gratuite est atteinte, le site garde le résumé
généré automatiquement à partir de la classification (aucune IA).
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import store as datastore  # noqa: E402

API = "https://generativelanguage.googleapis.com/v1beta"
MAX = int(os.environ.get("MAX_RESUMES", "40"))
PAUSE = float(os.environ.get("PAUSE_RESUMES", "7"))
DUREE_MAX = float(os.environ.get("DUREE_MAX", "600"))  # au-delà, on enregistre ce qui est fait et on s'arrête  # palier gratuit : quelques requêtes par minute

CONSIGNE = """Tu rédiges, en français juridique québécois clair, le résumé d'une décision pour des avocats en droit criminel et pénal.
On te donne l'intitulé, le tribunal et la classification SOQUIJ/CanLII (mots-clés séparés par « — » ou « | »).
Réponds UNIQUEMENT en JSON : {"questions": "...", "faits": "...", "motifs": "...", "resultat": "...",
 "en": {"questions": "...", "faits": "...", "motifs": "...", "resultat": "..."}}
- questions : la ou les questions en litige, en phrase(s) interrogative(s) claire(s).
- faits : le récit des faits en 2 ou 3 phrases, comme on raconte une affaire : qui a fait quoi, à qui, et ce qui est reproché
  (ex. « M. X était accusé d'avoir touché la plaignante à des fins sexuelles; il a nié le caractère sexuel du geste »).
  Désigne l'accusé par son nom tel qu'il apparaît dans l'intitulé (« M. Meus », « Mme Tremblay »), ou « l'accusé » si l'intitulé
  ne donne que des initiales ou s'il s'agit d'une affaire LSJPA; désigne les autres personnes par leur rôle (la plaignante,
  la victime, le policier, la poursuite). N'écris aucun détail (lieu, date, circonstance) qui ne figure pas dans la classification.
- motifs : les motifs de la décision en 2 ou 3 phrases (raisonnement, critères appliqués, jurisprudence citée).
- resultat : l'issue en une phrase courte.
Règles : n'utilise que l'information fournie; n'invente aucun fait, nom, article ou résultat; si un élément manque, dis-le sobrement.
Ne nomme jamais un adolescent ou une victime mineure (LSJPA). Si la classification est en anglais, rédige quand même en français.
- en : la traduction anglaise fidèle des quatre champs, en anglais juridique canadien (ex. « accused », « complainant », « Crown »,
  « stay of proceedings », « conditional sentence »); mêmes faits, rien de plus. Garde les noms propres et les références tels quels."""

TRADUCTION = """Translate into clear Canadian legal English the French summary of a Quebec criminal or penal law decision.
Use Canadian legal terms (accused, complainant, Crown, stay of proceedings, conditional sentence, etc.). Keep names and citations as is.
Translate faithfully: add nothing, remove nothing. Never name a young person or a minor victim.
Answer ONLY in JSON: {"questions": "...", "faits": "...", "motifs": "...", "resultat": "..."}"""

CHAMPS = ("questions", "faits", "motifs", "resultat")
VIDE = re.compile(r"non précisé|n'est pas (indiqué|précisé)|ne (le )?précise pas|not specified|not stated|does not specify", re.I)


def anglais(en):
    """Champs anglais propres (dict), ou None si la réponse est inutilisable."""
    if not isinstance(en, dict):
        return None
    clean = {k: re.sub(r"\*+", "", str(en.get(k, ""))).strip() for k in CHAMPS}
    clean = {k: v for k, v in clean.items() if v and not VIDE.search(v)}
    return clean if len(clean.get("faits", "")) >= 40 else None


def request(url, key, body=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None,
                                 method="POST" if body else "GET",
                                 headers={"x-goog-api-key": key, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=45) as r:
        return json.loads(r.read())


def candidate_models(key):
    """Modèles « flash » offerts à cette clé, du plus récent au plus ancien, puis les versions « lite » en dernier recours."""
    preferred = os.environ.get("MODELE_GEMINI")
    if preferred:
        return [preferred]
    flash, lite = [], []
    for m in request(f"{API}/models?pageSize=200", key).get("models", []):
        name = m.get("name", "").split("/")[-1]
        if "generateContent" not in m.get("supportedGenerationMethods", []) or "flash" not in name \
                or re.search(r"image|tts|audio|live|thinking|exp|preview", name):
            continue
        (lite if "lite" in name else flash).append(name)

    def version(n):
        v = re.search(r"gemini-(\d+(?:\.\d+)?)", n)
        return float(v.group(1)) if v else 0.0
    order = lambda xs: sorted(set(xs), key=lambda n: (version(n), "latest" not in n), reverse=True)
    return (order(flash) + order(lite)) or ["gemini-flash-latest"]


def summarize(model, item, key):
    if item.get("ia_libre"):  # déjà résumée en français : seulement la traduction anglaise
        consigne = TRADUCTION
        texte = json.dumps({k: item.get(k, "") for k in CHAMPS}, ensure_ascii=False)
    else:
        consigne = CONSIGNE
        texte = (f"Intitulé : {item['titre']}\nRéférence : {item.get('reference', '')}\n"
                 f"Tribunal : {item.get('tribunal', '')}\nClassification : {item.get('source_resume', '')}")
    body = {
        "systemInstruction": {"parts": [{"text": consigne}]},
        "contents": [{"role": "user", "parts": [{"text": texte}]}],
        "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
    }
    out = request(f"{API}/models/{model}:generateContent", key, body)
    text = "".join(p.get("text", "") for p in out["candidates"][0]["content"]["parts"])
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    return json.loads(text)


def main():
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        print("Pas de clé GEMINI_API_KEY : résumé automatique sans IA conservé.", file=sys.stderr)
        return
    store = datastore.load()
    # d'abord les décisions sans résumé clair (les plus récentes en premier),
    # puis les décisions déjà résumées en français à qui il manque la version anglaise
    todo = [i for i in store["items"] if i["col"] == "decisions" and not i.get("ia") and not i.get("ia_libre") and i.get("source_resume")]
    todo.sort(key=lambda i: i.get("trouve_le", ""), reverse=True)
    sans_en = [i for i in store["items"] if i["col"] == "decisions" and i.get("ia_libre") and not i.get("en")]
    sans_en.sort(key=lambda i: i.get("trouve_le", ""), reverse=True)
    todo += sans_en
    if not todo:
        print("Aucune décision à résumer.", file=sys.stderr)
        return
    try:
        models = candidate_models(key)
    except urllib.error.HTTPError as e:
        print(f"Gemini indisponible ({e.code}) : {e.read()[:200]!r}", file=sys.stderr)
        return
    except urllib.error.URLError as e:
        print(f"Gemini injoignable : {e}", file=sys.stderr)
        return
    print("Gemini : modèles candidats " + ", ".join(models[:6]), file=sys.stderr)
    done, m_idx, echecs = 0, 0, 0
    queue = list(todo[:MAX])
    debut = time.time()
    while queue and m_idx < len(models):
        if time.time() - debut > DUREE_MAX:
            print("Temps alloué écoulé : les résumés restants seront faits à la prochaine collecte.", file=sys.stderr)
            break
        item, model = queue[0], models[m_idx]
        try:
            out = summarize(model, item, key)
        except urllib.error.HTTPError as e:
            msg = e.read()[:200]
            if e.code == 429:
                print(f"Limite gratuite atteinte pour {model} : modèle suivant.", file=sys.stderr)
                m_idx, echecs = m_idx + 1, 0
                continue
            if e.code in (500, 502, 503, 504):
                echecs += 1
            elif e.code == 404:
                print(f"{model} indisponible pour cette clé : modèle suivant.", file=sys.stderr)
                m_idx, echecs = m_idx + 1, 0
                continue
            elif e.code in (401, 403):
                print(f"Clé refusée ({e.code}) : {msg!r}", file=sys.stderr)
                break
            else:
                print(f"Erreur {e.code} pour {item['titre'][:50]} avec {model} : {msg!r}", file=sys.stderr)
                queue.pop(0)
                continue
        except (urllib.error.URLError, TimeoutError) as e:
            echecs += 1
        except (ValueError, KeyError, IndexError) as e:
            print(f"Réponse inutilisable pour {item['titre'][:50]} : {str(e)[:150]}", file=sys.stderr)
            queue.pop(0)
            continue
        else:
            echecs = 0
            queue.pop(0)
            if item.get("ia_libre"):
                en = anglais(out)
                if en:
                    item["en"] = en
                    done += 1
                time.sleep(PAUSE)
                continue
            faits = re.sub(r"\*+", "", str(out.get("faits", ""))).strip()
            if len(faits) >= 40:
                en = anglais(out.get("en"))
                if en:
                    item["en"] = en
                item["faits"] = item["resume"] = faits
                for k in ("questions", "motifs", "resultat"):
                    v = re.sub(r"\*+", "", str(out.get(k, ""))).strip()
                    if v and not VIDE.search(v):
                        item[k] = v
                item["ia_libre"] = model
                done += 1
            time.sleep(PAUSE)
            continue
        if echecs >= 3:
            print(f"{model} surchargé ou lent : on passe au modèle suivant.", file=sys.stderr)
            m_idx, echecs = m_idx + 1, 0
        else:
            time.sleep(12)
    datastore.save(store, changed=done > 0)
    used = sorted({i.get("ia_libre") for i in todo if i.get("ia_libre")})
    print(f"{done} résumés rédigés avec Gemini ({', '.join(used) or 'aucun modèle'}).", file=sys.stderr)


if __name__ == "__main__":
    main()
