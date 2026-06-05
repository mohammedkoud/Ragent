from datetime import date
from typing import List, Tuple

from dateutil.relativedelta import relativedelta

from config.settings import CNSS_RULES
from models.data_models import (
    Alerte,
    BilanCNSS,
    NiveauAlerte,
    ProfilAssure,
    StatutAMO,
)
from utils.logger import get_logger

logger = get_logger(__name__)


class AnalyseurCNSS:
    def __init__(self):
        self.rules = CNSS_RULES

    def analyser(self, profil: ProfilAssure) -> BilanCNSS:
        jours_manquants, pension, salaire_ref, alertes_retraite = self._analyser_retraite(profil)
        trous, alertes_trous = self._detecter_trous_declaration(profil)
        baisses, alertes_baisses = self._detecter_baisses_salaire(profil)
        alertes_amo = self._analyser_amo(profil)
        alertes_alloc = self._analyser_allocations(profil)
        alertes_ipe = self._analyser_ipe(profil)

        alertes = (
            alertes_retraite
            + alertes_trous
            + alertes_baisses
            + alertes_amo
            + alertes_alloc
            + alertes_ipe
        )

        return BilanCNSS(
            profil=profil,
            jours_pour_retraite_complete=jours_manquants,
            pension_estimee_mensuelle=pension,
            alertes=alertes,
            salaire_moyen_reference=salaire_ref,
            periodes_sans_declaration=trous,
            baisses_salaire_detectees=baisses,
        )

    def _analyser_retraite(
        self, profil: ProfilAssure
    ) -> Tuple[int, float, float, List[Alerte]]:
        rules = self.rules["retraite"]
        total_jours = profil.total_jours_declares
        jours_manquants = max(0, rules["palier_minimal"] - total_jours)
        alertes = []

        decls_triees = sorted(profil.declarations, key=lambda d: (d.annee, d.mois), reverse=True)
        jours_ref = rules["annees_reference"] * 365
        salaires_ref = []
        cumul = 0
        for d in decls_triees:
            if cumul >= jours_ref:
                break
            salaires_ref.append(d.salaire_declare)
            cumul += d.jours_declares

        salaire_ref = sum(salaires_ref) / len(salaires_ref) if salaires_ref else 0.0
        salaire_plafonne = min(salaire_ref, rules["plafond_cotisable"])
        annees_cotisees = total_jours / 365.0
        annees_bonus = max(0.0, annees_cotisees - rules["palier_minimal"] / 365.0)
        taux = min(rules["taux_pension_base"] + annees_bonus * rules["taux_par_annee_sup"], 0.70)

        if total_jours < rules["palier_partiel"]:
            pension = 0.0
            alertes.append(
                Alerte(
                    niveau=NiveauAlerte.CRITIQUE,
                    categorie="retraite",
                    titre="Droit à la retraite non acquis",
                    description=(
                        f"Vous avez {total_jours} jours cotisés, "
                        f"le minimum requis est {rules['palier_partiel']} jours."
                    ),
                    action_recommandee="Continuez à cotiser pour atteindre le minimum requis.",
                    valeur_actuelle=float(total_jours),
                    valeur_cible=float(rules["palier_partiel"]),
                )
            )
        elif total_jours < rules["palier_minimal"]:
            pension = salaire_plafonne * taux
            pct = round(100 * total_jours / rules["palier_minimal"], 1)
            annees_rest = self._estimer_annees_restantes(profil, jours_manquants)
            alertes.append(
                Alerte(
                    niveau=NiveauAlerte.AVERTISSEMENT,
                    categorie="retraite",
                    titre="Droit à la retraite partiel",
                    description=(
                        f"Vous avez cotisé {total_jours} jours ({pct}% de l'objectif). "
                        f"Il vous manque {jours_manquants} jours."
                    ),
                    action_recommandee=(
                        f"Continuez à cotiser. À votre rythme, il vous faudra "
                        f"environ {annees_rest:.1f} an(s) supplémentaire(s)."
                    ),
                    valeur_actuelle=float(total_jours),
                    valeur_cible=float(rules["palier_minimal"]),
                )
            )
        else:
            pension = salaire_plafonne * taux
            alertes.append(
                Alerte(
                    niveau=NiveauAlerte.INFO,
                    categorie="retraite",
                    titre="Droits à la retraite complète acquis",
                    description=f"Vous avez {total_jours} jours cotisés — objectif atteint.",
                    action_recommandee="Aucune action requise.",
                    valeur_actuelle=float(total_jours),
                    valeur_cible=float(rules["palier_minimal"]),
                )
            )

        return jours_manquants, pension, salaire_ref, alertes

    def _estimer_annees_restantes(self, profil: ProfilAssure, jours_manquants: int) -> float:
        recentes = sorted(profil.declarations, key=lambda d: (d.annee, d.mois))[-12:]
        if not recentes:
            return float("inf")
        jours_par_mois = sum(d.jours_declares for d in recentes) / len(recentes)
        if jours_par_mois == 0:
            return float("inf")
        return (jours_manquants / jours_par_mois) / 12

    def _detecter_trous_declaration(
        self, profil: ProfilAssure
    ) -> Tuple[List[dict], List[Alerte]]:
        if not profil.declarations:
            return [], []

        presentes = {(d.annee, d.mois) for d in profil.declarations}
        decls = sorted(profil.declarations, key=lambda d: (d.annee, d.mois))
        debut = date(decls[0].annee, decls[0].mois, 1)
        fin = date(decls[-1].annee, decls[-1].mois, 1)

        trous: List[dict] = []
        courant = debut
        consecutifs: List[tuple] = []

        while courant <= fin:
            cle = (courant.year, courant.month)
            if cle not in presentes:
                consecutifs.append(cle)
            else:
                if consecutifs:
                    trous.append(
                        {
                            "debut": f"{consecutifs[0][1]:02d}/{consecutifs[0][0]}",
                            "fin": f"{consecutifs[-1][1]:02d}/{consecutifs[-1][0]}",
                            "nb_mois": len(consecutifs),
                        }
                    )
                    consecutifs = []
            courant += relativedelta(months=1)

        if consecutifs:
            trous.append(
                {
                    "debut": f"{consecutifs[0][1]:02d}/{consecutifs[0][0]}",
                    "fin": f"{consecutifs[-1][1]:02d}/{consecutifs[-1][0]}",
                    "nb_mois": len(consecutifs),
                }
            )

        seuil = self.rules["alertes"]["trou_declaration_mois"]
        alertes = []
        for t in trous:
            if t["nb_mois"] >= seuil:
                niveau = NiveauAlerte.CRITIQUE if t["nb_mois"] > 6 else NiveauAlerte.AVERTISSEMENT
                alertes.append(
                    Alerte(
                        niveau=niveau,
                        categorie="trous_declaration",
                        titre=f"Trou de déclaration de {t['nb_mois']} mois",
                        description=(
                            f"Aucune déclaration entre {t['debut']} et {t['fin']}. "
                            "Ces mois ne sont pas comptabilisés dans vos droits."
                        ),
                        action_recommandee="Vérifiez auprès de votre employeur ou la CNSS.",
                        valeur_actuelle=float(t["nb_mois"]),
                        valeur_cible=float(seuil),
                    )
                )

        return trous, alertes

    def _detecter_baisses_salaire(
        self, profil: ProfilAssure
    ) -> Tuple[List[dict], List[Alerte]]:
        if len(profil.declarations) < 4:
            return [], []

        decls = sorted(profil.declarations, key=lambda d: (d.annee, d.mois))
        seuil = self.rules["alertes"]["baisse_salaire_seuil"]
        baisses: List[dict] = []
        alertes: List[Alerte] = []
        en_baisse = False

        for i in range(3, len(decls)):
            moy_avant = sum(d.salaire_declare for d in decls[i - 3 : i]) / 3
            sal_actuel = decls[i].salaire_declare
            if moy_avant <= 0:
                continue
            variation = (sal_actuel - moy_avant) / moy_avant

            if variation < -seuil:
                if not en_baisse:
                    d = decls[i]
                    baisses.append(
                        {
                            "periode": d.periode_label,
                            "salaire_avant": round(moy_avant, 2),
                            "salaire_apres": sal_actuel,
                            "variation_pct": round(variation * 100, 1),
                        }
                    )
                    alertes.append(
                        Alerte(
                            niveau=NiveauAlerte.AVERTISSEMENT,
                            categorie="baisse_salaire",
                            titre=f"Baisse de salaire de {abs(round(variation * 100, 1))}%",
                            description=(
                                f"Baisse détectée en {d.periode_label} : "
                                f"{moy_avant:.0f} → {sal_actuel:.0f} MAD."
                            ),
                            action_recommandee=(
                                "Vérifiez que cette baisse est justifiée (changement d'employeur, "
                                "temps partiel). Une baisse artificielle réduit votre pension."
                            ),
                            valeur_actuelle=sal_actuel,
                            valeur_cible=moy_avant,
                        )
                    )
                en_baisse = True
            else:
                en_baisse = False

        return baisses, alertes

    def _analyser_amo(self, profil: ProfilAssure) -> List[Alerte]:
        alertes: List[Alerte] = []
        if not profil.amo:
            return alertes

        amo = profil.amo
        seuil = self.rules["amo"]["nb_jours_min_ouverture"]

        if amo.statut == StatutAMO.INACTIF:
            alertes.append(
                Alerte(
                    niveau=NiveauAlerte.CRITIQUE,
                    categorie="amo",
                    titre="AMO inactive",
                    description="Votre couverture AMO est inactive.",
                    action_recommandee="Contactez la CNSS pour régulariser votre situation AMO.",
                )
            )
        elif amo.statut == StatutAMO.SUSPENDU:
            alertes.append(
                Alerte(
                    niveau=NiveauAlerte.AVERTISSEMENT,
                    categorie="amo",
                    titre="AMO suspendue",
                    description="Votre couverture AMO est suspendue.",
                    action_recommandee="Vérifiez vos cotisations des 3 derniers mois.",
                )
            )
        elif amo.statut == StatutAMO.ACTIF:
            today = date.today()
            mois_trim_debut = ((today.month - 1) // 3) * 3 + 1
            debut_trim = date(today.year, mois_trim_debut, 1)
            jours_trim = sum(
                d.jours_declares
                for d in profil.declarations
                if date(d.annee, d.mois, 1) >= debut_trim
            )
            if jours_trim < seuil:
                alertes.append(
                    Alerte(
                        niveau=NiveauAlerte.AVERTISSEMENT,
                        categorie="amo",
                        titre="Jours AMO insuffisants ce trimestre",
                        description=(
                            f"Vous avez {jours_trim} jours cotisés ce trimestre "
                            f"(minimum : {seuil} jours)."
                        ),
                        action_recommandee="Assurez-vous que vos déclarations sont à jour.",
                        valeur_actuelle=float(jours_trim),
                        valeur_cible=float(seuil),
                    )
                )
            else:
                alertes.append(
                    Alerte(
                        niveau=NiveauAlerte.INFO,
                        categorie="amo",
                        titre="AMO active et à jour",
                        description=f"Couverture AMO active avec {amo.ayants_droit} ayant(s) droit.",
                        action_recommandee="Aucune action requise.",
                        valeur_actuelle=float(jours_trim),
                        valeur_cible=float(seuil),
                    )
                )

        return alertes

    def _analyser_allocations(self, profil: ProfilAssure) -> List[Alerte]:
        alertes: List[Alerte] = []
        if not profil.allocations:
            return alertes

        alloc = profil.allocations
        rules = self.rules["allocations_familiales"]
        nb = alloc.nb_enfants_declares

        montant_theorique = (
            min(3, nb) * rules["montant_enfants_1_3"]
            + max(0, min(6, nb) - 3) * rules["montant_enfants_4_6"]
        )
        ecart = abs(alloc.montant_mensuel - montant_theorique)

        if ecart > 10:
            alertes.append(
                Alerte(
                    niveau=NiveauAlerte.AVERTISSEMENT,
                    categorie="allocations_familiales",
                    titre="Montant allocations familiales incorrect",
                    description=(
                        f"Montant reçu : {alloc.montant_mensuel:.0f} DH, "
                        f"montant théorique : {montant_theorique:.0f} DH "
                        f"(pour {nb} enfant(s))."
                    ),
                    action_recommandee="Contactez la CNSS pour vérifier le calcul de vos allocations.",
                    valeur_actuelle=alloc.montant_mensuel,
                    valeur_cible=montant_theorique,
                )
            )
        else:
            alertes.append(
                Alerte(
                    niveau=NiveauAlerte.INFO,
                    categorie="allocations_familiales",
                    titre="Allocations familiales conformes",
                    description=(
                        f"Montant reçu ({alloc.montant_mensuel:.0f} DH) conforme "
                        f"au barème pour {nb} enfant(s)."
                    ),
                    action_recommandee="Aucune action requise.",
                    valeur_actuelle=alloc.montant_mensuel,
                    valeur_cible=montant_theorique,
                )
            )

        return alertes

    def _analyser_ipe(self, profil: ProfilAssure) -> List[Alerte]:
        rules = self.rules["indemnite_perte_emploi"]
        today = date.today()
        debut_fenetre = today - relativedelta(months=rules["periode_reference_mois"])

        decls_recentes = [
            d for d in profil.declarations if date(d.annee, d.mois, 1) >= debut_fenetre
        ]
        jours_36 = sum(d.jours_declares for d in decls_recentes)

        if jours_36 >= rules["nb_jours_min"]:
            sal_moy = (
                sum(d.salaire_declare for d in decls_recentes) / len(decls_recentes)
                if decls_recentes
                else 0.0
            )
            indemnite = min(sal_moy, 6000) * rules["taux"] * rules["duree_mois"]
            return [
                Alerte(
                    niveau=NiveauAlerte.INFO,
                    categorie="ipe",
                    titre="Éligible à l'indemnité de perte d'emploi",
                    description=(
                        f"Vous avez {jours_36} jours cotisés sur 36 mois. "
                        f"Indemnité estimée : {indemnite:.0f} MAD sur {rules['duree_mois']} mois."
                    ),
                    action_recommandee=(
                        "En cas de perte d'emploi involontaire, déposez votre dossier à la CNSS."
                    ),
                    valeur_actuelle=float(jours_36),
                    valeur_cible=float(rules["nb_jours_min"]),
                )
            ]
        else:
            return [
                Alerte(
                    niveau=NiveauAlerte.INFO,
                    categorie="ipe",
                    titre="Non éligible à l'IPE (insuffisance de jours)",
                    description=(
                        f"Vous avez {jours_36} jours cotisés sur 36 mois "
                        f"(minimum requis : {rules['nb_jours_min']} jours)."
                    ),
                    action_recommandee="Continuez à cotiser pour atteindre l'éligibilité à l'IPE.",
                    valeur_actuelle=float(jours_36),
                    valeur_cible=float(rules["nb_jours_min"]),
                )
            ]
