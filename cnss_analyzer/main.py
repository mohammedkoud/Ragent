import argparse
import asyncio
import getpass
import json
import sys

# Force UTF-8 output on Windows so that Unicode block chars and emoji render correctly
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from analyzer.analyseur_cnss import AnalyseurCNSS
from scraper.cnss_scraper import CNSSScraper, generer_profil_demo
from utils.logger import exporter_bilan_json, get_logger

logger = get_logger(__name__)

ICONES = {"critique": "🔴", "avertissement": "🟡", "info": "🟢"}


def afficher_bilan_console(bilan_dict: dict) -> None:
    profil = bilan_dict["profil"]
    bilan = bilan_dict["bilan"]

    print("\n" + "=" * 62)
    print(f"  BILAN CNSS — {profil['nom_complet']}")
    print(f"  N° CNSS : {profil['numero_cnss']}  |  CIN : {profil['cin']}")
    print("=" * 62)

    # --- RETRAITE ---
    total = profil["total_jours_declares"]
    palier = 3240
    pct = min(100, int(100 * total / palier))
    barres = int(pct * 32 / 100)
    barre = "█" * barres + "░" * (32 - barres)
    pension = bilan["pension_estimee_mensuelle"]
    jours_manq = bilan["jours_pour_retraite_complete"]

    print("\n  [ RETRAITE ]")
    print(f"  Jours cotisés     : {total:,} / {palier:,}")
    print(f"  [{barre}] {pct}%")
    print(f"  Années cotisées   : {profil['nb_annees_cotisees']:.1f} ans")
    print(f"  Jours manquants   : {jours_manq:,}")
    print(f"  Pension estimée   : {pension:,.0f} MAD/mois")
    print(f"  Salaire référence : {bilan['salaire_moyen_reference']:,.0f} MAD")
    print(f"  Employeurs        : {', '.join(profil['employeurs_distincts'])}")

    # --- AMO & PRESTATIONS ---
    print("\n  [ AMO & PRESTATIONS ]")
    amo = profil.get("amo")
    if amo:
        print(f"  Statut AMO        : {amo['statut'].upper()}")
        print(f"  Ayants droit      : {amo['ayants_droit']}")
        if amo.get("date_affiliation"):
            print(f"  Affilié depuis    : {amo['date_affiliation']}")
    else:
        print("  AMO               : données non disponibles")

    alloc = profil.get("allocations")
    if alloc:
        print(f"  Allocations fam.  : {alloc['montant_mensuel']:.0f} DH/mois")
        print(f"  Enfants déclarés  : {alloc['nb_enfants_declares']}")

    # --- TROUS ---
    trous = bilan.get("periodes_sans_declaration", [])
    print(f"\n  [ TROUS DE DÉCLARATION ({len(trous)} détecté(s)) ]")
    if trous:
        for t in trous:
            print(f"    • {t['debut']} → {t['fin']}  ({t['nb_mois']} mois)")
    else:
        print("    Aucun trou détecté.")

    # --- BAISSES SALAIRE ---
    baisses = bilan.get("baisses_salaire_detectees", [])
    print(f"\n  [ BAISSES DE SALAIRE ({len(baisses)} détectée(s)) ]")
    if baisses:
        for b in baisses:
            print(
                f"    • {b['periode']} : {b['salaire_avant']:,.0f} → "
                f"{b['salaire_apres']:,.0f} MAD  ({b['variation_pct']:+.1f}%)"
            )
    else:
        print("    Aucune baisse significative détectée.")

    # --- ALERTES ---
    alertes = bilan.get("alertes", [])
    print(f"\n  [ ALERTES ({len(alertes)}) ]")
    for a in alertes:
        icone = ICONES.get(a["niveau"], "⚪")
        print(f"  {icone} [{a['categorie'].upper()}] {a['titre']}")
        print(f"     → {a['action_recommandee']}")

    print("\n" + "=" * 62 + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Analyseur CNSS — Bilan des droits sociaux",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Exemples :\n"
            "  python main.py --demo\n"
            "  python main.py --demo --export\n"
            "  python main.py --demo --json-only\n"
            "  python main.py --no-headless\n"
        ),
    )
    parser.add_argument("--demo", action="store_true", help="Utiliser le profil de démonstration")
    parser.add_argument("--no-headless", action="store_true", help="Navigateur visible")
    parser.add_argument("--export", action="store_true", help="Exporter le bilan en JSON")
    parser.add_argument("--json-only", action="store_true", help="Afficher uniquement le JSON brut")
    args = parser.parse_args()

    if args.demo:
        logger.info("Génération du profil de démonstration...")
        profil = generer_profil_demo()
    else:
        print("Connexion au portail CNSS (www.caisse.ma)")
        matricule = input("Numéro matricule : ").strip()
        mot_de_passe = getpass.getpass("Mot de passe    : ")
        headless = not args.no_headless

        async def _extraire():
            async with CNSSScraper(headless=headless) as scraper:
                return await scraper.extraire_profil(matricule, mot_de_passe)

        profil = asyncio.run(_extraire())

    bilan = AnalyseurCNSS().analyser(profil)
    bilan_dict = bilan.to_dict()

    if args.json_only:
        print(json.dumps(bilan_dict, ensure_ascii=False, indent=2))
        return

    afficher_bilan_console(bilan_dict)

    if args.export:
        chemin = exporter_bilan_json(bilan_dict)
        print(f"  Bilan exporté : {chemin}\n")


if __name__ == "__main__":
    main()
