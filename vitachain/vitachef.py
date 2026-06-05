"""
VitaChef — moteur d'analyse via OpenRouter (modèles gratuits).

Usage:
    $env:OPENROUTER_API_KEY="sk-or-v1-..."
    from vitachef import analyser_pos, rapport_hebdomadaire, analyser_equipement
"""

import json
import os
from openai import OpenAI

from prompts import (
    SYSTEM_PROMPT,
    USER_PROMPT_TEMPLATE,
    SYSTEM_PROMPT_HEBDOMADAIRE,
    USER_PROMPT_HEBDOMADAIRE,
    SYSTEM_PROMPT_EQUIPEMENT,
    USER_PROMPT_EQUIPEMENT,
)

MAX_TOKENS = 8192

# Modèles gratuits testés dans l'ordre — le premier disponible est utilisé
FREE_MODELS = [
    "nvidia/nemotron-3-ultra-550b-a55b:free",       # 550B params, 1M ctx
    "nousresearch/hermes-3-llama-3.1-405b:free",    # 405B, excellent en JSON
    "nvidia/nemotron-3-super-120b-a12b:free",        # 120B, 1M ctx
    "moonshotai/kimi-k2.6:free",                     # 262K ctx
    "meta-llama/llama-3.3-70b-instruct:free",        # fallback connu
]


def _get_client() -> OpenAI:
    api_key = os.environ.get("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError(
            "OPENROUTER_API_KEY manquante.\n"
            "1. Crée un compte gratuit sur https://openrouter.ai\n"
            "2. Génère une clé sur https://openrouter.ai/keys\n"
            "3. Dans PowerShell : $env:OPENROUTER_API_KEY='sk-or-v1-...'"
        )
    return OpenAI(
        api_key=api_key,
        base_url="https://openrouter.ai/api/v1",
    )


def _call(client: OpenAI, system: str, user: str) -> str:
    import time
    from openai import RateLimitError

    last_error = None
    for model in FREE_MODELS:
        try:
            print(f"  → Essai modèle : {model}")
            response = client.chat.completions.create(
                model=model,
                max_tokens=MAX_TOKENS,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            )
            return response.choices[0].message.content.strip()
        except RateLimitError as e:
            print(f"  ✗ Rate limit sur {model}, modèle suivant...")
            last_error = e
        except Exception as e:
            print(f"  ✗ Erreur sur {model} : {e}, modèle suivant...")
            last_error = e

    raise RuntimeError(f"Tous les modèles gratuits sont indisponibles. Dernière erreur : {last_error}")


def _parse_json(text: str) -> dict:
    if text.startswith("```"):
        text = text.split("```", 2)[1]
        if text.startswith("json"):
            text = text[4:]
        text = text.rsplit("```", 1)[0].strip()
    return json.loads(text)


def analyser_pos(donnees: dict) -> dict:
    """Analyse les données POS et retourne le rapport anti-gaspillage JSON."""
    client = _get_client()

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

    raw = _call(client, SYSTEM_PROMPT, user_prompt)
    return _parse_json(raw)


def rapport_hebdomadaire(restaurant_name: str, semaine: str, donnees_semaine: list) -> dict:
    """Rapport hebdomadaire anti-gaspillage (chaque lundi matin)."""
    client = _get_client()

    user_prompt = USER_PROMPT_HEBDOMADAIRE.format(
        restaurant_name=restaurant_name,
        semaine=semaine,
        donnees_semaine_json=json.dumps(donnees_semaine, ensure_ascii=False, indent=2),
    )

    raw = _call(client, SYSTEM_PROMPT_HEBDOMADAIRE, user_prompt)
    return _parse_json(raw)


def analyser_equipement(
    equipement_nom: str,
    equipement_type: str,
    restaurant_name: str,
    capteurs: list,
    heure: str,
) -> dict:
    """Détecte les anomalies capteurs IoT d'un équipement."""
    client = _get_client()

    user_prompt = USER_PROMPT_EQUIPEMENT.format(
        equipement_nom=equipement_nom,
        equipement_type=equipement_type,
        restaurant_name=restaurant_name,
        heure=heure,
        capteurs_json=json.dumps(capteurs, ensure_ascii=False, indent=2),
    )

    raw = _call(client, SYSTEM_PROMPT_EQUIPEMENT, user_prompt)
    return _parse_json(raw)
