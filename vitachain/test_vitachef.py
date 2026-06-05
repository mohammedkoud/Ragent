"""
Test VitaChef — analyse POS avec les données de démonstration.

Lancement :
    $env:ANTHROPIC_API_KEY="sk-ant-..."
    python test_vitachef.py

Sans clé API (affiche uniquement le prompt construit) :
    python test_vitachef.py --dry-run
"""

import sys
import json
import argparse

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from prompts import EXEMPLE_DONNEES, USER_PROMPT_TEMPLATE, SYSTEM_PROMPT


def afficher_rapport(rapport: dict) -> None:
    r = rapport.get("resume_executif", {})
    urgence = r.get("niveau_urgence", "?")
    score = r.get("score_anti_gaspillage", 0)

    couleur = {"CRITIQUE": "🔴", "ELEVE": "🟠", "MODERE": "🟡", "NORMAL": "🟢"}.get(urgence, "⚪")

    print(f"\n{'=' * 60}")
    print(f"  RAPPORT VITACHEF — {rapport.get('restaurant', '?')}")
    print(f"  Service : {rapport.get('service', '?')}   |   {rapport.get('analyse_timestamp', '?')[:16]}")
    print(f"{'=' * 60}")

    print(f"\n  {couleur} Urgence : {urgence}   |   Score anti-gaspillage : {score}/100")
    print(f"  {r.get('message_principal', '')}")
    print(f"  Valeur à risque : {r.get('valeur_totale_a_risque_dh', 0):.0f} DH  |  Déjà perdue : {r.get('valeur_deja_perdue_dh', 0):.0f} DH")

    print(f"\n  [ PLATS ({len(rapport.get('analyse_plats', []))}) ]")
    for p in rapport.get("analyse_plats", []):
        icone = {"CRITIQUE": "🔴", "MOYEN": "🟡", "FAIBLE": "🟢"}.get(p["risque"], "⚪")
        print(f"  {icone} {p['nom']:<28} {p['quantite_restante']} restantes  →  {p['action_recommandee']}")
        print(f"     {p['message_chef']}")

    lots = rapport.get("secondserve_lots", [])
    print(f"\n  [ SECONDSERVE — {len(lots)} lot(s) ]")
    for lot in lots:
        urg = "⚡" if lot.get("urgence_publication") == "MAINTENANT" else "  "
        print(f"  {urg} {lot['titre_annonce']}  —  {lot['prix_lot_dh']} DH  (-{lot['reduction_pct']}%)")
        print(f"     Pickup {lot['heure_pickup_debut']}–{lot['heure_pickup_fin']}  |  {lot['message_accroche']}")

    cmds = rapport.get("commandes_farmarket", [])
    print(f"\n  [ FARMARKET — {len(cmds)} commande(s) ]")
    for cmd in cmds:
        prio = {"URGENTE": "⚡", "NORMALE": "•", "BASSE": " "}.get(cmd["priorite"], "•")
        print(f"  {prio} {cmd['ingredient']:<28} {cmd['quantite_a_commander']} {cmd['unite']}  ({cmd['cout_estime_dh']:.0f} DH)  —  {cmd['livraison_recommandee']}")

    kpis = rapport.get("kpis_service", {})
    print(f"\n  [ KPIs SERVICE ]")
    print(f"  Gaspillage actuel : {kpis.get('taux_gaspillage_actuel_pct', 0):.1f}%  (objectif : {kpis.get('taux_gaspillage_objectif_pct', 10)}%)")
    print(f"  CO₂ évité : {kpis.get('co2_evite_kg', 0):.2f} kg")

    print(f"\n  {rapport.get('message_fin_service', '')}")
    print(f"  Chef demain : {rapport.get('conseil_chef_demain', '')}")
    print(f"\n{'=' * 60}\n")


def dry_run(donnees: dict) -> None:
    from prompts import USER_PROMPT_TEMPLATE, SYSTEM_PROMPT
    user_prompt = USER_PROMPT_TEMPLATE.format(
        extraction_time=donnees["extraction_time"],
        service_type=donnees["service_type"],
        restaurant_name=donnees["restaurant_name"],
        restaurant_city=donnees["restaurant_city"],
        cuisine_type=donnees["cuisine_type"],
        capacity=donnees["capacity"],
        covers_served=donnees["covers_served"],
        plats_json=json.dumps(donnees["plats_json"], ensure_ascii=False, indent=2),
        ingredients_json=json.dumps(donnees["ingredients_json"], ensure_ascii=False, indent=2),
        historique_json=json.dumps(donnees["historique_json"], ensure_ascii=False, indent=2),
        meteo_description=donnees["meteo_description"],
        temperature_celsius=donnees["temperature_celsius"],
        meteo_demain=donnees["meteo_demain"],
        temperature_demain=donnees["temperature_demain"],
        jour_semaine=donnees["jour_semaine"],
        jour_demain=donnees["jour_demain"],
        evenements_locaux=str(donnees["evenements_locaux"]),
        heure_actuelle=donnees["heure_actuelle"],
        temps_restant_service=donnees["temps_restant_service"],
    )
    print("=== SYSTEM PROMPT ===")
    print(SYSTEM_PROMPT)
    print("\n=== USER PROMPT (tronqué à 2000 chars) ===")
    print(user_prompt[:2000], "..." if len(user_prompt) > 2000 else "")
    chars = len(SYSTEM_PROMPT) + len(user_prompt)
    print(f"\nTotal prompt : ~{chars:,} caractères (~{chars // 4:,} tokens estimés)")
    print("Pas d'appel API — mode dry-run.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Test VitaChef Claude API")
    parser.add_argument("--dry-run", action="store_true", help="Afficher le prompt sans appeler l'API")
    parser.add_argument("--json", action="store_true", help="Sortie JSON brute")
    args = parser.parse_args()

    if args.dry_run:
        dry_run(EXEMPLE_DONNEES)
        return

    print("Appel VitaChef (OpenRouter — fallback automatique sur modèles gratuits)...")
    from vitachef import analyser_pos
    rapport = analyser_pos(EXEMPLE_DONNEES)

    if args.json:
        print(json.dumps(rapport, ensure_ascii=False, indent=2))
    else:
        afficher_rapport(rapport)


if __name__ == "__main__":
    main()
