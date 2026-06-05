# cnss_analyzer

Analyseur Python des droits sociaux CNSS (Maroc) — retraite, AMO, allocations familiales, IPE.

## Arborescence

```
cnss_analyzer/
├── main.py                        # Point d'entrée CLI
├── requirements.txt
├── README.md
├── config/
│   ├── __init__.py
│   └── settings.py                # URLs, sélecteurs, règles métier, config navigateur
├── models/
│   ├── __init__.py
│   └── data_models.py             # Dataclasses : Declaration, ProfilAssure, BilanCNSS…
├── scraper/
│   ├── __init__.py
│   └── cnss_scraper.py            # Playwright async + generer_profil_demo()
├── analyzer/
│   ├── __init__.py
│   └── analyseur_cnss.py          # 6 règles métier → BilanCNSS
├── utils/
│   ├── __init__.py
│   ├── captcha_handler.py         # Résolution CAPTCHA (2captcha / manuel)
│   └── logger.py                  # Logger + export JSON
├── tests/
│   ├── __init__.py
│   └── test_analyseur.py          # 13 tests pytest
└── output/                        # Bilans JSON exportés
```

## Installation

```bash
# 1. Créer et activer un environnement virtuel
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux / macOS
source .venv/bin/activate

# 2. Installer les dépendances
pip install -r requirements.txt

# 3. Installer le navigateur Chromium (pour le scraping)
playwright install chromium
```

## Lancement

```bash
# Mode démonstration (aucune connexion requise)
python main.py --demo

# Démonstration + export JSON dans output/
python main.py --demo --export

# Démonstration + affichage JSON brut (pipeline)
python main.py --demo --json-only

# Mode réel (connexion au portail CNSS)
python main.py

# Mode réel avec navigateur visible
python main.py --no-headless
```

## Règles métier

| # | Règle | Seuil / Paramètre |
|---|-------|-------------------|
| 1 | **Retraite complète** | 3 240 jours cotisés |
| 2 | **Retraite partielle** | 1 320 jours minimum |
| 3 | **Trou de déclaration** | Alerte si ≥ 3 mois consécutifs, CRITIQUE si > 6 mois |
| 4 | **Baisse de salaire** | Alerte si variation < −15% (fenêtre glissante 3 mois) |
| 5 | **AMO** | 54 jours minimum par trimestre pour maintien de la couverture |
| 6 | **IPE** | 780 jours cotisés sur les 36 derniers mois → indemnité = min(salaire, 6 000) × 70% × 6 mois |

### Barème allocations familiales

| Rang enfants | Montant mensuel |
|---|---|
| 1er au 3e | 300 DH / enfant |
| 4e au 6e | 36 DH / enfant |

## Sécurité des données

- Les identifiants (matricule / mot de passe) sont passés **uniquement en mémoire** et supprimés immédiatement après soumission (`del matricule, del mot_de_passe`).
- Le contexte Playwright (`context.close()`) est détruit dans le bloc `__aexit__`, garantissant qu'aucune session ni cookie n'est conservé.
- Aucun identifiant n'est écrit dans les logs.
- Toutes les données restent **100% en mémoire** ; aucune base de données, aucun fichier de cache.

## Gestion des erreurs communes

| Erreur | Cause probable | Solution |
|--------|---------------|----------|
| `ConnectionError` | Portail CNSS inaccessible ou réseau instable | Vérifiez votre connexion ; réessayez plus tard |
| `PermissionError` | Identifiants invalides ou compte bloqué | Vérifiez vos identifiants sur le portail web |
| Captcha non résolu | CAPTCHA détecté, clé 2captcha absente | Définissez `TWO_CAPTCHA_API_KEY` ou utilisez `--no-headless` pour résoudre manuellement |
| `RuntimeError: DOM changé` | Le portail a mis à jour son HTML | Mettez à jour les sélecteurs dans `config/settings.py` → `SELECTORS` |

## Variables d'environnement optionnelles

| Variable | Utilité |
|----------|---------|
| `TWO_CAPTCHA_API_KEY` | Clé API 2captcha pour la résolution automatique de CAPTCHA |

## Lancer les tests

```bash
pytest tests/test_analyseur.py -v
```

Tous les tests sont **sans dépendances externes** (pas de navigateur, pas de réseau).
