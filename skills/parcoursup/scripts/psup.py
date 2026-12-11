#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
psup.py - moteur de la skill `parcoursup`.

Interroge les donnees ouvertes Parcoursup (API Opendatasoft du MESR) et les
fiches formation publiques de Parcoursup, puis croise une specialite de bac
general avec les criteres d'acces des formations.

Aucune dependance externe : stdlib uniquement. Aucune cle d'API.

Commandes : specialites | filieres | affinity | search | reussite | fiche | match
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import html as _html
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import io
import zipfile
import xml.etree.ElementTree as ET

ODS = "https://data.enseignementsup-recherche.gouv.fr/api/explore/v2.1/catalog/datasets"
DS_FORMATIONS = "fr-esr-parcoursup"                       # 1 ligne = 1 formation (session 2025)
DS_DOUBLETTES = "fr-esr-parcoursup-enseignements-de-specialite-bacheliers-generaux-3"
DS_CARTO = "fr-esr-cartographie_formations_parcoursup"
DS_REUSSITE = "fr-esr-parcours-et-reussite-des-bacheliers-en-licence"
DS_INSERTION_MASTER = "fr-esr-insertion_professionnelle-master"   # devenir des diplomes de master par etablissement (SIES, 2010-2020)
DS_LIC_MASTER = "fr_esr_mentions_de_licence_vers_master"          # passerelles mention de licence -> mentions de master (national)
FICHE_URL = ("https://dossierappel.parcoursup.fr/Candidats/public/fiches/"
             "afficherFicheFormation?g_ta_cod={cod}&typeBac=0&originePc=0")

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
MAPPING_PATH = os.path.join(SKILL_DIR, "data", "mapping.json")
CACHE_DIR = os.environ.get("PSUP_CACHE", os.path.join(SKILL_DIR, ".cache"))
CACHE_TTL = int(os.environ.get("PSUP_CACHE_TTL", 7 * 24 * 3600))
UA = "orientation-tool/1.0 (open data client)"

MENTIONS = ["sansmention", "ab", "b", "tb", "tbf"]   # ordre croissant
MENTION_LABELS = {"sansmention": "sans mention", "ab": "Assez bien", "b": "Bien",
                  "tb": "Très bien", "tbf": "Très bien avec félicitations"}
MENTION_ALIASES = {"sans": "sansmention", "aucune": "sansmention", "passable": "sansmention",
                   "assez bien": "ab", "ab": "ab", "bien": "b", "b": "b",
                   "tres bien": "tb", "tb": "tb", "felicitations": "tbf", "tbf": "tbf"}
BAC_PCT = {"general": "pct_bg", "technologique": "pct_bt", "professionnel": "pct_bp"}
# Le jeu « reussite » ne distingue pas TB et TB avec felicitations.
REUSSITE_MENTION = {"sansmention": "Passable premier groupe", "ab": "Assez bien",
                    "b": "Bien", "tb": "Très bien", "tbf": "Très bien"}
REUSSITE_ORDRE = ["Passable deuxième groupe", "Passable premier groupe", "Assez bien",
                  "Bien", "Très bien"]


# --------------------------------------------------------------------------- #
# utilitaires
# --------------------------------------------------------------------------- #
def norm(s: str) -> str:
    """minuscule, sans accent, sans ponctuation : pour comparer des libelles."""
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^a-z0-9]+", " ", s.lower())
    return s.strip()


def load_mapping() -> dict:
    with open(MAPPING_PATH, encoding="utf-8") as fh:
        return json.load(fh)


def _cache_path(key: str) -> str:
    os.makedirs(CACHE_DIR, exist_ok=True)
    return os.path.join(CACHE_DIR, hashlib.sha256(key.encode()).hexdigest()[:24] + ".cache")


def http_get(url: str, *, text: bool = False, ttl: int = CACHE_TTL):
    """GET avec cache disque. Renvoie du JSON, ou du texte si text=True."""
    path = _cache_path(url)
    if ttl and os.path.exists(path) and time.time() - os.path.getmtime(path) < ttl:
        with open(path, "rb") as fh:
            raw = fh.read()
    else:
        req = urllib.request.Request(url, headers={"Accept-Encoding": "gzip", "User-Agent": UA})
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=90) as resp:
                    raw = resp.read()
                    if resp.headers.get("Content-Encoding") == "gzip":
                        raw = gzip.decompress(raw)
                break
            except urllib.error.HTTPError as exc:
                if exc.code in (429, 500, 502, 503, 504) and attempt < 3:
                    time.sleep(2 ** attempt)
                    continue
                body = exc.read()[:400].decode("utf-8", "replace")
                raise SystemExit(f"Erreur HTTP {exc.code} sur {url}\n{body}")
            except urllib.error.URLError as exc:
                if attempt < 3:
                    time.sleep(2 ** attempt)
                    continue
                raise SystemExit(f"Reseau indisponible : {exc.reason}")
        with open(path, "wb") as fh:
            fh.write(raw)
    if text:
        return raw.decode("utf-8", "replace")
    return json.loads(raw)


def ods(dataset: str, endpoint: str = "records", **params):
    url = f"{ODS}/{dataset}/{endpoint}?" + urllib.parse.urlencode(params, doseq=True)
    return http_get(url)


def ods_all(dataset: str, *, page: int = 100, cap: int = 5000, **params) -> list:
    """Pagine un /records (ODS plafonne limit a 100)."""
    out, offset = [], 0
    while offset < cap:
        d = ods(dataset, "records", limit=page, offset=offset, **params)
        res = d.get("results", [])
        out.extend(res)
        if len(res) < page or len(out) >= d.get("total_count", 0):
            break
        offset += page
    return out


def esc(v: str) -> str:
    return str(v).replace('"', '\\"')


def pct(v, nd: int = 1):
    return "-" if v is None else f"{v:.{nd}f}%"


# --------------------------------------------------------------------------- #
# specialites
# --------------------------------------------------------------------------- #
def resolve_spe(user_input: str, mapping: dict) -> str:
    """'maths' ou 'Mathématiques' -> 'Mathématiques Spécialité' (libelle exact du dataset)."""
    spes = mapping["specialites"]
    n = norm(user_input)
    for label in spes:
        if n == norm(label):
            return label
    for label, aliases in spes.items():
        if n in [norm(a) for a in aliases]:
            return label
    hits = [l for l in spes if n and n in norm(l)]
    if len(hits) == 1:
        return hits[0]
    hits = [l for l, al in spes.items() if any(n and n in norm(a) for a in al)]
    if len(hits) == 1:
        return hits[0]
    raise SystemExit(
        f"Specialite inconnue : {user_input!r}\nValeurs acceptees :\n  "
        + "\n  ".join(f"{l}  (alias : {', '.join(a)})" for l, a in spes.items()))


def cmd_specialites(args, mapping):
    print("13 enseignements de specialite du bac general (libelles exacts du jeu de donnees) :\n")
    for label, aliases in mapping["specialites"].items():
        print(f"  {label}\n      alias : {', '.join(aliases)}")


