"""
VitaChain — Saisie de service en temps réel.

Lance ce script au restaurant pour entrer les vraies données
et obtenir les recommandations anti-gaspillage.

    python caisse.py
"""

import sys
import json
import os
from datetime import datetime

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


# ─────────────────────────────────────────────
# CONFIGURATION DU RESTAURANT (à modifier une fois)
# ─────────────────────────────────────────────
RESTAURANT = {
    "nom": "Restaurant Le Jardin",
    "ville": "Casablanca",
    "cuisine": "Marocaine traditionnelle",
    "capacite": 80,
}

# Liste des plats habituels (ajouter/retirer selon le menu)
MENU_DEFAUT = [
    {"nom": "Tajine Poulet Citron",   "prix_vente": 65,  "cout_ingredient": 22, "duree_conservation_heures": 6},
    {"nom": "Pastilla au Pigeon",     "prix_vente": 95,  "cout_ingredient": 38, "duree_conservation_heures": 5},
    {"nom": "Couscous Royal",         "prix_vente": 85,  "cout_ingredient": 30, "duree_conservation_heures": 5},
    {"nom": "Briwat Fromage & Miel",  "prix_vente": 18,  "cout_ingredient": 5,  "duree_conservation_heures": 8},
    {"nom": "Harira Maison",          "prix_vente": 22,  "cout_ingredient": 6,  "duree_conservation_heures": 6},
]

# Ingrédients à surveiller
INGREDIENTS_DEFAUT = [
    {"nom": "Agneau (épaule)",              "unite": "kg",  "seuil_alerte": 5.0,  "stock_max": 20,  "cout_unitaire": 85,  "fournisseur_farmarket": True},
    {"nom": "Tomates fraîches",             "unite": "kg",  "seuil_alerte": 4.0,  "stock_max": 15,  "cout_unitaire": 8,   "fournisseur_farmarket": True},
    {"nom": "Poulet fermier",               "unite": "kg",  "seuil_alerte": 4.0,  "stock_max": 20,  "cout_unitaire": 42,  "fournisseur_farmarket": True},
    {"nom": "Épices ras el hanout",         "unite": "kg",  "seuil_alerte": 1.0,  "stock_max": 5,   "cout_unitaire": 120, "fournisseur_farmarket": False},
]


def saisir_int(msg: str, defaut: int = None) -> int:
    while True:
        saisie = input(f"  {msg}" + (f" [{defaut}] : " if defaut is not None else " : ")).strip()
        if saisie == "" and defaut is not None:
            return defaut
        try:
            return int(saisie)
        except ValueError:
            print("    ⚠  Entrer un nombre entier.")


def saisir_float(msg: str, defaut: float = None) -> float:
    while True:
        saisie = input(f"  {msg}" + (f" [{defaut}] : " if defaut is not None else " : ")).strip()
        if saisie == "" and defaut is not None:
            return defaut
        try:
            return float(saisie)
        except ValueError:
            print("    ⚠  Entrer un nombre (ex: 3.5).")


