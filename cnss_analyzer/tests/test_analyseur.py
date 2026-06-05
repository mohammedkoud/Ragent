import json
from datetime import date
from typing import List

import pytest

from analyzer.analyseur_cnss import AnalyseurCNSS
from models.data_models import (
    AllocationFamiliale,
    Declaration,
    NiveauAlerte,
    ProfilAssure,
    StatutAMO,
    StatutAMOData,
)


def creer_profil_test(
    jours_par_mois: int = 26,
    nb_mois: int = 12,
    salaire: float = 5000.0,
    avec_trou: bool = False,
    avec_baisse: bool = False,
    avec_allocations: bool = False,
    nb_enfants: int = 0,
    montant_alloc: float = 0.0,
    avec_amo: bool = False,
    statut_amo: StatutAMO = StatutAMO.ACTIF,
) -> ProfilAssure:
    declarations: List[Declaration] = []
    annee_debut, mois_debut = 2015, 1

    for i in range(nb_mois):
        annee = annee_debut + (mois_debut + i - 1) // 12
        mois = ((mois_debut + i - 1) % 12) + 1

        if avec_trou and i in (5, 6, 7):
            continue

        sal = salaire * 0.60 if avec_baisse and i >= nb_mois // 2 else salaire
        declarations.append(
            Declaration(
                employeur="TEST CORP",
                numero_affiliation="TC001",
                annee=annee,
                mois=mois,
                jours_declares=jours_par_mois,
                salaire_declare=sal,
            )
        )

    allocations = (
        AllocationFamiliale(
            nb_enfants_declares=nb_enfants,
            statut_versement="actif",
            montant_mensuel=montant_alloc,
        )
        if avec_allocations
        else None
    )
    amo = (
        StatutAMOData(statut=statut_amo, date_affiliation=date(2015, 1, 1), ayants_droit=0)
        if avec_amo
        else None
    )

    return ProfilAssure(
        nom_complet="Test Utilisateur",
        numero_cnss="0000001",
        cin="ZZ000001",
        date_naissance=date(1980, 1, 1),
        declarations=declarations,
        allocations=allocations,
        amo=amo,
    )


class TestRetraite:
    def test_pas_de_droit_sous_1320_jours(self):
        profil = creer_profil_test(jours_par_mois=26, nb_mois=40, salaire=5000.0)
        assert profil.total_jours_declares == 40 * 26

        bilan = AnalyseurCNSS().analyser(profil)
        assert bilan.pension_estimee_mensuelle == 0.0
        alertes_retraite = [a for a in bilan.alertes if a.categorie == "retraite"]
        assert any(a.niveau == NiveauAlerte.CRITIQUE for a in alertes_retraite)

    def test_pension_partielle_entre_1320_et_3240(self):
        profil = creer_profil_test(jours_par_mois=26, nb_mois=65, salaire=5000.0)
        assert 1320 <= profil.total_jours_declares < 3240

        bilan = AnalyseurCNSS().analyser(profil)
        alertes_retraite = [a for a in bilan.alertes if a.categorie == "retraite"]
        assert any(a.niveau == NiveauAlerte.AVERTISSEMENT for a in alertes_retraite)

    def test_pension_complete_au_dessus_3240(self):
        profil = creer_profil_test(jours_par_mois=26, nb_mois=130, salaire=5000.0)
        assert profil.total_jours_declares >= 3240

        bilan = AnalyseurCNSS().analyser(profil)
        alertes_retraite = [a for a in bilan.alertes if a.categorie == "retraite"]
        assert any(a.niveau == NiveauAlerte.INFO for a in alertes_retraite)

    def test_calcul_jours_manquants(self):
        profil = creer_profil_test(jours_par_mois=26, nb_mois=65, salaire=5000.0)
        total = profil.total_jours_declares
        bilan = AnalyseurCNSS().analyser(profil)
        assert bilan.jours_pour_retraite_complete == max(0, 3240 - total)

    def test_pension_plafonnee_a_70_pct(self):
        profil = creer_profil_test(jours_par_mois=26, nb_mois=500, salaire=5000.0)
        bilan = AnalyseurCNSS().analyser(profil)
        assert bilan.pension_estimee_mensuelle <= min(5000.0, 6000.0) * 0.70