def cmd_filieres(args, mapping):
    d = ods(DS_FORMATIONS, "facets", facet=["fili", "select_form"])
    for f in d["facets"]:
        print(f"### {f['name']}")
        for x in f["facets"]:
            print(f"   {x['value']:30s} {x['count']:6d} formations")
    print("\n### regroupements de formations (vocabulaire du jeu de donnees 'doublettes')")
    d = ods(DS_DOUBLETTES, "facets", facet="regroupement_de_formations")
    for x in sorted(d["facets"][0]["facets"], key=lambda y: y["value"]):
        print("   " + x["value"])


# --------------------------------------------------------------------------- #
# affinity : doublette de specialites -> familles de formations
# --------------------------------------------------------------------------- #
def baseline_by_regroup() -> dict:
    """Taux de proposition moyen par regroupement, toutes doublettes confondues."""
    d = ods(DS_DOUBLETTES, "records", limit=100,
            select="regroupement_de_formations as r, sum(voeux) as v, sum(propositions_d_admissions) as p",
            where='niveau_d_agregation="1"', group_by="regroupement_de_formations")
    return {x["r"]: (x["p"] / x["v"]) for x in d.get("results", []) if x.get("v")}


def affinity_table(spes: list[str]) -> dict:
    """Pour une doublette, {regroupement: {voeux, prop, taux, lift}}."""
    where = " AND ".join(f'doublette="{esc(s)}"' for s in spes) + ' AND niveau_d_agregation="1"'
    rows = ods_all(DS_DOUBLETTES, where=where, order_by="voeux DESC", cap=200)
    base = baseline_by_regroup()
    out = {}
    for r in rows:
        v, p, a = r["voeux"] or 0, r["propositions_d_admissions"] or 0, r["acceptations"] or 0
        if v < 1:
            continue
        taux = p / v
        b = base.get(r["regroupement_de_formations"])
        out[r["regroupement_de_formations"]] = {
            "voeux": v, "prop": p, "acc": a,
            "taux_prop": 100 * taux,
            "taux_moyen": 100 * b if b else None,
            "lift": (taux / b) if b else None,
        }
    return out


def cmd_affinity(args, mapping):
    spes = [resolve_spe(s, mapping) for s in args.spe]
    if len(spes) != 2:
        raise SystemExit("--spe doit etre donne exactement deux fois (la doublette de terminale).")
    tbl = affinity_table(spes)
    if not tbl:
        raise SystemExit(f"Aucune donnee pour la doublette {spes[0]} + {spes[1]}.")
    print(f"Doublette : {spes[0]}  +  {spes[1]}")
    print("Session 2025, bacheliers generaux. taux = propositions / voeux pour CETTE doublette ;")
    print("moy = meme taux toutes doublettes confondues ; lift = taux / moy.\n")
    print(f"{'regroupement de formations':52s} {'voeux':>7s} {'taux':>7s} {'moy':>7s} {'lift':>6s}")
    print("-" * 84)
    rows = sorted(tbl.items(), key=lambda kv: -kv[1]["voeux"])
    if args.by_lift:
        rows = sorted((kv for kv in tbl.items() if kv[1]["voeux"] >= args.min_voeux),
                      key=lambda kv: -(kv[1]["lift"] or 0))
    for name, s in rows[:args.top]:
        if s["voeux"] < args.min_voeux:
            continue
        lift = f"{s['lift']:.2f}" if s["lift"] else "-"
        print(f"{name[:52]:52s} {s['voeux']:7d} {pct(s['taux_prop'],0):>7s} "
              f"{pct(s['taux_moyen'],0):>7s} {lift:>6s}")


# --------------------------------------------------------------------------- #
# search : formations reelles
# --------------------------------------------------------------------------- #
SEARCH_FIELDS = ("cod_aff_form, g_ea_lib_vx as etab, lib_for_voe_ins as formation, "
                 "fili, fil_lib_voe_acc as mention, select_form, ville_etab as ville, "
                 "dep, dep_lib, region_etab_aff as region, capa_fin, voe_tot, acc_tot, "
                 "taux_acces_ens, pct_bg, pct_bt, pct_bp, pct_tbf, pct_tb, pct_b, pct_ab, "
                 "pct_sansmention, pct_bours, lien_form_psup, acad_mies as acad, pct_aca_orig, "
                 "contrat_etab as statut")


def build_where(args) -> str:
    cl = []
    if getattr(args, "fili", None):
        cl.append("(" + " OR ".join(f'fili="{esc(f)}"' for f in args.fili) + ")")
    if getattr(args, "discipline", None):
        cl.append("(" + " OR ".join(f'search(fil_lib_voe_acc,"{esc(m)}")' for m in args.discipline) + ")")
    if getattr(args, "formation", None):
        cl.append("(" + " OR ".join(f'search(lib_for_voe_ins,"{esc(m)}")' for m in args.formation) + ")")
    if getattr(args, "dep", None):
        cl.append("(" + " OR ".join(f'dep="{esc(d)}"' for d in args.dep) + ")")
    if getattr(args, "region", None):
        cl.append("(" + " OR ".join(f'search(region_etab_aff,"{esc(r)}")' for r in args.region) + ")")
    if getattr(args, "ville", None):
        cl.append("(" + " OR ".join(f'search(ville_etab,"{esc(v)}")' for v in args.ville) + ")")
    if getattr(args, "etab", None):
        cl.append(f'search(g_ea_lib_vx,"{esc(args.etab)}")')
    if getattr(args, "select", None) == "selective":
        cl.append('select_form="formation sélective"')
    elif getattr(args, "select", None) == "non-selective":
        cl.append('select_form="formation non sélective"')
    if getattr(args, "public", False):
        cl.append('contrat_etab="Public"')
    if getattr(args, "min_capa", None):
        cl.append(f"capa_fin >= {int(args.min_capa)}")
    if getattr(args, "min_taux", None) is not None:
        cl.append(f"taux_acces_ens >= {int(args.min_taux)}")
    if getattr(args, "max_taux", None) is not None:
        cl.append(f"taux_acces_ens <= {int(args.max_taux)}")
    return " AND ".join(cl)


def est_distanciel(row: dict) -> bool:
    """Vrai si l'intitule signale une formation entierement a distance."""
    t = norm(row.get("formation") or row.get("mention") or "")
    return "distanciel" in t or "a distance" in t or "enseignement a distance" in t


def fetch_formations(args, cap: int) -> list:
    where = build_where(args)
    kw = {"select": SEARCH_FIELDS, "order_by": "taux_acces_ens DESC"}
    if where:
        kw["where"] = where
    rows = ods_all(DS_FORMATIONS, cap=cap, **kw)
    if getattr(args, "presentiel", False):
        rows = [r for r in rows if not est_distanciel(r)]
    return rows


