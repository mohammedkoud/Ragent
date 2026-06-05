"""
VitaChain — Import automatique depuis un export CSV de caisse.ma
(ou tout autre logiciel de caisse qui exporte en CSV/Excel)

Utilisation :
    python import_csv.py ventes_du_jour.csv
    python import_csv.py ventes_du_jour.csv --service diner
    python import_csv.py --demo   # crée un CSV exemple pour tester
"""

import sys
import csv
import json
import os
import argparse
from datetime import datetime

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

# ─────────────────────────────────────────────────────────────
# MAPPING DES COLONNES CSV → format VitaChain
# Adapter selon ce que caisse.ma exporte exactement.
# Pour voir les colonnes de ton CSV : python import_csv.py ton_fichier.csv --colonnes
# ─────────────────────────────────────────────────────────────
COLONNES = {
    "nom_plat":          ["Article", "Produit", "Plat", "Désignation", "nom"],
    "quantite_vendue":   ["Quantité", "Qté", "Vendu", "quantite_vendue", "Qty"],
    "prix_vente":        ["Prix unitaire", "PU", "Prix TTC", "prix_vente", "Price"],
    "categorie":         ["Catégorie", "Famille", "categorie", "Category"],
    "heure_vente":       ["Heure", "Time", "heure_vente", "Heure vente"],
}

# Plats dont on connaît le coût de revient (à compléter avec ton menu)
COUTS_INGREDIENTS = {
    "Tajine Poulet Citron": 22,
    "Pastilla au Pigeon":   38,
    "Couscous Royal":       30,
    "Briwat Fromage & Miel": 5,
    "Harira Maison":         6,
}

# Durée de conservation par catégorie (heures)
CONSERVATION = {
    "Plat":    6,
    "Entrée":  4,
    "Dessert": 8,
    "Boisson": 24,
}


def _trouver_colonne(headers: list, aliases: list) -> str | None:
    """Trouve le nom exact d'une colonne parmi ses variantes possibles."""
    headers_lower = [h.strip().lower() for h in headers]
    for alias in aliases:
        if alias.strip().lower() in headers_lower:
            return headers[headers_lower.index(alias.strip().lower())]
    return None


def lire_csv(chemin: str) -> list[dict]:
    """Lit le CSV et retourne les lignes brutes."""
    encodings = ["utf-8-sig", "utf-8", "cp1252", "latin-1"]
    separators = [",", ";", "\t"]

    for enc in encodings:
        for sep in separators:
            try:
                with open(chemin, encoding=enc, newline="") as f:
                    reader = csv.DictReader(f, delimiter=sep)
                    lignes = list(reader)
                    if len(lignes) > 0 and len(lignes[0]) > 1:
                        print(f"  CSV lu : {len(lignes)} lignes (encodage={enc}, séparateur='{sep}')")
                        return lignes
            except Exception:
                continue
    raise ValueError(f"Impossible de lire le fichier : {chemin}")


def afficher_colonnes(chemin: str) -> None:
    """Affiche les colonnes disponibles pour aider au mapping."""
    lignes = lire_csv(chemin)
    if not lignes:
        print("Fichier vide.")
        return
    headers = list(lignes[0].keys())
    print(f"\nColonnes disponibles dans {os.path.basename(chemin)} :")
    for i, h in enumerate(headers):
        exemple = lignes[0].get(h, "")[:40]
        print(f"  {i+1:2}. {h:<30} ex: {exemple}")

    print("\nPremières lignes :")
    for ligne in lignes[:3]:
        print(" ", dict(ligne))


def csv_vers_plats(lignes: list[dict]) -> list[dict]:
    """Transforme les lignes CSV en format plats VitaChain."""
    if not lignes:
        return []

    headers = list(lignes[0].keys())

    col_nom   = _trouver_colonne(headers, COLONNES["nom_plat"])
    col_qte   = _trouver_colonne(headers, COLONNES["quantite_vendue"])
    col_prix  = _trouver_colonne(headers, COLONNES["prix_vente"])
    col_cat   = _trouver_colonne(headers, COLONNES["categorie"])
    col_heure = _trouver_colonne(headers, COLONNES["heure_vente"])

    if not col_nom:
        print(f"⚠  Colonne 'nom du plat' introuvable. Colonnes disponibles : {headers}")
        print("   → Lance : python import_csv.py ton_fichier.csv --colonnes")
        print("   → Puis ajoute le bon nom dans COLONNES['nom_plat'] dans import_csv.py")
        return []

    # Agréger par nom de plat
    aggregat = {}
    for ligne in lignes:
        nom = ligne.get(col_nom, "").strip()
        if not nom:
            continue

        try:
            qte = float(str(ligne.get(col_qte, "1")).replace(",", ".")) if col_qte else 1
        except ValueError:
            qte = 1

        try:
            prix = float(str(ligne.get(col_prix, "0")).replace(",", ".").replace(" DH", "").replace(" MAD", "")) if col_prix else 0
        except ValueError:
            prix = 0

        categorie = ligne.get(col_cat, "Plat").strip() if col_cat else "Plat"
        heure_vente = ligne.get(col_heure, "").strip() if col_heure else ""

        if nom not in aggregat:
            aggregat[nom] = {
                "nom": nom,
                "categorie": categorie,
                "prix_vente": prix,
                "quantite_vendue": 0,
                "premiere_vente": heure_vente,
            }
        aggregat[nom]["quantite_vendue"] += qte

    # Construire les plats avec les champs manquants
    now = datetime.now()
    plats = []
    for nom, data in aggregat.items():
        vendu = int(data["quantite_vendue"])
        cout = COUTS_INGREDIENTS.get(nom, round(data["prix_vente"] * 0.35))
        cat = data["categorie"]
        duree = CONSERVATION.get(cat, 6)

        # On ne connaît pas les quantités préparées → on demande
        print(f"\n  [ {nom} ]  vendu : {vendu}  |  prix : {data['prix_vente']} DH")
        prep_input = input(f"    Portions préparées aujourd'hui (laisser vide = vendu+20%) : ").strip()
        if prep_input:
            prep = int(prep_input)
        else:
            prep = max(vendu, int(vendu * 1.2))

        heure_prep = input(f"    Heure de préparation [17:00] : ").strip() or "17:00"
        try:
            h_prep = int(heure_prep.split(":")[0])
            h_now = now.hour + now.minute / 60
            heures_ecoulees = round(h_now - h_prep, 2)
        except Exception:
            heures_ecoulees = 3.0

        plats.append({
            "nom": nom,
            "categorie": cat,
            "prix_vente": data["prix_vente"],
            "cout_ingredient": cout,
            "quantite_preparee": prep,
            "quantite_vendue": vendu,
            "quantite_restante": max(0, prep - vendu),
            "heure_preparation": heure_prep,
            "duree_conservation_heures": duree,
            "heures_depuis_preparation": max(0, heures_ecoulees),
        })

    return plats