class TestTrousDeclaration:
    def test_trou_detecte_si_superieur_seuil(self):
        profil = creer_profil_test(nb_mois=12, avec_trou=True)
        bilan = AnalyseurCNSS().analyser(profil)
        assert len(bilan.periodes_sans_declaration) > 0
        assert any(t["nb_mois"] >= 3 for t in bilan.periodes_sans_declaration)

    def test_pas_de_trou_si_continu(self):
        profil = creer_profil_test(nb_mois=12, avec_trou=False)
        bilan = AnalyseurCNSS().analyser(profil)
        assert len(bilan.periodes_sans_declaration) == 0

    def test_alerte_critique_si_trou_long(self):
        profil = creer_profil_test(nb_mois=24, avec_trou=False)
        decls = profil.declarations
        # Supprimer 8 mois consécutifs (indices 5 à 12 inclus)
        profil.declarations = [d for i, d in enumerate(decls) if not (5 <= i <= 12)]

        bilan = AnalyseurCNSS().analyser(profil)
        alertes_trou = [a for a in bilan.alertes if a.categorie == "trous_declaration"]
        assert any(a.niveau == NiveauAlerte.CRITIQUE for a in alertes_trou)


class TestBaisseSalaire:
    def test_baisse_detectee_si_superieure_seuil(self):
        # Baisse de 40% à mi-parcours
        profil = creer_profil_test(nb_mois=20, salaire=5000.0, avec_baisse=True)
        bilan = AnalyseurCNSS().analyser(profil)
        assert len(bilan.baisses_salaire_detectees) > 0

    def test_pas_de_baisse_si_salaire_stable(self):
        profil = creer_profil_test(nb_mois=12, salaire=5000.0, avec_baisse=False)
        bilan = AnalyseurCNSS().analyser(profil)
        assert len(bilan.baisses_salaire_detectees) == 0


class TestAllocations:
    def test_montant_allocations_correct_2_enfants(self):
        # 2 enfants × 300 DH = 600 DH → alerte INFO
        profil = creer_profil_test(
            nb_mois=12, avec_allocations=True, nb_enfants=2, montant_alloc=600.0
        )
        bilan = AnalyseurCNSS().analyser(profil)
        alertes_alloc = [a for a in bilan.alertes if a.categorie == "allocations_familiales"]
        assert any(a.niveau == NiveauAlerte.INFO for a in alertes_alloc)

    def test_alerte_si_ecart_montant(self):
        # 3 enfants → théorique 900 DH, mais reçoit 500 DH → avertissement
        profil = creer_profil_test(
            nb_mois=12, avec_allocations=True, nb_enfants=3, montant_alloc=500.0
        )
        bilan = AnalyseurCNSS().analyser(profil)
        alertes_alloc = [a for a in bilan.alertes if a.categorie == "allocations_familiales"]
        assert any(a.niveau == NiveauAlerte.AVERTISSEMENT for a in alertes_alloc)


class TestSerialisationJSON:
    def test_to_dict_complet(self):
        from scraper.cnss_scraper import generer_profil_demo

        profil = generer_profil_demo()
        bilan = AnalyseurCNSS().analyser(profil)
        bilan_dict = bilan.to_dict()

        serialise = json.dumps(bilan_dict, ensure_ascii=False)
        assert len(serialise) > 100
        assert "profil" in bilan_dict
        assert "bilan" in bilan_dict
        assert "alertes" in bilan_dict["bilan"]
        assert "declarations" in bilan_dict["profil"]
        assert len(bilan_dict["profil"]["declarations"]) > 0
