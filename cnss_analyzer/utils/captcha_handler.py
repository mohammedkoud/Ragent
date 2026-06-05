import asyncio
import base64
import os

from utils.logger import get_logger

logger = get_logger(__name__)


class CaptchaHandler:
    POLLING_INTERVAL = 5
    MAX_ATTEMPTS = 24

    async def resoudre(self, page) -> bool:
        content = await page.content()
        captcha_type = self._detecter_type(content)
        logger.info(f"Type de captcha détecté : {captcha_type}")

        if captcha_type == "recaptcha_v2":
            return await self._resoudre_recaptcha_v2(page)
        elif captcha_type == "image":
            return await self._resoudre_captcha_image(page)
        else:
            logger.warning("Type de captcha inconnu — attente manuelle.")
            return await self._attente_manuelle(page)

    def _detecter_type(self, html: str) -> str:
        html_lower = html.lower()
        if "g-recaptcha" in html_lower or "grecaptcha" in html_lower:
            return "recaptcha_v2"
        if "<img" in html_lower and "captcha" in html_lower:
            return "image"
        return "inconnu"

    async def _resoudre_recaptcha_v2(self, page) -> bool:
        api_key = os.environ.get("TWO_CAPTCHA_API_KEY")
        if not api_key:
            logger.warning("TWO_CAPTCHA_API_KEY absent — fallback manuel.")
            return await self._attente_manuelle(page)

        try:
            site_key_el = await page.query_selector("[data-sitekey]")
            if not site_key_el:
                return await self._attente_manuelle(page)

            site_key = await site_key_el.get_attribute("data-sitekey")
            current_url = page.url

            import aiohttp
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    "http://2captcha.com/in.php",
                    data={
                        "key": api_key,
                        "method": "userrecaptcha",
                        "googlekey": site_key,
                        "pageurl": current_url,
                        "json": 1,
                    },
                ) as resp:
                    data = await resp.json()
                    if data.get("status") != 1:
                        logger.error(f"2captcha submit échoué : {data}")
                        return await self._attente_manuelle(page)
                    captcha_id = data["request"]

                for _ in range(self.MAX_ATTEMPTS):
                    await asyncio.sleep(self.POLLING_INTERVAL)
                    async with session.get(
                        f"http://2captcha.com/res.php"
                        f"?key={api_key}&action=get&id={captcha_id}&json=1"
                    ) as resp:
                        result = await resp.json()
                        if result.get("status") == 1:
                            token = result["request"]
                            await page.evaluate(
                                "document.getElementById('g-recaptcha-response')"
                                f".innerHTML = '{token}';"
                            )
                            logger.info("Token reCAPTCHA injecté.")
                            return True
                        if result.get("request") != "CAPCHA_NOT_READY":
                            logger.error(f"2captcha erreur : {result}")
                            return False

            logger.error("Timeout 2captcha.")
            return False

        except Exception as e:
            logger.error(f"Erreur résolution reCAPTCHA : {e}")
            return await self._attente_manuelle(page)

    async def _resoudre_captcha_image(self, page) -> bool:
        api_key = os.environ.get("TWO_CAPTCHA_API_KEY")
        if not api_key:
            return await self._attente_manuelle(page)

        try:
            img_el = await page.query_selector(
                "img[src*='captcha'], .captcha img, #captcha-img"
            )
            if not img_el:
                return await self._attente_manuelle(page)

            screenshot = await img_el.screenshot()
            img_b64 = base64.b64encode(screenshot).decode()

            import aiohttp
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    "http://2captcha.com/in.php",
                    data={"key": api_key, "method": "base64", "body": img_b64, "json": 1},
                ) as resp:
                    data = await resp.json()
                    if data.get("status") != 1:
                        return await self._attente_manuelle(page)
                    captcha_id = data["request"]

                for _ in range(self.MAX_ATTEMPTS):
                    await asyncio.sleep(self.POLLING_INTERVAL)
                    async with session.get(
                        f"http://2captcha.com/res.php"
                        f"?key={api_key}&action=get&id={captcha_id}&json=1"
                    ) as resp:
                        result = await resp.json()
                        if result.get("status") == 1:
                            texte = result["request"]
                            input_el = await page.query_selector(
                                "input[name*='captcha'], input.captcha-input, #captcha-input"
                            )
                            if input_el:
                                await input_el.fill(texte)
                                logger.info("Captcha image résolu et saisi.")
                                return True
                        if result.get("request") != "CAPCHA_NOT_READY":
                            return False

            return False

        except Exception as e:
            logger.error(f"Erreur résolution captcha image : {e}")
            return await self._attente_manuelle(page)

    async def _attente_manuelle(self, page, timeout_s: int = 60) -> bool:
        logger.info(
            "ACTION REQUISE : Résolvez le captcha manuellement dans le navigateur. "
            f"Vous avez {timeout_s} secondes."
        )
        initial_url = page.url
        for _ in range(timeout_s):
            await asyncio.sleep(1)
            if page.url != initial_url:
                logger.info("Changement d'URL détecté — captcha probablement résolu.")
                return True
        logger.warning("Timeout attente manuelle captcha.")
        return False