def creer_csv_demo() -> str:
    """Crée un fichier CSV exemple au format caisse.ma."""
    chemin = "output/demo_export_caisse.csv"
    os.makedirs("output", exist_ok=True)

    lignes = [
        ["Article", "Catégorie", "Quantité", "Prix unitaire", "Total TTC", "Heure"],
        ["Tajine Poulet Citron", "Plat", "33", "65.00", "2145.00", "19:30"],
        ["Pastilla au Pigeon",   "Entrée", "8", "95.00", "760.00",  "19:15"],
        ["Couscous Royal",       "Plat",  "28", "85.00", "2380.00", "20:00"],
        ["Briwat Fromage & Miel","Dessert","55", "18.00", "990.00",  "21:00"],
        ["Harira Maison",        "Entrée","47", "22.00", "1034.00", "19:00"],
    ]

    with open(chemin, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerows(lignes)

    print(f"  CSV de démonstration créé : {os.path.abspath(chemin)}")
    return chemin


def main() -> None:
    parser = argparse.ArgumentParser(description="Import CSV caisse.ma → VitaChain")
    parser.add_argument("fichier", nargs="?", help="Fichier CSV exporté depuis caisse.ma")
    parser.add_argument("--service", default="Dîner", help="Type de service (Déjeuner/Dîner)")
    parser.add_argument("--colonnes", action="store_true", help="Afficher les colonnes du CSV sans analyser")
    parser.add_argument("--demo", action="store_true", help="Créer un CSV exemple et lancer l'analyse")
    args = parser.parse_args()

    if args.demo:
        args.fichier = creer_csv_demo()

    if not args.fichier:
        print("Usage : python import_csv.py FICHIER.csv")
        print("        python import_csv.py --demo")
        return

    if args.colonnes:
        afficher_colonnes(args.fichier)
        return

    print(f"\n  Lecture du fichier : {args.fichier}")
    lignes = lire_csv(args.fichier)

    print("\n  Correspondance des colonnes en cours...")
    plats = csv_vers_plats(lignes)

    if not plats:
        print("  Aucun plat extrait. Lance --colonnes pour voir les colonnes disponibles.")
        return

    print(f"\n  {len(plats)} plat(s) importé(s) depuis la caisse.")

    # Compléter les données manquantes avec saisie rapide
    from caisse import RESTAURANT, INGREDIENTS_DEFAUT, _charger_historique, _sauvegarder_historique, generer_html
    now = datetime.now()

    couverts = int(input("\n  Couverts servis ce service : ") or "0")
    temps_restant = float(input("  Temps restant avant fermeture (heures) : ") or "1.5")

    ingredients = []
    print("\n  Stock ingrédients rapide :")
    for ing in INGREDIENTS_DEFAUT:
        stock = float(input(f"  {ing['nom']} ({ing['unite']}) — stock actuel [{ing['seuil_alerte']+1}] : ").strip() or str(ing["seuil_alerte"] + 1))
        ingredients.append({**ing, "stock_actuel": stock})

    donnees = {
        "extraction_time": now.isoformat(),
        "service_type": args.service,
        "restaurant_name": RESTAURANT["nom"],
        "restaurant_city": RESTAURANT["ville"],
        "cuisine_type": RESTAURANT["cuisine"],
        "capacity": RESTAURANT["capacite"],
        "covers_served": couverts,
        "heure_actuelle": now.strftime("%H:%M"),
        "temps_restant_service": temps_restant,
        "jour_semaine": now.strftime("%A"),
        "jour_demain": "",
        "meteo_description": "Non renseigné",
        "temperature_celsius": 22,
        "meteo_demain": "",
        "temperature_demain": 22,
        "evenements_locaux": [],
        "plats_json": plats,
        "ingredients_json": ingredients,
        "historique_json": _charger_historique(),
    }

    print("\n  Analyse IA en cours...")
    from vitachef import analyser_pos
    rapport = analyser_pos(donnees)

    from test_vitachef import afficher_rapport
    afficher_rapport(rapport)

    ts = now.strftime("%Y%m%d_%H%M")
    html_path = f"output/rapport_{ts}.html"
    generer_html(rapport, html_path)
    print(f"  Rapport HTML : {os.path.abspath(html_path)}")
    _sauvegarder_historique(rapport, donnees)

    import webbrowser
    webbrowser.open(f"file:///{os.path.abspath(html_path).replace(chr(92), '/')}")


if __name__ == "__main__":
    main()
