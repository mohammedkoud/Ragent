"""
FastAPI router — POST /api/v1/botaba9a/analyze

À intégrer dans votre application FastAPI existante :
    from router_pos import router
    app.include_router(router)

Dépendances requises dans votre app :
    - get_current_user  (your auth dependency)
    - supabase          (your Supabase client)
"""

import json
from datetime import datetime
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from vitachef import analyser_pos, rapport_hebdomadaire

router = APIRouter(prefix="/api/v1/botaba9a", tags=["BotaBa9a"])


class POSPayload(BaseModel):
    restaurant_id: str
    restaurant_name: str
    restaurant_city: str
    extraction_time: str
    service_type: str
    cuisine_type: str = "Non spécifié"
    capacity: int = 0
    covers_served: int = 0
    plats: list[dict]
    ingredients: list[dict]
    historique: list[dict]
    meteo: dict
    contexte: dict


class WeeklyPayload(BaseModel):
    restaurant_id: str
    restaurant_name: str
    semaine: str
    donnees_semaine: list[dict]


@router.post("/analyze")
async def analyze_pos(payload: POSPayload):
    donnees = {
        "extraction_time": payload.extraction_time,
        "service_type": payload.service_type,
        "restaurant_name": payload.restaurant_name,
        "restaurant_city": payload.restaurant_city,
        "cuisine_type": payload.cuisine_type,
        "capacity": payload.capacity,
        "covers_served": payload.covers_served,
        "plats_json": payload.plats,
        "ingredients_json": payload.ingredients,
        "historique_json": payload.historique,
        "meteo_description": payload.meteo.get("description", ""),
        "temperature_celsius": payload.meteo.get("temperature", 0),
        "meteo_demain": payload.meteo.get("demain_description", ""),
        "temperature_demain": payload.meteo.get("demain_temperature", 0),
        "jour_semaine": payload.contexte.get("jour_semaine", ""),
        "jour_demain": payload.contexte.get("jour_demain", ""),
        "evenements_locaux": payload.contexte.get("evenements", []),
        "heure_actuelle": payload.contexte.get("heure_actuelle", ""),
        "temps_restant_service": payload.contexte.get("temps_restant_heures", 0),
    }

    try:
        analysis = analyser_pos(donnees)
    except Exception as e:
        raise HTTPException(500, f"Erreur analyse IA : {e}")

    lots_urgents = [
        lot for lot in analysis.get("secondserve_lots", [])
        if lot.get("urgence_publication") == "MAINTENANT"
    ]

    return {
        "status": "success",
        "restaurant_id": payload.restaurant_id,
        "analysis": analysis,
        "secondserve_lots_urgents": len(lots_urgents),
        "commandes_farmarket": len(analysis.get("commandes_farmarket", [])),
        "created_at": datetime.now().isoformat(),
    }


@router.post("/rapport-hebdomadaire")
async def weekly_report(payload: WeeklyPayload):
    try:
        rapport = rapport_hebdomadaire(
            restaurant_name=payload.restaurant_name,
            semaine=payload.semaine,
            donnees_semaine=payload.donnees_semaine,
        )
    except Exception as e:
        raise HTTPException(500, f"Erreur rapport hebdomadaire : {e}")

    return {
        "status": "success",
        "restaurant_id": payload.restaurant_id,
        "rapport": rapport,
        "created_at": datetime.now().isoformat(),
    }