def cmd_search(args, mapping):
    rows = fetch_formations(args, cap=max(args.limit, 100))
    print(f"{len(rows)} formation(s). Session 2025.\n")
    print("CE QUE VEUT DIRE CHAQUE COLONNE")
    print("  places      places offertes par la formation en 2025")
    print("  candidats   nombre de candidats qui ont formule ce voeu")
    print("  recoivent%  part de ces candidats qui ont recu une proposition d'admission")
    print("              (c'est le « taux d'acces » publie par le ministere)")
    print("  mentionTB%  part des admis qui avaient une mention tres bien (felicitations incluses)\n")
    print(f"{'code':>6s} {'etablissement / formation':56s} {'ville':16s} "
          f"{'places':>6s} {'candidats':>9s} {'recoivent%':>10s} {'mentionTB%':>10s}")
    print("-" * 120)
    for r in rows[:args.limit]:
        tbp = (r.get("pct_tb") or 0) + (r.get("pct_tbf") or 0)
        lbl = libelle_formation(r)
        print(f"{r['cod_aff_form']:>6s} {lbl[:56]:56s} {(r['ville'] or '')[:16]:16s} "
              f"{r['capa_fin'] or 0:6d} {r['voe_tot'] or 0:9d} "
              f"{pct(r.get('taux_acces_ens'),0):>10s} {pct(tbp,0):>10s}")
    if len(rows) > args.limit:
        print(f"\n... {len(rows) - args.limit} de plus (--limit pour en voir davantage).")


# --------------------------------------------------------------------------- #
# fiche : criteres d'examen des voeux (HTML public Parcoursup)
# --------------------------------------------------------------------------- #
IMPORTANCE = ("Essentiel", "Très important", "Important", "Complémentaire")


def html_lines(fragment: str) -> list[str]:
    txt = re.sub(r"(?is)<(script|style).*?</\1>", " ", fragment)
    txt = re.sub(r"<[^>]+>", "\n", txt)
    txt = _html.unescape(txt)
    return [l.strip() for l in txt.split("\n") if l.strip()]


def parse_fiche(cod: str, ttl: int = CACHE_TTL) -> dict:
    raw = http_get(FICHE_URL.format(cod=urllib.parse.quote(str(cod))), text=True, ttl=ttl)
    out = {"cod_aff_form": str(cod), "url": FICHE_URL.format(cod=cod)}

    m = re.search(r"<title>(.*?)</title>", raw, re.S)
    if m:
        out["titre"] = _html.unescape(re.sub(r"\s+", " ", m.group(1))).replace("Fiche formation - ", "").strip()

    # --- grille d'analyse : les 4 poids globaux ---
    i = raw.find("Grille d’analyse des candidatures")
    if i < 0:
        i = raw.find("Grille d'analyse des candidatures")
    poids = {}
    if i >= 0:
        lines = html_lines(raw[i:i + 6000])
        for a, b in zip(lines, lines[1:]):
            mm = re.fullmatch(r"(\d+)\s*%", b)
            if mm and a.lower() not in ("au total",) and len(a) < 60:
                poids.setdefault(a, int(mm.group(1)))
    out["poids_globaux"] = poids

    # --- criteres detailles + degre d'importance ---
    criteres, section = [], None
    j = raw.find("Détails de la grille")
    if j < 0:
        j = i
    if j >= 0:
        lines = html_lines(raw[j:j + 40000])
        buf = []
        for k, l in enumerate(lines):
            ms = re.match(r"^(Vos|Votre)\s+(.{3,90}?)\s+compte(?:nt)?\s+pour\s+(\d+)\s*%", l)
            if ms:
                section = {"intitule": ms.group(2).strip(), "poids": int(ms.group(3))}
                buf = []
                continue
            if l in IMPORTANCE and k + 1 < len(lines) and re.fullmatch(r"\d sur 4", lines[k + 1]):
                deg = int(lines[k + 1][0])
                parts = [b for b in buf if b not in (
                    "Critères retenus par la commission d'examen des voeux",
                    "Éléments évalués", "Degré d'importance des critères", "Fermer")]
                if parts and section:   # avant la 1re section : c'est la legende, on ignore
                    criteres.append({
                        "section": section["intitule"] if section else None,
                        "poids_section": section["poids"] if section else None,
                        "critere": parts[0],
                        "detail": " / ".join(parts[1:]) or None,
                        "importance": l, "importance_sur_4": deg,
                    })
                buf = []
                continue
            if re.fullmatch(r"\d sur 4", l) or l.startswith("Légende"):
                continue
            buf.append(l)
            if len(buf) > 6:
                buf = buf[-6:]
    out["criteres"] = criteres

    # --- blocs de texte ---
    def grab(start: str, stop_markers: tuple, limit: int = 12000) -> str | None:
        k = raw.find(start)
        if k < 0:
            return None
        lines = html_lines(raw[k:k + limit])[1:]
        keep = []
        for l in lines:
            if any(l.startswith(s) for s in stop_markers):
                break
            keep.append(l)
        return "\n".join(keep).strip() or None

    out["attendus_nationaux"] = grab(
        "Les attendus nationaux",
        ("Découvrir la formation", "Consulter les modalités", "Les conditions pour candidater"))
    out["conditions"] = grab(
        "Les conditions pour candidater",
        ("Comprendre les critères", "Visualiser les chiffres", "Information"))
    out["conseils"] = grab("Conseils aux candidats",
                           ("Grille d’analyse", "Grille d'analyse", "Les attendus"))

    # --- reussite et devenir (bloc « La réussite des étudiants ») ---
    k = raw.find("La réussite des étudiants")
    if k >= 0:
        blob = "\n".join(html_lines(raw[k:k + 20000])[:60])
        mp = re.search(r"Taux de passage en 2ème année\s*\n(?:Taux\s*:\s*)?([\d.,]+)\s*%", blob)
        mr = re.search(r"Taux de réussite en 3 ou 4 ans\s*\n([\d.,]+)\s*%", blob)
        out["taux_passage_2a"] = float(mp.group(1).replace(",", ".")) if mp else None
        out["taux_reussite_3_4a"] = float(mr.group(1).replace(",", ".")) if mr else None
        libelles = {"sont en emploi salarié en France": "emploi",
                    "poursuivent leur formation": "poursuite",
                    "sont dans une autre situation": "autre"}
        dev = {}
        for val, lab in re.findall(r"(\d+)\s*%\n(" + "|".join(libelles) + ")", blob):
            dev[libelles[lab]] = int(val)
        out["devenir"] = dev or None
        ms = re.search(r"([\d   ]+)€\s*\nSalaire médian", blob)
        out["salaire_median"] = int(re.sub(r"\D", "", ms.group(1))) if ms else None
    return out


