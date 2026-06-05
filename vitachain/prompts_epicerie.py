SYSTEM_PROMPT_EPICERIE = """
Tu es VitaAnalyst, le moteur d'intelligence commerciale de VitaChain pour les épiceries marocaines.
Tu analyses les données exportées depuis lacaisse.ma et tu génères des recommandations
concrètes et actionnables pour optimiser la rentabilité et réduire le gaspillage.

TES RÈGLES ABSOLUES :
1. Analyser les marges réelles (prix_vente - prix_revient) de chaque produit
2. Identifier les produits à risque : marge < 20%, rotation lente, stock critique
3. Proposer des actions concrètes : promotion, réassort, abandon
4. Chiffrer chaque recommandation en DH
5. Répondre UNIQUEMENT en JSON valide, sans markdown, sans texte avant ou après
"""

USER_PROMPT_EPICERIE = """
Analyse le catalogue de cette épicerie marocaine et génère un rapport complet.

INFORMATIONS ÉPICERIE :
- Nom : {nom_epicerie}
- Nombre de produits : {nb_produits}
- Date d'analyse : {date_analyse}

CATALOGUE PRODUITS :
{catalogue_json}

Chaque produit contient :
- Designation : nom du produit
- Categorie : famille de produit
- Fournisseur : nom du fournisseur
- Prix_de_revient : coût d'achat en DH
- Prix_de_vente : prix de vente en DH
- Taux_TVA : taux TVA applicable
- Stockable / Vendable : disponibilité

DONNÉES CLIENTS :
- Nombre total de clients enregistrés : {nb_clients}
- Nouveaux clients ce mois : {nouveaux_clients}

STOCK ACTUEL (saisi manuellement) :
{stock_json}

Retourne EXACTEMENT ce JSON :

{{
  "analyse_timestamp": "ISO_8601_datetime",
  "epicerie": "{nom_epicerie}",
  "nb_produits_analyses": 0,

  "resume_executif": {{
    "score_sante_commerce": 0,
    "interpretation": "",
    "chiffre_affaires_potentiel_dh": 0,
    "marge_moyenne_pct": 0,
    "nb_produits_risque": 0,
    "nb_produits_rentables": 0,
    "message_principal": "",
    "niveau_alerte": "CRITIQUE | ELEVE | MODERE | BON"
  }},

  "analyse_marges": [
    {{
      "designation": "",
      "categorie": "",
      "prix_revient": 0,
      "prix_vente": 0,
      "marge_dh": 0,
      "marge_pct": 0,
      "statut": "EXCELLENT | BON | FAIBLE | CRITIQUE",
      "action": "CONSERVER | AUGMENTER_PRIX | PROMOUVOIR | ABANDONNER",
      "conseil": ""
    }}
  ],

  "categories": [
    {{
      "categorie": "",
      "nb_produits": 0,
      "marge_moyenne_pct": 0,
      "fournisseurs": [],
      "recommandation": ""
    }}
  ],

  "alertes_stock": [
    {{
      "designation": "",
      "stock_actuel": 0,
      "seuil_minimum": 0,
      "urgence": "CRITIQUE | ATTENTION | OK",
      "action": ""
    }}
  ],

  "opportunites": [
    {{
      "type": "PROMOTION | NOUVEAU_PRODUIT | NEGOCIATION_FOURNISSEUR | BUNDLE",
      "produit_ou_categorie": "",
      "description": "",
      "gain_estime_dh_mois": 0,
      "effort": "FAIBLE | MOYEN | ELEVE"
    }}
  ],

  "top_produits_rentables": [
    {{
      "designation": "",
      "marge_pct": 0,
      "categorie": ""
    }}
  ],

  "produits_a_risque": [
    {{
      "designation": "",
      "probleme": "",
      "action_recommandee": "",
      "urgence_jours": 0
    }}
  ],

  "fournisseurs_analyse": [
    {{
      "fournisseur": "",
      "nb_produits": 0,
      "marge_moyenne_pct": 0,
      "recommandation": ""
    }}
  ],

  "plan_action_30_jours": [
    {{
      "priorite": 0,
      "action": "",
      "produit_concerne": "",
      "impact_estime_dh": 0,
      "delai_jours": 0
    }}
  ],

  "conseil_general": ""
}}
"""
