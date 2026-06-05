BASE_URL = "https://www.caisse.ma"

SELECTORS = {
    "login": {
        "matricule": "#matricule, input[name='matricule'], input[type='text']:first-of-type",
        "mot_de_passe": "#password, input[name='password'], input[type='password']",
        "submit": "button[type='submit'], input[type='submit'], .btn-login",
        "erreur": ".error-message, .alert-danger, #error-msg",
    },
    "declarations": {
        "tableau": "table.declarations, #tableau-declarations, .table-declarations",
        "ligne": "tr.declaration-row, tbody tr",
        "pagination": ".pagination a.next, .next-page, button.next",
        "section": "#declarations, a[href*='declaration'], .menu-declarations",
    },
    "allocations": {
        "section": "#allocations, a[href*='allocation'], .menu-allocations",
        "nb_enfants": ".nb-enfants, #nombre-enfants",
        "montant": ".montant-allocation, #montant-af",
        "statut": ".statut-allocation, #statut-af",
    },
    "amo": {
        "section": "#amo, a[href*='amo'], .menu-amo",
        "statut": ".statut-amo, #statut-amo",
        "date_affiliation": ".date-affiliation-amo, #date-affil-amo",
        "ayants_droit": ".ayants-droit, #ayants-droit-count",
    },
}

TIMEOUTS = {
    "page_load": 30_000,
    "element_wait": 15_000,
}

CNSS_RULES = {
    "retraite": {
        "palier_minimal": 3240,
        "palier_partiel": 1320,
        "taux_pension_base": 0.50,
        "taux_par_annee_sup": 0.01,
        "plafond_cotisable": 6000,
        "annees_reference": 8,
    },
    "allocations_familiales": {
        "montant_enfants_1_3": 300,
        "montant_enfants_4_6": 36,
    },
    "amo": {
        "nb_jours_min_ouverture": 54,
    },
    "indemnite_perte_emploi": {
        "nb_jours_min": 780,
        "periode_reference_mois": 36,
        "taux": 0.70,
        "duree_mois": 6,
    },
    "alertes": {
        "baisse_salaire_seuil": 0.15,
        "trou_declaration_mois": 3,
    },
}

BROWSER_CONFIG = {
    "headless": True,
    "slow_mo": 100,
    "user_agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "locale": "fr-MA",
    "extra_http_headers": {
        "Accept-Language": "fr-MA,fr;q=0.9,en;q=0.8",
    },
}