def saisir_service() -> dict:
    now = datetime.now()
    heure = now.strftime("%H:%M")
    heure_iso = now.isoformat()

    print("\n" + "═" * 55)
    print("  VITACHAIN — SAISIE SERVICE")
    print("  " + RESTAURANT["nom"] + "  |  " + heure)
    print("═" * 55)

    # Service
    print("\n  Type de service :")
    print("  1. Déjeuner  2. Dîner  3. Brunch")
    choix = input("  Choix [2] : ").strip() or "2"
    service = {"1": "Déjeuner", "2": "Dîner", "3": "Brunch"}.get(choix, "Dîner")

    couverts = saisir_int("Couverts servis ce service", 0)
    temps_restant = saisir_float("Temps restant avant fermeture (heures)", 2.0)

    # Météo rapide
    print("\n  Météo actuelle :")
    meteo = input("  Description [Ensoleillé] : ").strip() or "Ensoleillé"
    temp = saisir_int("Température °C", 22)

    # Événements locaux
    evt = input("  Événements locaux (optionnel, ex: Match Raja) : ").strip()
    evenements = [evt] if evt else []

    # ─── Plats ───
    print("\n" + "─" * 55)
    print("  SAISIE DES PLATS")
    print("─" * 55)
    print("  (Appuyer sur Entrée pour passer un plat)")

    plats = []
    for plat in MENU_DEFAUT:
        print(f"\n  [ {plat['nom']} ]")
        prep = saisir_int("Portions préparées ce service", 0)
        if prep == 0:
            print("  → Plat ignoré (0 portions préparées)")
            continue
        vendu = saisir_int(f"Portions vendues (max {prep})", 0)
        vendu = min(vendu, prep)
        heure_prep = input(f"  Heure de préparation [17:00] : ").strip() or "17:00"

        try:
            h_prep = int(heure_prep.split(":")[0])
            h_now = int(heure.split(":")[0])
            heures_ecoulees = round(h_now - h_prep + (int(heure.split(":")[1]) - int(heure_prep.split(":")[1])) / 60, 2)
        except Exception:
            heures_ecoulees = 2.0

        plats.append({
            **plat,
            "categorie": "Plat",
            "quantite_preparee": prep,
            "quantite_vendue": vendu,
            "quantite_restante": prep - vendu,
            "heure_preparation": heure_prep,
            "heures_depuis_preparation": max(0, heures_ecoulees),
        })

    if not plats:
        print("\n  ⚠  Aucun plat saisi — utilisation des données de démonstration.")
        from prompts import EXEMPLE_DONNEES
        plats = EXEMPLE_DONNEES["plats_json"]

    # ─── Ingrédients ───
    print("\n" + "─" * 55)
    print("  STOCK INGRÉDIENTS")
    print("─" * 55)

    ingredients = []
    for ing in INGREDIENTS_DEFAUT:
        stock = saisir_float(f"{ing['nom']} ({ing['unite']}) — stock actuel", ing["seuil_alerte"] + 1)
        ingredients.append({**ing, "stock_actuel": stock})

    # ─── Historique ───
    historique = _charger_historique()

    # ─── Assemblage ───
    donnees = {
        "extraction_time": heure_iso,
        "service_type": service,
        "restaurant_name": RESTAURANT["nom"],
        "restaurant_city": RESTAURANT["ville"],
        "cuisine_type": RESTAURANT["cuisine"],
        "capacity": RESTAURANT["capacite"],
        "covers_served": couverts,
        "heure_actuelle": heure,
        "temps_restant_service": temps_restant,
        "jour_semaine": now.strftime("%A"),
        "jour_demain": "",
        "meteo_description": meteo,
        "temperature_celsius": temp,
        "meteo_demain": "",
        "temperature_demain": temp,
        "evenements_locaux": evenements,
        "plats_json": plats,
        "ingredients_json": ingredients,
        "historique_json": historique,
    }

    return donnees


def _charger_historique() -> list:
    """Charge l'historique depuis les rapports sauvegardés."""
    path = "output/historique.json"
    if not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)[-30:]
    except Exception:
        return []


def _sauvegarder_historique(rapport: dict, donnees: dict) -> None:
    os.makedirs("output", exist_ok=True)
    historique = _charger_historique()

    kpis = rapport.get("kpis_service", {})
    entree = {
        "date": datetime.now().strftime("%Y-%m-%d"),
        "jour_semaine": donnees["jour_semaine"],
        "couverts": donnees["covers_served"],
        "ca_total": rapport.get("resume_executif", {}).get("ca_service_actuel_dh", 0),
        "taux_gaspillage_pct": kpis.get("taux_gaspillage_actuel_pct", 0),
        "plats_les_plus_vendus": [
            p["nom"] for p in sorted(
                donnees["plats_json"],
                key=lambda x: x.get("quantite_vendue", 0), reverse=True
            )[:3]
        ],
        "plats_les_moins_vendus": [
            p["nom"] for p in sorted(
                donnees["plats_json"],
                key=lambda x: x.get("quantite_vendue", 0)
            )[:2]
        ],
    }
    historique.append(entree)

    with open("output/historique.json", "w", encoding="utf-8") as f:
        json.dump(historique, f, ensure_ascii=False, indent=2)


