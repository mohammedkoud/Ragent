import asyncio
import random
import re
from datetime import date, datetime
from typing import List, Optional

from bs4 import BeautifulSoup

from config.settings import BASE_URL, BROWSER_CONFIG, SELECTORS, TIMEOUTS
from models.data_models import (
    AllocationFamiliale,
    Declaration,
    ProfilAssure,
    StatutAMO,
    StatutAMOData,
)
from utils.captcha_handler import CaptchaHandler
from utils.logger import get_logger

logger = get_logger(__name__)


class CNSSScraper:
    def __init__(self, headless: bool = True):
        self._headless = headless
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None

    async def __aenter__(self):
        await self._init_browser()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self._context:
            await self._context.close()
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()

    async def _init_browser(self):
        from playwright.async_api import async_playwright

        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(
            headless=self._headless,
            slow_mo=BROWSER_CONFIG["slow_mo"],
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-dev-shm-usage",
            ],
        )
        self._context = await self._browser.new_context(
            user_agent=BROWSER_CONFIG["user_agent"],
            locale=BROWSER_CONFIG["locale"],
            extra_http_headers=BROWSER_CONFIG["extra_http_headers"],
        )
        await self._context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )
        self._page = await self._context.new_page()

    async def _detecter_captcha(self) -> bool:
        content = await self._page.content()
        return any(
            ind in content.lower()
            for ind in ["g-recaptcha", "grecaptcha", "recaptcha", "hcaptcha", "challenge"]
        )

    async def _authentifier(self, matricule: str, mot_de_passe: str) -> bool:
        try:
            await self._page.goto(
                f"{BASE_URL}/login",
                timeout=TIMEOUTS["page_load"],
                wait_until="networkidle",
            )
        except Exception:
            await self._page.goto(BASE_URL, timeout=TIMEOUTS["page_load"])

        if await self._detecter_captcha():
            await CaptchaHandler().resoudre(self._page)

        sel = SELECTORS["login"]
        try:
            await self._page.wait_for_selector(sel["matricule"], timeout=TIMEOUTS["element_wait"])
            await self._page.click(sel["matricule"])
            await asyncio.sleep(0.3)
            await self._page.keyboard.type(matricule, delay=80)

            await self._page.click(sel["mot_de_passe"])
            await asyncio.sleep(0.2)
            await self._page.keyboard.type(mot_de_passe, delay=80)

            del matricule, mot_de_passe

            await self._page.click(sel["submit"])
            await self._page.wait_for_load_state("networkidle", timeout=TIMEOUTS["page_load"])

        except Exception as e:
            del matricule, mot_de_passe
            raise RuntimeError(f"Échec authentification : {e}") from e

        error_visible = False
        try:
            await self._page.wait_for_selector(sel["erreur"], timeout=3000)
            error_visible = True
        except Exception:
            pass

        if error_visible:
            raise PermissionError("Identifiants invalides ou accès refusé.")

        current_url = self._page.url
        return "login" not in current_url and "error" not in current_url

    async def _extraire_declarations(self) -> List[Declaration]:
        declarations = []
        try:
            await self._page.click(
                SELECTORS["declarations"]["section"], timeout=TIMEOUTS["element_wait"]
            )
            await self._page.wait_for_load_state("networkidle")
        except Exception:
            logger.warning("Navigation vers la section déclarations échouée.")

        for _ in range(50):
            soup = BeautifulSoup(await self._page.content(), "lxml")
            nouvelles = self._parser_tableau_declarations(soup) or self._parser_declarations_div(soup)
            if not nouvelles:
                break
            declarations.extend(nouvelles)

            try:
                next_btn = await self._page.query_selector(SELECTORS["declarations"]["pagination"])
                if not next_btn:
                    break
                await next_btn.click()
                await self._page.wait_for_load_state("networkidle")
            except Exception:
                break

        return declarations

    def _identifier_colonnes(self, headers: List[str]) -> dict:
        col_map = {"periode": -1, "jours": -1, "salaire": -1, "employeur": -1}
        for i, h in enumerate(headers):
            hl = h.lower()
            if any(k in hl for k in ["période", "periode", "mois", "date"]):
                col_map["periode"] = i
            elif any(k in hl for k in ["jour"]):
                col_map["jours"] = i
            elif any(k in hl for k in ["salaire", "rémunération", "remuneration", "montant"]):
                col_map["salaire"] = i
            elif any(k in hl for k in ["employeur", "entreprise", "société", "affiliation"]):
                col_map["employeur"] = i
        return col_map

    def _parser_tableau_declarations(self, soup: BeautifulSoup) -> List[Declaration]:
        table = soup.select_one(SELECTORS["declarations"]["tableau"])
        if not table:
            for t in soup.find_all("table"):
                if any(k in t.get_text().lower() for k in ["déclaration", "jours", "salaire"]):
                    table = t
                    break
        if not table:
            return []

        headers = [th.get_text(strip=True) for th in table.select("th")]
        col = self._identifier_colonnes(headers)

        re_periode = re.compile(r"(\d{2})[/\-](\d{4})|(\d{4})[/\-](\d{2})")
        declarations = []

        for row in table.select("tbody tr"):
            texts = [c.get_text(strip=True) for c in row.find_all(["td", "th"])]
            if len(texts) < 3:
                continue

            periode_str = texts[col["periode"]] if col["periode"] >= 0 else ""
            m = re_periode.search(periode_str)
            if not m:
                for t in texts:
                    m = re_periode.search(t)
                    if m:
                        break
            if not m:
                continue

            mois, annee = (int(m.group(1)), int(m.group(2))) if m.group(1) else (int(m.group(4)), int(m.group(3)))

            jours = 0
            if col["jours"] >= 0 and col["jours"] < len(texts):
                mj = re.match(r"^(\d{1,2})$", texts[col["jours"]])
                if mj:
                    jours = int(mj.group(1))
            if jours == 0:
                for t in texts:
                    mj = re.match(r"^(\d{1,2})$", t)
                    if mj and 1 <= int(mj.group(1)) <= 31:
                        jours = int(mj.group(1))
                        break

            salaire = 0.0
            if col["salaire"] >= 0 and col["salaire"] < len(texts):
                s = re.sub(r"[^\d,\.]", "", texts[col["salaire"]]).replace(",", ".")
                try:
                    salaire = float(s)
                except ValueError:
                    pass
            if salaire <= 100:
                for t in texts:
                    s = re.sub(r"[^\d,\.]", "", t).replace(",", ".")
                    try:
                        v = float(s)
                        if v > 100:
                            salaire = v
                            break
                    except ValueError:
                        pass

            employeur = texts[col["employeur"]] if col["employeur"] >= 0 and col["employeur"] < len(texts) else ""
            declarations.append(
                Declaration(
                    employeur=employeur,
                    numero_affiliation="",
                    annee=annee,
                    mois=mois,
                    jours_declares=jours,
                    salaire_declare=salaire,
                )
            )

        return declarations

    def _parser_declarations_div(self, soup: BeautifulSoup) -> List[Declaration]:
        re_periode = re.compile(r"(\d{2})[/\-](\d{4})|(\d{4})[/\-](\d{2})")
        re_jours = re.compile(r"(\d{1,2})\s*jours?", re.IGNORECASE)
        declarations = []

        cards = soup.select(".declaration-card, .declaration-item, [class*='declaration']")
        for card in cards:
            text = card.get_text(" ", strip=True)
            mp = re_periode.search(text)
            if not mp:
                continue

            mois, annee = (int(mp.group(1)), int(mp.group(2))) if mp.group(1) else (int(mp.group(4)), int(mp.group(3)))

            jours = 0
            mj = re_jours.search(text)
            if mj:
                jours = int(mj.group(1))

            salaire = 0.0
            for ms in re.finditer(r"([\d\s]+[,\.]?\d*)", text):
                s = re.sub(r"[^\d\.]", "", ms.group(1))
                try:
                    v = float(s)
                    if v > 100:
                        salaire = v
                        break
                except ValueError:
                    pass

            declarations.append(
                Declaration(
                    employeur="",
                    numero_affiliation="",
                    annee=annee,
                    mois=mois,
                    jours_declares=jours,
                    salaire_declare=salaire,
                )
            )

        return declarations

    async def _extraire_allocations(self) -> Optional[AllocationFamiliale]:
        try:
            await self._page.click(SELECTORS["allocations"]["section"], timeout=TIMEOUTS["element_wait"])
            await self._page.wait_for_load_state("networkidle")
            soup = BeautifulSoup(await self._page.content(), "lxml")

            nb_el = soup.select_one(SELECTORS["allocations"]["nb_enfants"])
            montant_el = soup.select_one(SELECTORS["allocations"]["montant"])
            statut_el = soup.select_one(SELECTORS["allocations"]["statut"])

            nb_enfants = 0
            if nb_el:
                m = re.search(r"\d+", nb_el.get_text())
                if m:
                    nb_enfants = int(m.group())

            montant = 0.0
            if montant_el:
                s = re.sub(r"[^\d,\.]", "", montant_el.get_text()).replace(",", ".")
                try:
                    montant = float(s)
                except ValueError:
                    pass

            statut = "actif" if statut_el and "actif" in statut_el.get_text().lower() else "inconnu"
            return AllocationFamiliale(
                nb_enfants_declares=nb_enfants,
                statut_versement=statut,
                montant_mensuel=montant,
            )
        except Exception as e:
            logger.warning(f"Extraction allocations échouée : {e}")
            return None

    async def _extraire_amo(self) -> Optional[StatutAMOData]:
        try:
            await self._page.click(SELECTORS["amo"]["section"], timeout=TIMEOUTS["element_wait"])
            await self._page.wait_for_load_state("networkidle")
            soup = BeautifulSoup(await self._page.content(), "lxml")

            statut_el = soup.select_one(SELECTORS["amo"]["statut"])
            date_el = soup.select_one(SELECTORS["amo"]["date_affiliation"])
            ayants_el = soup.select_one(SELECTORS["amo"]["ayants_droit"])

            statut_txt = statut_el.get_text().lower() if statut_el else ""
            if "actif" in statut_txt:
                statut = StatutAMO.ACTIF
            elif "suspendu" in statut_txt:
                statut = StatutAMO.SUSPENDU
            elif "inactif" in statut_txt:
                statut = StatutAMO.INACTIF
            else:
                statut = StatutAMO.INCONNU

            date_affil = None
            if date_el:
                m = re.search(r"(\d{2})[/\-](\d{2})[/\-](\d{4})", date_el.get_text())
                if m:
                    try:
                        date_affil = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
                    except ValueError:
                        pass

            ayants_droit = 0
            if ayants_el:
                m = re.search(r"\d+", ayants_el.get_text())
                if m:
                    ayants_droit = int(m.group())

            return StatutAMOData(statut=statut, date_affiliation=date_affil, ayants_droit=ayants_droit)
        except Exception as e:
            logger.warning(f"Extraction AMO échouée : {e}")
            return None

    async def extraire_profil(self, matricule: str, mot_de_passe: str) -> ProfilAssure:
        await self._authentifier(matricule, mot_de_passe)
        declarations = await self._extraire_declarations()
        allocations = await self._extraire_allocations()
        amo = await self._extraire_amo()

        soup = BeautifulSoup(await self._page.content(), "lxml")
        nom_el = soup.select_one(".nom-assure, #nom-complet, .user-name")
        nom = nom_el.get_text(strip=True) if nom_el else "Assuré inconnu"

        return ProfilAssure(
            nom_complet=nom,
            numero_cnss=matricule[:7] if len(matricule) >= 7 else matricule,
            cin="",
            date_naissance=date(1980, 1, 1),
            declarations=declarations,
            allocations=allocations,
            amo=amo,
        )