def cmd_fiche(args, mapping):
    for cod in args.cod:
        f = parse_fiche(cod, ttl=0 if args.no_cache else CACHE_TTL)
        print("=" * 100)
        print(f"[{f['cod_aff_form']}] {f.get('titre', '?')}")
        print(f['url'])
        if f["poids_globaux"]:
            print("\n## Grille d'analyse des candidatures (poids fixes par la commission d'examen des voeux)")
            for k, v in f["poids_globaux"].items():
                print(f"   {k:45s} {v:3d} %")
        if f["criteres"]:
            print("\n## Criteres retenus, par degre d'importance")
            for c in sorted(f["criteres"], key=lambda c: -c["importance_sur_4"]):
                print(f"   [{c['importance_sur_4']}/4 {c['importance']:14s}] {c['critere']}"
                      f"   (bloc « {c['section']} », {c['poids_section']}%)")
                if c["detail"]:
                    print(f"            {c['detail'][:160]}")
        bits = []
        if f.get("taux_passage_2a") is not None:
            bits.append(f"passage en 2e annee : {f['taux_passage_2a']:.1f}%")
        if f.get("taux_reussite_3_4a") is not None:
            bits.append(f"licence obtenue en 3-4 ans : {f['taux_reussite_3_4a']:.1f}%")
        if f.get("devenir"):
            bits.append("devenir : " + ", ".join(f"{k} {v}%" for k, v in f["devenir"].items()))
        if f.get("salaire_median"):
            bits.append(f"salaire median national du diplome : {f['salaire_median']} EUR net")
        if bits:
            print("\n## Reussite et devenir\n   " + "\n   ".join(bits))
        if f.get("attendus_nationaux") and not args.short:
            print("\n## Attendus nationaux\n" + f["attendus_nationaux"])
        if f.get("conseils") and not args.short:
            print("\n## Conseils aux candidats\n" + f["conseils"])
        if args.json:
            print("\n" + json.dumps(f, ensure_ascii=False, indent=2))


# --------------------------------------------------------------------------- #
# secteur geographique
# --------------------------------------------------------------------------- #
def academies() -> list[str]:
    d = ods(DS_FORMATIONS, "facets", facet="acad_mies")
    return [x["value"] for x in d["facets"][0]["facets"]]


def resolve_academie(val: str) -> str:
    """Nom d'academie, code de departement ou nom de ville -> libelle exact de acad_mies.

    Rien n'est code en dur : la correspondance est lue dans le jeu de donnees, donc
    elle suit les redecoupages academiques sans maintenance.
    """
    acs = academies()
    for a in acs:
        if norm(a) == norm(val):
            return a
    if re.fullmatch(r"\d{2,3}|2[ab]", val, re.I):
        champ, cible = "dep", val.upper()
    else:
        champ, cible = "ville", val
    where = f'dep="{esc(cible)}"' if champ == "dep" else f'search(ville_etab,"{esc(val)}")'
    d = ods(DS_FORMATIONS, "facets", facet="acad_mies", where=where)
    trouve = d["facets"][0]["facets"] if d.get("facets") else []
    if not trouve:
        raise SystemExit(
            f"Impossible de rattacher {val!r} a une academie.\n"
            f"Donne un code de departement (62), une ville qui accueille une formation "
            f"Parcoursup, ou une academie :\n  " + "\n  ".join(sorted(acs)))
    trouve.sort(key=lambda x: -x["count"])
    return trouve[0]["value"]


def facteur_secteur(row: dict, mon_academie: str | None):
    """(facteur, dans_le_secteur) pour une formation donnee.

    Le quota de secteur ne s'applique qu'aux formations NON SELECTIVES (licences,
    PASS) : pour une formation selective, le facteur vaut 1 et l'info est None.
    L'ampleur vient de pct_aca_orig, la part des admis venant de l'academie de
    l'etablissement : tres elevee, la formation recrute chez elle et se ferme a un
    candidat d'ailleurs ; basse, elle recrute nationalement.
    """
    if not mon_academie:
        return 1.0, None
    if (row.get("select_form") or "") != "formation non sélective":
        return 1.0, None
    a = row.get("pct_aca_orig")
    if a is None:
        return 1.0, None
    a /= 100.0
    if (row.get("acad") or row.get("acad_mies")) == mon_academie:
        return min(1.30, max(1.0, 0.85 + 0.5 * a)), True
    return min(1.0, max(0.25, 1.25 * (1 - a) + 0.15)), False


# --------------------------------------------------------------------------- #
# reussite en licence selon la mention au bac
# --------------------------------------------------------------------------- #
def secteurs_reussite() -> list[str]:
    d = ods(DS_REUSSITE, "facets", facet="sect_disciplinaire_lib")
    return [x["value"] for x in d["facets"][0]["facets"]]


def secteur_reussite(reg: str | None, mapping: dict):
    """regroupement_de_formations -> (champ, valeur) du jeu « reussite », ou None.

    Le jeu ne couvre que les licences universitaires : BTS, BUT, CPGE et ecoles
    renvoient None, et c'est normal.
    """
    if not reg:
        return None
    ovr = mapping.get("reussite_secteur", {})
    if reg in ovr:
        return ("sect_disciplinaire_lib", ovr[reg])
    gd = mapping.get("reussite_grande_discipline", {})
    if reg in gd:
        return ("gd_discipline_lib", gd[reg])
    if not reg.startswith("Licence"):
        return None
    base = reg[len("Licence "):] if reg.startswith("Licence ") else reg
    for s in secteurs_reussite():
        if norm(s) == norm(base):
            return ("sect_disciplinaire_lib", s)
    return None


def reussite_table(champ: str, valeur: str) -> dict:
    """{mention au bac: {effectif, passage_1an, passage_1_2ans, reussite_3_4ans}}."""
    d = ods(DS_REUSSITE, "records", where=f'{champ}="{esc(valeur)}"',
            group_by="mention_bac_lib", limit=20,
            select="mention_bac_lib as men, sum(effectif_neobacheliers_passage) as np, "
                   "sum(passage_en_l2_1_an) as p1, sum(passage_en_l2_1_2_ans) as p12, "
                   "sum(effectif_neobacheliers_reussite) as nr, sum(reussite_3_4_ans) as r34")
    out = {}
    for x in d.get("results", []):
        if not x.get("np") or not x.get("nr"):
            continue
        out[x["men"]] = {
            "effectif": x["np"],
            "passage_1an": 100 * x["p1"] / x["np"],
            "passage_1_2ans": 100 * x["p12"] / x["np"],
            "reussite_3_4ans": 100 * x["r34"] / x["nr"],
        }
    return out


AVERTISSEMENT_REUSSITE = (
    "Source : MESR, passage mesure sur la cohorte 2014, obtention sur la cohorte 2012 "
    "(jeu fige depuis 2017), donc AVANT la reforme du bac 2021 : ces chiffres ne "
    "connaissent pas les specialites. A lire comme l'ordre de grandeur de l'effet de "
    "la mention, jamais comme une prediction individuelle.")


def cmd_reussite(args, mapping):
    if args.regroup:
        cle = secteur_reussite(args.regroup, mapping)
        if not cle:
            raise SystemExit(f"Pas de donnee de reussite pour « {args.regroup} » "
                             f"(le jeu ne couvre que les licences universitaires).")
    else:
        hits = [s for s in secteurs_reussite() if norm(args.discipline) in norm(s)]
        if not hits:
            raise SystemExit("Discipline inconnue. Valeurs possibles :\n  "
                             + "\n  ".join(sorted(secteurs_reussite())))
        if len(hits) > 1 and args.discipline not in hits:
            raise SystemExit("Discipline ambigue, precise :\n  " + "\n  ".join(hits))
        cle = ("sect_disciplinaire_lib", hits[0] if args.discipline not in hits else args.discipline)
    tbl = reussite_table(*cle)
    if not tbl:
        raise SystemExit(f"Aucune donnee pour {cle[1]}.")
    print(f"Licence « {cle[1]} » — parcours des neobacheliers selon leur mention au bac\n")
    print(f"{'mention au bac':28s} {'effectif':>9s} {'L2 en 1 an':>11s} "
          f"{'L2 en 1-2 ans':>14s} {'licence en 3-4 ans':>19s}")
    print("-" * 86)
    for men in REUSSITE_ORDRE:
        s = tbl.get(men)
        if not s:
            continue
        print(f"{men:28s} {s['effectif']:9.0f} {s['passage_1an']:10.1f}% "
              f"{s['passage_1_2ans']:13.1f}% {s['reussite_3_4ans']:18.1f}%")
    print("\n" + AVERTISSEMENT_REUSSITE)


