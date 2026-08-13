import httpx
import logging
from typing import Optional
from app.core.config import settings
from app.models.activity import ActivityCategory

logger = logging.getLogger("ptos.gemini_service")


class GeminiClassifier:
    def __init__(self):
        self._cache = {}
        self._cache_max_size = 2000

    async def classify(
        self,
        app_name: Optional[str] = None,
        window_title: Optional[str] = None,
        url_or_domain: Optional[str] = None,
    ) -> ActivityCategory:
        """
        Classify a workstation activity into productive, neutral, or unproductive.
        Uses an in-memory cache to prevent redundant API calls to Gemini.
        Falls back to local keyword classification if Gemini API key is missing or fails.
        """
        # Formulate cache key based on app type (Bug #9)
        app_str = (app_name or "").strip()
        title_str = (window_title or "").strip()
        url_str = (url_or_domain or "").strip()
        
        app_lower = app_str.lower()
        browsers = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "iexplore.exe", "opera.exe"}
        
        if app_lower in browsers:
            cache_key = f"{app_lower}::{title_str}::{url_str}"
        else:
            cache_key = f"{app_lower}"

        if cache_key in self._cache:
            return self._cache[cache_key]

        # Use local fallback if API key is not configured
        if not settings.GEMINI_API_KEY:
            category = self._local_fallback(app_name, url_or_domain)
            self._set_cache(cache_key, category)
            return category

        # Otherwise, perform Gemini call
        try:
            category = await self._call_gemini_api(app_str, title_str, url_str)
            self._set_cache(cache_key, category)
            return category
        except Exception as e:
            logger.warning(
                "Gemini API classification failed for app=%s, title=%s, url=%s. Error: %s. Falling back to local rules.",
                app_name,
                window_title,
                url_or_domain,
                str(e),
            )
            # Fallback on any error
            category = self._local_fallback(app_name, url_or_domain)
            return category

    def _set_cache(self, key: str, value: ActivityCategory):
        if len(self._cache) >= self._cache_max_size:
            # Evict the oldest key to prevent memory growth (FIFO style since python dict maintains insertion order)
            try:
                oldest_key = next(iter(self._cache))
                del self._cache[oldest_key]
            except Exception:
                self._cache.clear()
        self._cache[key] = value

    async def _call_gemini_api(
        self, app_name: str, window_title: str, url_or_domain: str
    ) -> ActivityCategory:
        """Calls the Google Gemini API to classify the activity."""
        prompt = (
            "You are an AI assistant for a pharmaceutical company with departments including Engineering, Design, Marketing, Sales, "
            "HR, Finance, Operations, Management, and Other.\n"
            "Your task is to classify workstation activity (application name, window title, page domain/URL) of employees "
            "into one of three categories:\n"
            "- \"productive\": Direct work-related activities for a pharmaceutical company (e.g., software development, design prototyping, "
            "marketing campaigns, sales calls/CRM, HR payroll/recruitment systems like Workday/BambooHR, accounting/financial reporting, "
            "operational scheduling, procurement research, drug discovery/R&D, business docs/spreadsheets, corporate email, "
            "Slack/Teams communication, and work-related research).\n"
            "- \"unproductive\": Non-work related activities (e.g., social media browsing, personal video streaming like YouTube/Netflix, "
            "gaming, personal shopping, music players, personal chat/messaging).\n"
            "- \"neutral\": System utilities, operating system settings, file manager/explorer, basic search engine homepages, "
            "or general tools that are neither strictly productive nor unproductive.\n\n"
            "Respond with EXACTLY one lowercase word from: \"productive\", \"unproductive\", \"neutral\".\n"
            "Do not include any other text, markdown, prefix, punctuation, or explanation. Output only the category word.\n\n"
            f"Input:\n"
            f"Application: {app_name}\n"
            f"Window Title: {window_title}\n"
            f"URL/Domain: {url_or_domain}\n"
        )

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
        payload = {
            "contents": [
                {
                    "parts": [
                        {
                            "text": prompt
                        }
                    ]
                }
            ],
            "generationConfig": {
                "temperature": 0.0,
                "maxOutputTokens": 5,
            }
        }

        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.post(url, json=payload)
            response.raise_for_status()
            data = response.json()

            # Parse answer out of Gemini response structure
            try:
                candidate = data["candidates"][0]["content"]["parts"][0]["text"].strip().lower()
                # Clean up any trailing/leading symbols or quotes
                candidate = "".join(c for c in candidate if c.isalnum() or c == "_")
                
                if candidate == "productive":
                    return ActivityCategory.PRODUCTIVE
                elif candidate == "unproductive":
                    return ActivityCategory.UNPRODUCTIVE
                elif candidate == "neutral":
                    return ActivityCategory.NEUTRAL
                else:
                    logger.debug("Gemini returned unexpected category: %s", candidate)
                    raise ValueError(f"Invalid category returned: {candidate}")
            except (KeyError, IndexError, ValueError) as err:
                logger.warning("Error parsing Gemini API response, raw response: %s", data)
                raise err

    def _local_fallback(self, app_name: Optional[str], url_or_domain: Optional[str]) -> ActivityCategory:
        """Local keyword-based heuristic fallback."""
        from app.services.activity_service import classify_application, classify_domain
        
        if url_or_domain:
            return classify_domain(url_or_domain)
        else:
            return classify_application(app_name)


# Global singleton classifier instance
gemini_classifier = GeminiClassifier()