def generer_profil_demo() -> ProfilAssure:
    random.seed(42)
    declarations = []

    employeurs = [
        ("MAROC TELECOM", "MT001", 2005, 2018, 8500),
        ("BANK OF AFRICA", "BOA001", 2019, 2020, 12000),
        ("ITHAKI DIGITAL", "ITH001", 2021, 2024, 9500),
    ]
    trou_mois = {(2010, 6), (2010, 7), (2010, 8)}
    baisse_mois = {(2015, 6), (2015, 7), (2015, 8)}

    for employeur, affil, annee_debut, annee_fin, salaire_base in employeurs:
        for annee in range(annee_debut, annee_fin + 1):
            for mois in range(1, 13):
                if (annee, mois) in trou_mois:
                    continue

                salaire = salaire_base * 0.70 if (annee, mois) in baisse_mois else salaire_base
                salaire = int(salaire) + random.randint(-200, 200)
                jours = random.choice([26, 26, 26, 25, 27])

                declarations.append(
                    Declaration(
                        employeur=employeur,
                        numero_affiliation=affil,
                        annee=annee,
                        mois=mois,
                        jours_declares=jours,
                        salaire_declare=float(salaire),
                    )
                )

    declarations.sort(key=lambda d: (d.annee, d.mois))

    return ProfilAssure(
        nom_complet="Mohammed Alami",
        numero_cnss="1234567",
        cin="AB123456",
        date_naissance=date(1975, 3, 15),
        declarations=declarations,
        allocations=AllocationFamiliale(
            nb_enfants_declares=2,
            statut_versement="actif",
            montant_mensuel=600.0,
        ),
        amo=StatutAMOData(
            statut=StatutAMO.ACTIF,
            date_affiliation=date(2005, 1, 1),
            ayants_droit=2,
        ),
    )