# --------------------------------------------------------------------------- #
# insertion : devenir des diplomes de MASTER par etablissement (enquete SIES)
# --------------------------------------------------------------------------- #
def _num(v):
    """Valeur numerique d'un champ insertion, ou None si « ns »/vide."""
    if v in (None, "", "ns", "nd", "."):
        return None
    try:
        return float(str(v).replace(",", "."))
    except ValueError:
        return None


INSERTION_CHAMPS = ("etablissement, academie, discipline, annee, situation, "
                    "taux_dinsertion, taux_d_emploi, emplois_cadre, emplois_stables, "
                    "salaire_net_median_des_emplois_a_temps_plein as salaire")


def cmd_insertion(args, mapping):
    cl = [f'search(discipline,"{esc(args.discipline)}")',
          f'annee="{esc(args.annee)}"',
          f'search(situation,"{esc(str(args.situation))}")']
    if args.etab:
        cl.append(f'search(etablissement,"{esc(args.etab)}")')
    rows = ods_all(DS_INSERTION_MASTER, where=" AND ".join(cl),
                   select=INSERTION_CHAMPS, cap=3000)
    cle = {"salaire": "salaire", "cadres": "emplois_cadre",
           "insertion": "taux_dinsertion", "stables": "emplois_stables",
           "emploi": "taux_d_emploi"}.get(args.sort, "salaire")
    vus = [r for r in rows if _num(r.get(cle)) is not None]
    vus.sort(key=lambda r: _num(r.get(cle)), reverse=True)
    masques = len(rows) - len(vus)

    print(f"Insertion des diplomes de MASTER « {args.discipline} » par etablissement — "
          f"enquete {args.annee}, {args.situation} mois apres le diplome.\n")
    print("CE QUE VEUT DIRE CHAQUE COLONNE")
    print("  insertion%  part des diplomes en emploi (hors poursuite d'etudes)")
    print("  emploi%     taux d'emploi")
    print("  cadres%     part des emplois de niveau cadre ou profession intermediaire")
    print("  stables%    part des emplois stables (CDI, fonctionnaire)")
    print("  salaire     salaire net mensuel median d'un emploi a temps plein (euros)")
    print(f"  (trie par « {args.sort} », decroissant)\n")
    print(f"{'etablissement':44s} {'academie':14s} {'insertion%':>10s} {'emploi%':>8s} "
          f"{'cadres%':>8s} {'stables%':>8s} {'salaire':>9s}")
    print("-" * 106)
    for r in vus[:args.limit]:
        def g(k):
            v = _num(r.get(k))
            return "-" if v is None else f"{v:.0f}%"
        sal = _num(r.get("salaire"))
        sal_s = "-" if sal is None else f"{sal:.0f} EUR"
        print(f"{(r.get('etablissement') or '')[:44]:44s} {(r.get('academie') or '')[:14]:14s} "
              f"{g('taux_dinsertion'):>10s} {g('taux_d_emploi'):>8s} {g('emplois_cadre'):>8s} "
              f"{g('emplois_stables'):>8s} {sal_s:>9s}")
    if masques:
        print(f"\nNote : {masques} etablissement(s) masque(s) (effectif trop faible, « ns ») "
              f"pour le tri « {args.sort} ».")
    print("\nATTENTION : ce sont les diplomes de MASTER (toutes specialites de la discipline), "
          "pas les licences. L'entree en master est elle-meme selective et distincte "
          "(plateforme « Mon Master ») : ces chiffres decrivent le devenir APRES le master, "
          "jamais un taux de passage licence -> master. Enquete nationale par etablissement ; "
          "derniere annee disponible : 2020.")


# --------------------------------------------------------------------------- #
# masters : mentions de master qui font suite a une mention de licence (MESR)
# --------------------------------------------------------------------------- #
def cmd_masters(args, mapping):
    rows = ods_all(DS_LIC_MASTER, where=f'search(licence,"{esc(args.licence)}")',
                   select="licence, master", cap=1000)
    if not rows:
        dispo = sorted({r.get("licence") for r in
                        ods_all(DS_LIC_MASTER, select="licence", cap=1000) if r.get("licence")})
        raise SystemExit("Mention de licence inconnue. Valeurs possibles :\n  " + "\n  ".join(dispo))
    par = {}
    for r in rows:
        par.setdefault(r.get("licence"), []).append(r.get("master"))
    for lic in sorted(par):
        ms = sorted({m for m in par[lic] if m})
        print(f"Licence « {lic} » -> {len(ms)} mention(s) de master qui la prolongent :")
        for m in ms:
            print(f"   - {m}")
        print()
    print("Source : MESR, « mentions de licence vers master » (passerelles nationales). "
          "C'est la liste officielle des masters qui font suite a cette licence ; l'admission "
          "en master reste selective et se fait sur « Mon Master ». Ne dit rien du taux d'admission.")


# --------------------------------------------------------------------------- #
# reussite-etab : reussite et valeur ajoutee en licence PAR ETABLISSEMENT
# Source : note flash SIES n°2026-31 (session 2025), fichier xlsx officiel archive
# sur Zenodo (URL stable, DOI). Lu en stdlib (zipfile + xml), mis en cache.
# --------------------------------------------------------------------------- #
ZENODO_REUSSITE_ETAB_URL = "https://zenodo.org/api/records/22256087/files/1316_2.xlsx/content"
ZENODO_REUSSITE_ETAB_SHEET = "Réussite en 3 ou 4 ans"
_XLNS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_XLR = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def http_bytes(url: str, ttl: int = CACHE_TTL) -> bytes:
    """Telecharge un fichier binaire (xlsx...) avec cache disque."""
    path = _cache_path(url) + ".bin"
    if ttl and os.path.exists(path) and time.time() - os.path.getmtime(path) < ttl:
        with open(path, "rb") as fh:
            return fh.read()
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                raw = resp.read()
            break
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 500, 502, 503, 504) and attempt < 3:
                time.sleep(2 ** attempt)
                continue
            raise SystemExit(f"Erreur HTTP {exc.code} en telechargeant {url}")
        except urllib.error.URLError as exc:
            raise SystemExit(f"Telechargement impossible ({url}) : {exc}")
    with open(path, "wb") as fh:
        fh.write(raw)
    return raw


def _xl_colnum(ref: str) -> int:
    n = 0
    for ch in ref:
        if ch.isalpha():
            n = n * 26 + (ord(ch.upper()) - 64)
        else:
            break
    return n