def generer_html(rapport: dict, fichier: str) -> None:
    """Génère un rapport HTML lisible sur tablette/téléphone."""
    os.makedirs("output", exist_ok=True)

    r = rapport.get("resume_executif", {})
    urgence = r.get("niveau_urgence", "NORMAL")
    score = r.get("score_anti_gaspillage", 0)
    couleur_urgence = {"CRITIQUE": "#e74c3c", "ELEVE": "#e67e22", "MODERE": "#f39c12", "NORMAL": "#27ae60"}.get(urgence, "#7f8c8d")

    plats_html = ""
    for p in rapport.get("analyse_plats", []):
        couleur = {"CRITIQUE": "#e74c3c", "MOYEN": "#f39c12", "FAIBLE": "#27ae60"}.get(p.get("risque", ""), "#7f8c8d")
        plats_html += f"""
        <tr>
          <td><strong>{p['nom']}</strong></td>
          <td><span style="background:{couleur};color:white;padding:2px 8px;border-radius:4px">{p['risque']}</span></td>
          <td>{p.get('quantite_restante', 0)} portions</td>
          <td>{p.get('action_recommandee', '')}</td>
          <td style="font-size:0.85em;color:#555">{p.get('message_chef', '')}</td>
        </tr>"""

    alertes_html = ""
    for a in rapport.get("alertes", []):
        couleur = {"URGENT": "#e74c3c", "ATTENTION": "#f39c12", "INFO": "#3498db"}.get(a.get("niveau", ""), "#7f8c8d")
        alertes_html += f"""
        <div style="border-left:4px solid {couleur};padding:10px;margin:8px 0;background:#fafafa">
          <strong>[{a.get('niveau','')}] {a.get('plat_ou_ingredient','')}</strong><br>
          {a.get('message','')}<br>
          <em style="color:{couleur}">→ {a.get('action_immediate','')}</em>
        </div>"""

    lots_html = ""
    for lot in rapport.get("secondserve_lots", []):
        urg_bg = "#e74c3c" if lot.get("urgence_publication") == "MAINTENANT" else "#e67e22"
        lots_html += f"""
        <div style="border:2px solid {urg_bg};border-radius:8px;padding:14px;margin:10px 0">
          <span style="background:{urg_bg};color:white;padding:2px 8px;border-radius:4px;font-size:0.8em">
            {lot.get('urgence_publication','')}
          </span>
          <h3 style="margin:8px 0">{lot.get('titre_annonce','')}</h3>
          <p>{lot.get('description','')} — <strong>{lot.get('prix_lot_dh',0)} DH</strong> (-{lot.get('reduction_pct',0)}%)</p>
          <p style="color:#555">Pickup : {lot.get('heure_pickup_debut','')}–{lot.get('heure_pickup_fin','')}</p>
          <p><em>"{lot.get('message_accroche','')}"</em></p>
        </div>"""

    farmarket_html = ""
    for cmd in rapport.get("commandes_farmarket", []):
        farmarket_html += f"""
        <tr>
          <td>{cmd.get('ingredient','')}</td>
          <td>{cmd.get('stock_actuel',0)} {cmd.get('unite','')}</td>
          <td><strong>{cmd.get('quantite_a_commander',0)} {cmd.get('unite','')}</strong></td>
          <td>{cmd.get('cout_estime_dh',0):.0f} DH</td>
          <td>{cmd.get('livraison_recommandee','')}</td>
        </tr>"""

    kpis = rapport.get("kpis_service", {})
    html = f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>VitaChain — Rapport {rapport.get('service','')} | {rapport.get('restaurant','')}</title>
