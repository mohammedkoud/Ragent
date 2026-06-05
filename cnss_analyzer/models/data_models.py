from dataclasses import dataclass, field
from datetime import date, datetime
from enum import Enum
from typing import List, Optional


class StatutAMO(Enum):
    ACTIF = "actif"
    INACTIF = "inactif"
    SUSPENDU = "suspendu"
    INCONNU = "inconnu"


class NiveauAlerte(Enum):
    CRITIQUE = "critique"
    AVERTISSEMENT = "avertissement"
    INFO = "info"


@dataclass
class Declaration:
    employeur: str
    numero_affiliation: str
    annee: int
    mois: int
    jours_declares: int
    salaire_declare: float
    est_estimee: bool = False

    @property
    def periode_label(self) -> str:
        return f"{self.mois:02d}/{self.annee}"

    @property
    def salaire_journalier(self) -> float:
        if self.jours_declares == 0:
            return 0.0
        return self.salaire_declare / self.jours_declares


@dataclass
class AllocationFamiliale:
    nb_enfants_declares: int
    statut_versement: str
    montant_mensuel: float


@dataclass
class StatutAMOData:
    statut: StatutAMO
    date_affiliation: Optional[date]
    ayants_droit: int = 0


@dataclass
class ProfilAssure:
    nom_complet: str
    numero_cnss: str
    cin: str
    date_naissance: date
    declarations: List[Declaration] = field(default_factory=list)
    allocations: Optional[AllocationFamiliale] = None
    amo: Optional[StatutAMOData] = None
    date_extraction: datetime = field(default_factory=datetime.now)
    extraction_complete: bool = True

    @property
    def total_jours_declares(self) -> int:
        return sum(d.jours_declares for d in self.declarations)

    @property
    def nb_annees_cotisees(self) -> float:
        return self.total_jours_declares / 365.0

    @property
    def employeurs_distincts(self) -> List[str]:
        seen: set = set()
        result = []
        for d in self.declarations:
            if d.employeur not in seen:
                seen.add(d.employeur)
                result.append(d.employeur)
        return result


@dataclass
class Alerte:
    niveau: NiveauAlerte
    categorie: str
    titre: str
    description: str
    action_recommandee: str
    valeur_actuelle: Optional[float] = None
    valeur_cible: Optional[float] = None

    def to_dict(self) -> dict:
        return {
            "niveau": self.niveau.value,
            "categorie": self.categorie,
            "titre": self.titre,
            "description": self.description,
            "action_recommandee": self.action_recommandee,
            "valeur_actuelle": self.valeur_actuelle,
            "valeur_cible": self.valeur_cible,
        }


@dataclass
class BilanCNSS:
    profil: ProfilAssure
    jours_pour_retraite_complete: int
    pension_estimee_mensuelle: float
    alertes: List[Alerte] = field(default_factory=list)
    salaire_moyen_reference: float = 0.0
    periodes_sans_declaration: List[dict] = field(default_factory=list)
    baisses_salaire_detectees: List[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        p = self.profil
        return {
            "profil": {
                "nom_complet": p.nom_complet,
                "numero_cnss": p.numero_cnss,
                "cin": p.cin,
                "date_naissance": p.date_naissance.isoformat(),
                "total_jours_declares": p.total_jours_declares,
                "nb_annees_cotisees": round(p.nb_annees_cotisees, 2),
                "employeurs_distincts": p.employeurs_distincts,
                "declarations": [
                    {
                        "employeur": d.employeur,
                        "annee": d.annee,
                        "mois": d.mois,
                        "periode_label": d.periode_label,
                        "jours_declares": d.jours_declares,
                        "salaire_declare": d.salaire_declare,
                        "est_estimee": d.est_estimee,
                    }
                    for d in p.declarations
                ],
                "allocations": (
                    {
                        "nb_enfants_declares": p.allocations.nb_enfants_declares,
                        "statut_versement": p.allocations.statut_versement,
                        "montant_mensuel": p.allocations.montant_mensuel,
                    }
                    if p.allocations
                    else None
                ),
                "amo": (
                    {
                        "statut": p.amo.statut.value,
                        "date_affiliation": (
                            p.amo.date_affiliation.isoformat()
                            if p.amo.date_affiliation
                            else None
                        ),
                        "ayants_droit": p.amo.ayants_droit,
                    }
                    if p.amo
                    else None
                ),
                "date_extraction": p.date_extraction.isoformat(),
                "extraction_complete": p.extraction_complete,
            },
            "bilan": {
                "jours_pour_retraite_complete": self.jours_pour_retraite_complete,
                "pension_estimee_mensuelle": round(self.pension_estimee_mensuelle, 2),
                "salaire_moyen_reference": round(self.salaire_moyen_reference, 2),
                "periodes_sans_declaration": self.periodes_sans_declaration,
                "baisses_salaire_detectees": self.baisses_salaire_detectees,
                "alertes": [a.to_dict() for a in self.alertes],
            },
        }