def xlsx_rows(data: bytes, sheet_name: str) -> list:
    """Lignes d'une feuille xlsx (stdlib), chaque ligne = liste de cellules texte."""
    z = zipfile.ZipFile(io.BytesIO(data))
    ss = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")):
            ss.append("".join(t.text or "" for t in si.iter(_XLNS + "t")))
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    rid2tgt = {r.get("Id"): r.get("Target") for r in rels}
    target = None
    for sh in ET.fromstring(z.read("xl/workbook.xml")).iter(_XLNS + "sheet"):
        if sh.get("name") == sheet_name:
            t = rid2tgt.get(sh.get(_XLR + "id"), "")
            target = t if t.startswith("xl/") else "xl/" + t.lstrip("/")
            break
    if not target:
        raise SystemExit(f"Feuille « {sheet_name} » absente du fichier SIES.")
    rows = []
    for row in ET.fromstring(z.read(target)).iter(_XLNS + "row"):
        cells = {}
        for c in row.findall(_XLNS + "c"):
            ref = c.get("r") or ""
            t = c.get("t")
            v = c.find(_XLNS + "v")
            iss = c.find(_XLNS + "is")
            if t == "s" and v is not None:
                val = ss[int(v.text)]
            elif t == "inlineStr" and iss is not None:
                val = "".join(x.text or "" for x in iss.iter(_XLNS + "t"))
            elif v is not None:
                val = v.text
            else:
                val = ""
            cells[_xl_colnum(ref)] = val
        rows.append([cells.get(i, "") for i in range(1, (max(cells) if cells else 0) + 1)])
    return rows


# colonnes utiles de la feuille (1-based)
RETAB_COL = {"etab": 1, "disc": 2, "inscrits": 3, "r3": 5, "va3": 9, "r34": 14, "va34": 18}


def cmd_reussite_etab(args, mapping):
    rows = xlsx_rows(http_bytes(ZENODO_REUSSITE_ETAB_URL), ZENODO_REUSSITE_ETAB_SHEET)
    start = None
    for i, r in enumerate(rows):
        if any("tablissement" in (c or "").lower() for c in r[:2]):
            start = i + 1
            break
    if start is None:
        raise SystemExit("Structure du fichier SIES inattendue (entete introuvable).")

    def cell(r, k):
        i = RETAB_COL[k]
        return r[i - 1] if len(r) >= i else ""

    def num(v):
        try:
            return float(str(v).replace(",", "."))
        except (ValueError, TypeError):
            return None

    nd = norm(args.discipline)
    sel = []
    for r in rows[start:]:
        e = cell(r, "etab")
        d = cell(r, "disc")
        if not e or not d or "ensemble" in norm(e):
            continue
        if nd and nd not in norm(d):
            continue
        if args.etab and norm(args.etab) not in norm(e):
            continue
        sel.append(r)
    cle = {"va": "va34", "reussite": "r34", "va3": "va3", "reussite3": "r3"}.get(args.sort, "va34")
    sel = [r for r in sel if num(cell(r, cle)) is not None]
    sel.sort(key=lambda r: num(cell(r, cle)), reverse=True)
    if not sel:
        raise SystemExit(f"Aucun etablissement pour la discipline « {args.discipline} ». "
                         "Grandes disciplines : Droit, Economie, Arts/lettres/langues/SHS, Sciences-sante, STAPS.")

    print(f"Reussite et valeur ajoutee en licence « {args.discipline} » PAR ETABLISSEMENT.")
    print(f"Source : note flash SIES n°2026-31 (session 2025), fichier officiel. "
          f"{len(sel)} etablissement(s), tri par « {args.sort} ».\n")
    print("CE QUE VEUT DIRE CHAQUE COLONNE")
    print("  inscrits    inscrits en L1 dans cette discipline")
    print("  reuss3ans%  part qui obtient la licence en 3 ans (taux observe)")
    print("  reuss3-4a%  part qui l'obtient en 3 ou 4 ans (taux observe)")
    print("  val.ajout.  VALEUR AJOUTEE (3-4 ans) : ecart, en points, entre le taux observe et")
    print("              le taux ATTENDU vu le profil des etudiants de la fac (origine sociale,")
    print("              mention au bac, serie...). + = la fac fait MIEUX que son profil ; - = moins.\n")
    print(f"{'etablissement':40s} {'inscrits':>8s} {'reuss3ans%':>10s} {'reuss3-4a%':>10s} {'val.ajout.':>10s}")
    print("-" * 84)
    for r in sel[:args.limit]:
        def fmt(k):
            v = num(cell(r, k))
            if v is None:
                return "-"
            return f"{v:+.1f}" if k.startswith("va") else f"{v:.1f}"
        e = (cell(r, "etab") or "").title()
        ins = cell(r, "inscrits")
        print(f"{e[:40]:40s} {str(ins):>8s} {fmt('r3'):>10s} {fmt('r34'):>10s} {fmt('va34'):>10s}")
    print("\nA DIRE A CHAQUE FOIS :")
    print("- La valeur ajoutee peut aussi refleter les pratiques de NOTATION d'une fac, pas que sa qualite.")
    print("- Donnee par GRANDE discipline (pas par mention fine), cohorte 2022 (3 ans) / 2021 (3-4 ans), session 2025.")
    print("- Il n'existe aucun classement officiel : ne presente pas ce tri comme un palmares.")


# --------------------------------------------------------------------------- #
# match : le croisement
# --------------------------------------------------------------------------- #
def regroup_for(row: dict, mapping: dict) -> str | None:
    """Trouve le regroupement_de_formations correspondant a une formation."""
    fili, men = row.get("fili") or "", row.get("mention") or ""
    direct = mapping["fili_to_regroup"].get(fili)
    if direct:
        return direct[0]
    if fili in ("Licence", "Licence_Las"):
        if fili == "Licence_Las":
            return "Licence L.AS"
        for k, v in mapping["licence_mention_to_regroup"].items():
            if norm(k) == norm(men):
                return v
        return None
    if fili == "CPGE":
        for k, v in mapping["cpge_to_regroup"].items():
            if norm(men).startswith(norm(k)):
                return v
        return None
    if fili in ("BTS", "BUT"):
        n = norm(men)
        prod = sum(1 for kw in mapping["bts_but_production_kw"] if kw in n)
        serv = sum(1 for kw in mapping["bts_but_service_kw"] if kw in n)
        if prod == serv:
            return None
        return f"{fili} {'Production' if prod > serv else 'Service'}"
    return None


def libelle_formation(row: dict) -> str:
    """Intitule lisible : celui que le candidat voit sur Parcoursup, degraisse.

    On garde l'intitule complet (lib_for_voe_ins) plutot que la seule mention, parce
    que c'est lui qui porte « Entierement en distanciel », « Double licence »,
    « Parcours ... » : des informations decisives qu'un libelle court escamote.
    """
    t = row.get("formation") or row.get("mention") or ""
    t = re.sub(r"^(Licence - Double diplôme - Licence |Double licence - |Licence - |"
               r"Licence_Las - |BTS - |BUT - |CPGE - )", "", t)
    t = re.sub(r"\s*-\s*$", "", re.sub(r"\s+", " ", t)).strip()
    return f"{row.get('etab', '')} — {t or row.get('mention') or '?'}"