<style>
  * {{ box-sizing:border-box; margin:0; padding:0 }}
  body {{ font-family:sans-serif; background:#f0f2f5; color:#222; padding:16px }}
  h1 {{ font-size:1.3em; margin-bottom:4px }}
  h2 {{ font-size:1.1em; margin:20px 0 10px; border-bottom:2px solid #ddd; padding-bottom:4px }}
  table {{ width:100%; border-collapse:collapse; background:white; border-radius:8px; overflow:hidden }}
  th {{ background:#2c3e50; color:white; padding:10px; text-align:left; font-size:0.9em }}
  td {{ padding:10px; border-bottom:1px solid #eee; font-size:0.9em; vertical-align:top }}
  .card {{ background:white; border-radius:8px; padding:16px; margin-bottom:16px; box-shadow:0 1px 4px rgba(0,0,0,.1) }}
  .score {{ font-size:3em; font-weight:bold; color:{couleur_urgence} }}
  .kpi {{ display:inline-block; text-align:center; margin:8px 12px }}
  .kpi-val {{ font-size:1.6em; font-weight:bold }}
  .kpi-lbl {{ font-size:0.75em; color:#888 }}
</style>
</head>
<body>

<div class="card">
  <h1>VitaChain — {rapport.get('restaurant','')}</h1>
  <p style="color:#888">{rapport.get('service','')} · {rapport.get('analyse_timestamp','')[:16]}</p>
  <div style="margin-top:12px">
    <span class="score">{score}/100</span>
    <span style="background:{couleur_urgence};color:white;padding:4px 12px;border-radius:20px;margin-left:12px;font-size:0.9em">
      {urgence}
    </span>
  </div>
  <p style="margin-top:10px;font-size:1.05em">{r.get('message_principal','')}</p>
  <div style="margin-top:12px">
    <div class="kpi"><div class="kpi-val" style="color:#e74c3c">{r.get('valeur_totale_a_risque_dh',0):.0f} DH</div><div class="kpi-lbl">À risque</div></div>
    <div class="kpi"><div class="kpi-val">{kpis.get('taux_gaspillage_actuel_pct',0):.1f}%</div><div class="kpi-lbl">Gaspillage</div></div>
    <div class="kpi"><div class="kpi-val" style="color:#27ae60">{kpis.get('co2_evite_kg',0):.2f} kg</div><div class="kpi-lbl">CO₂ évité</div></div>
  </div>
</div>

<h2>Analyse des plats</h2>
<div class="card" style="padding:0;overflow:auto">
<table>
  <tr><th>Plat</th><th>Risque</th><th>Restant</th><th>Action</th><th>Conseil chef</th></tr>
  {plats_html}
</table>
</div>

<h2>Alertes</h2>
<div class="card">{alertes_html or '<p style="color:#888">Aucune alerte.</p>'}</div>

<h2>Lots SecondServe à publier</h2>
<div class="card">{lots_html or '<p style="color:#888">Aucun lot suggéré.</p>'}</div>

<h2>Commandes FarMarket</h2>
<div class="card" style="padding:0;overflow:auto">
<table>
  <tr><th>Ingrédient</th><th>Stock actuel</th><th>À commander</th><th>Coût</th><th>Livraison</th></tr>
  {farmarket_html or '<tr><td colspan="5" style="color:#888;padding:12px">Aucune commande nécessaire.</td></tr>'}
</table>
</div>

<div class="card">
  <h2 style="border:none;margin:0 0 8px">Conseil chef — demain</h2>
  <p>{rapport.get('conseil_chef_demain','')}</p>
</div>

</body>
</html>"""

    with open(fichier, "w", encoding="utf-8") as f:
        f.write(html)


def main() -> None:
    donnees = saisir_service()

    print("\n  Analyse en cours (IA)...")
    from vitachef import analyser_pos
    rapport = analyser_pos(donnees)

    # Affichage console
    from test_vitachef import afficher_rapport
    afficher_rapport(rapport)

    # Rapport HTML
    ts = datetime.now().strftime("%Y%m%d_%H%M")
    html_path = f"output/rapport_{ts}.html"
    generer_html(rapport, html_path)
    print(f"  Rapport HTML : {os.path.abspath(html_path)}")

    # Historique
    _sauvegarder_historique(rapport, donnees)

    # Ouvrir dans le navigateur automatiquement
    import webbrowser
    webbrowser.open(f"file:///{os.path.abspath(html_path).replace(chr(92), '/')}")


if __name__ == "__main__":
    main()