def part_admis_en_dessous(row: dict, mention: str) -> float | None:
    """Part des admis (en %) dont la mention est STRICTEMENT inferieure a celle du candidat.

    C'est la bonne lecture : plus elle est elevee, plus le candidat se situe au-dessus
    du profil courant des admis, donc plus la formation est a sa portee. A l'inverse,
    une part proche de 0 veut dire que le candidat se situe au bas de la cohorte admise.
    Les admis « mention non renseignee » sont hors du calcul (ils n'informent pas).
    """
    idx = MENTIONS.index(mention)
    vals = [row.get("pct_" + m) for m in MENTIONS[:idx]]
    connus = [row.get("pct_" + m) for m in MENTIONS]
    if all(v is None for v in connus) or sum(v or 0.0 for v in connus) < 1:
        return None
    # Les pct_* publies sont arrondis et peuvent totaliser un peu plus de 100.
    return min(100.0, sum(v or 0.0 for v in vals))


def cmd_match(args, mapping):
    spes = [resolve_spe(s, mapping) for s in args.spe]
    if len(spes) != 2:
        raise SystemExit("--spe doit etre donne exactement deux fois (la doublette de terminale).")
    mention = MENTION_ALIASES.get(norm(args.mention), None) if args.mention else None
    if args.mention and mention is None:
        raise SystemExit("--mention : sans | ab | b | tb | tbf")
    bac_field = BAC_PCT[args.bac]
    mon_academie = resolve_academie(args.academie) if getattr(args, "academie", None) else None

    aff = affinity_table(spes)
    rows = fetch_formations(args, cap=args.scan)
    if not rows:
        raise SystemExit("Aucune formation ne correspond aux filtres. Elargis --fili / --dep / --discipline.")

    scored, unmapped = [], 0
    for r in rows:
        base = r.get("taux_acces_ens")
        if base is None:
            continue
        reg = regroup_for(r, mapping)
        lift = aff.get(reg, {}).get("lift") if reg else None
        if reg is None or lift is None:
            unmapped += 1
        lift_c = min(max(lift, 0.6), 1.6) if lift else 1.0

        # Type de bac : penalise seulement une sous-representation. Jamais de bonus :
        # le taux d'acces publie inclut deja les candidats de ce bac.
        bacp = r.get(bac_field)
        if bacp is None:
            bac_f = 1.0
        elif bacp < 1:
            bac_f = 0.05          # aucun admis de ce bac en 2025 : porte quasi fermee
        else:
            bac_f = min(1.0, 0.10 + 0.045 * bacp)   # 0% -> 0.10 ; 20% et + -> 1.00

        men_f, men_share = 1.0, None
        if mention:
            men_share = part_admis_en_dessous(r, mention)
            if men_share is not None:
                # 0% d'admis en dessous -> le candidat est au plancher (0.70)
                # 24% -> profil courant (1.00) ; 44% et + -> nettement au-dessus (1.25)
                men_f = min(1.25, max(0.60, 0.70 + 0.0125 * men_share))

        sect_f, dans_secteur = facteur_secteur(r, mon_academie)

        est = min(99.0, base * lift_c * bac_f * men_f * sect_f)
        tier = "securite" if est >= 60 else ("cible" if est >= 25 else "ambition")
        scored.append({**r, "regroupement": reg, "lift": lift, "bac_pct": bacp,
                       "mention_share": men_share, "sect_f": sect_f,
                       "dans_secteur": dans_secteur, "estime": est, "tier": tier})

    scored.sort(key=lambda s: -s["estime"])
    print(f"Doublette : {spes[0]} + {spes[1]}")
    print(f"Bac {args.bac}" + (f", mention visee {MENTION_LABELS[mention]}" if mention else "")
          + (f", academie de {mon_academie}" if mon_academie else "")
          + f" — {len(scored)} formation(s) evaluee(s), session 2025.")
    print("\nCE QUE VEUT DIRE CHAQUE COLONNE")
    print("  places      places offertes par la formation en 2025")
    print("  recoivent%  part des candidats qui ont recu une proposition d'admission en 2025")
    print("              (c'est le « taux d'acces » publie par le ministere)")
    print("  affinite    avantage de ta doublette de specialites dans cette famille de formations :")
    print("              1.00 = comme la moyenne des doublettes, 1.20 = 20% de mieux, 0.80 = 20% de moins")
    print(f"  bac{args.bac[:3]}%     part des admis 2025 qui avaient un bac {args.bac}")
    if mention:
        print("  tumieux%    part des admis 2025 qui avaient une mention PLUS FAIBLE que celle que tu")
        print(f"              vises ({MENTION_LABELS[mention]}) : plus c'est eleve, plus tu es au-dessus du profil retenu")
    else:
        print("  tumieux%    vide : donne --mention pour comparer ton profil a celui des admis")
    if mon_academie:
        print(f"  secteur     quota de secteur geographique. « in » = formation de ton academie")
        print(f"              ({mon_academie}), tu es prioritaire. « HORS » = autre academie, avec le")
        print("              coefficient applique : d'autant plus penalisant que la formation remplit")
        print("              avec ses propres candidats. « - » = formation selective, pas de quota.")
    print("  estime%     recoivent% corrige par les colonnes precedentes. ORDRE DE GRANDEUR sur une")
    print("              cohorte passee, PAS une probabilite individuelle.\n")

    for tier, titre in (("securite", "SECURITE (estime >= 60%)"),
                        ("cible", "CIBLE (25-60%)"),
                        ("ambition", "AMBITION (< 25%)")):
        grp = [s for s in scored if s["tier"] == tier]
        if not grp:
            continue
        print(f"### {titre} — {len(grp)} formation(s)")
        col_sect = f" {'secteur':>11s}" if mon_academie else ""
        print(f"{'code':>6s} {'etablissement / formation':50s} {'ville':14s} {'places':>6s} "
              f"{'recoivent%':>10s} {'affinite':>8s} {'bac' + args.bac[:3] + '%':>8s} "
              f"{'tumieux%':>8s}{col_sect} {'estime%':>7s}")
        print("-" * (118 + (12 if mon_academie else 0)))
        for s in grp[:args.limit]:
            lbl = libelle_formation(s)
            if not mon_academie:
                cell = ""
            elif s["dans_secteur"] is None:
                cell = f" {'selective':>11s}"
            else:
                tag = "in" if s["dans_secteur"] else "HORS"
                cell = f" {tag + ' x' + format(s['sect_f'], '.2f'):>11s}"
            print(f"{s['cod_aff_form']:>6s} {lbl[:50]:50s} {(s['ville'] or '')[:14]:14s} "
                  f"{s['capa_fin'] or 0:6d} {pct(s['taux_acces_ens'],0):>10s} "
                  f"{(format(s['lift'], '.2f') if s['lift'] else '-'):>8s} "
                  f"{pct(s['bac_pct'],0):>8s} {pct(s['mention_share'],0):>8s}{cell} {s['estime']:6.0f}%")
        if len(grp) > args.limit:
            print(f"   ... {len(grp) - args.limit} de plus")
        print()
    # --- et une fois entre : la reussite selon la mention, par discipline ---
    familles = {}
    for s in scored:
        if s["regroupement"]:
            familles[s["regroupement"]] = familles.get(s["regroupement"], 0) + 1
    lignes = []
    for reg, n in sorted(familles.items(), key=lambda kv: -kv[1])[:4]:
        cle = secteur_reussite(reg, mapping)
        if not cle:
            continue
        tbl = reussite_table(*cle)
        if not tbl:
            continue
        men_lab = REUSSITE_MENTION.get(mention) if mention else None
        s = tbl.get(men_lab) if men_lab else None
        ens = tbl.get("Assez bien")
        if s:
            lignes.append(f"   {reg[:44]:44s} ({n:3d} formations)  passage en L2 du 1er coup "
                          f"{s['passage_1an']:.0f}%, licence en 3-4 ans {s['reussite_3_4ans']:.0f}%")
        elif ens:
            lignes.append(f"   {reg[:44]:44s} ({n:3d} formations)  mention assez bien : "
                          f"licence en 3-4 ans {ens['reussite_3_4ans']:.0f}%")
    if lignes:
        titre = (f"ET UNE FOIS ENTRE — reussite observee avec une mention {MENTION_LABELS[mention]}"
                 if mention else "ET UNE FOIS ENTRE — reussite observee")
        print(f"### {titre}")
        print("\n".join(lignes))
        print("   " + AVERTISSEMENT_REUSSITE.replace(". ", ".\n   ") + "\n")

    if unmapped:
        print(f"Note : {unmapped} formation(s) sans correspondance dans le jeu de donnees "
              f"« doublettes » (lift = '-'). Leur estimation ne tient pas compte de la specialite.")
    print("Etape suivante : `psup.py fiche <code>` pour lire la grille de criteres de chaque formation retenue.")


# --------------------------------------------------------------------------- #
def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("specialites", help="liste les 13 specialites et leurs alias").set_defaults(fn=cmd_specialites)
    sub.add_parser("filieres", help="liste les filieres et regroupements disponibles").set_defaults(fn=cmd_filieres)

    a = sub.add_parser("affinity", help="doublette de specialites -> familles de formations")
    a.add_argument("--spe", action="append", required=True, help="a donner deux fois")
    a.add_argument("--top", type=int, default=25)
    a.add_argument("--min-voeux", type=int, default=200)
    a.add_argument("--by-lift", action="store_true", help="trier par lift au lieu du volume")
    a.set_defaults(fn=cmd_affinity)

    def geo(q):
        q.add_argument("--fili", action="append", help="Licence, BTS, BUT, CPGE, PASS, Licence_Las, ...")
        q.add_argument("--discipline", action="append",
                       help="texte cherche dans la mention/specialite de la formation (fil_lib_voe_acc)")
        q.add_argument("--formation", action="append", help="texte cherche dans l'intitule complet")
        q.add_argument("--dep", action="append", help="code departement, ex. 31")
        q.add_argument("--region", action="append")
        q.add_argument("--ville", action="append")
        q.add_argument("--etab", help="texte cherche dans le nom d'etablissement")
        q.add_argument("--select", choices=["selective", "non-selective"])
        q.add_argument("--public", action="store_true",
                       help="n'afficher que les etablissements publics")
        q.add_argument("--presentiel", action="store_true",
                       help="exclure les formations entierement a distance (distanciel)")
        q.add_argument("--min-capa", type=int)
        q.add_argument("--min-taux", type=int)
        q.add_argument("--max-taux", type=int)

    s = sub.add_parser("search", help="chercher des formations et leurs statistiques d'acces")
    geo(s)
    s.add_argument("--limit", type=int, default=40)
    s.set_defaults(fn=cmd_search)

    u = sub.add_parser("reussite", help="reussite en licence selon la mention au bac")
    g = u.add_mutually_exclusive_group(required=True)
    g.add_argument("--discipline", help='ex. "Sciences juridiques", "Psychologie"')
    g.add_argument("--regroup", help='ex. "Licence Sciences juridiques"')
    u.set_defaults(fn=cmd_reussite)

    i = sub.add_parser("insertion", help="devenir des diplomes de master par etablissement (SIES)")
    i.add_argument("--discipline", default="Droit",
                   help='discipline de master, ex. "Droit", "Economie", "Gestion", "Histoire-geographie"')
    i.add_argument("--etab", help="filtre sur le nom d'etablissement")
    i.add_argument("--annee", default="2020", help="annee d'enquete (2010 a 2020 ; defaut 2020)")
    i.add_argument("--situation", default="30", choices=["18", "30"],
                   help="mois apres le diplome (defaut 30)")
    i.add_argument("--sort", default="salaire",
                   choices=["salaire", "cadres", "insertion", "stables", "emploi"])
    i.add_argument("--limit", type=int, default=40)
    i.set_defaults(fn=cmd_insertion)

    m = sub.add_parser("masters", help="mentions de master qui font suite a une mention de licence (MESR)")
    m.add_argument("--licence", required=True, help='mention de licence, ex. "Droit", "Economie", "Histoire"')
    m.set_defaults(fn=cmd_masters)

    re_ = sub.add_parser("reussite-etab",
                         help="reussite et valeur ajoutee en licence PAR ETABLISSEMENT (note flash SIES)")
    re_.add_argument("--discipline", default="Droit",
                     help="grande discipline : Droit, Economie, Arts/lettres/langues/SHS, Sciences-sante, STAPS")
    re_.add_argument("--etab", help="filtre sur le nom d'etablissement")
    re_.add_argument("--sort", default="va", choices=["va", "reussite", "va3", "reussite3"],
                     help="va = valeur ajoutee 3-4 ans (defaut), reussite = taux 3-4 ans")
    re_.add_argument("--limit", type=int, default=60)
    re_.set_defaults(fn=cmd_reussite_etab)

    f = sub.add_parser("fiche", help="criteres d'examen des voeux d'une formation")
    f.add_argument("cod", nargs="+", help="cod_aff_form (= g_ta_cod)")
    f.add_argument("--short", action="store_true", help="grille seulement, sans les attendus")
    f.add_argument("--json", action="store_true")
    f.add_argument("--no-cache", action="store_true")
    f.set_defaults(fn=cmd_fiche)

    m = sub.add_parser("match", help="croiser un profil candidat avec les formations")
    m.add_argument("--spe", action="append", required=True, help="a donner deux fois")
    m.add_argument("--mention", help="sans | ab | b | tb | tbf (mention visee au bac)")
    m.add_argument("--bac", choices=list(BAC_PCT), default="general")
    m.add_argument("--academie", help="ton academie, ton departement (62) ou ta ville de residence : "
                                      "applique le quota de secteur sur les formations non selectives")
    geo(m)
    m.add_argument("--limit", type=int, default=15, help="formations affichees par palier")
    m.add_argument("--scan", type=int, default=1200, help="formations examinees au total")
    m.set_defaults(fn=cmd_match)

    args = p.parse_args()
    args.fn(args, load_mapping())


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:
        pass
