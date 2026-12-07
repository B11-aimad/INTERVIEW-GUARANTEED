from typing import Any

import logging
import requests

from app.connectors.base import BaseConnector
from app.connectors.utils import (
    strip_html,
    valid_http_url,
    extract_skills_from_text,
)

logger = logging.getLogger(__name__)


class RemoteOKConnector(BaseConnector):
    name = "RemoteOK"

    API_URL = "https://remoteok.com/api"

    def fetch(
        self,
        query: str | None = None,
        limit: int = 15,
    ) -> list[dict[str, Any]]:

        if limit <= 0:
            return []

        headers = {
            "User-Agent": "GARANT-AI-JobCollector/1.0",
            "Accept": "application/json",
        }

        try:
            response = requests.get(
                self.API_URL,
                headers=headers,
                timeout=6.0,
            )

            response.raise_for_status()
            payload = response.json()

            if not isinstance(payload, list):
                return []

        except (requests.RequestException, ValueError):
            logger.exception("Erreur lors de la collecte RemoteOK")
            return []

        query_filter = (query or "").strip().lower()
        collected: list[dict[str, Any]] = []

        for item in payload:
            if not isinstance(item, dict):
                continue

            if not item.get("position") or not item.get("company"):
                continue

            official_url = (
                valid_http_url(item.get("url"))
                or valid_http_url(item.get("apply_url"))
            )

            if not official_url:
                continue

            title = strip_html(str(item.get("position") or ""))
            company = strip_html(str(item.get("company") or ""))
            location = strip_html(str(item.get("location") or "Remote")) or "Remote"
            description = strip_html(str(item.get("description") or ""))[:700]

            tags = [
                str(tag)
                for tag in (item.get("tags") or [])
                if isinstance(tag, (str, int, float))
            ]

            if query_filter:
                searchable_text = (
                    f"{title} {company} {location} "
                    f"{description} {' '.join(tags)}"
                ).lower()

                if query_filter not in searchable_text:
                    continue

            skills = extract_skills_from_text(
                f"{title} {description}",
                explicit_tags=tags,
            )

            source_id = item.get("id")

            if source_id:
                offer_id = f"remoteok-{source_id}"
            else:
                import hashlib
                offer_id = "remoteok-" + hashlib.sha256(
                    official_url.encode("utf-8")
                ).hexdigest()[:24]

            collected.append({
                "id": offer_id,
                "title": title[:200],
                "company": company[:150],
                "location": location[:120],
                "contract_type": "CDI / Remote",
                "remote_allowed": True,
                "min_years_experience": 1,
                "source": self.name,
                "apply_url": official_url,
                "required_skills": skills[:6],
                "preferred_skills": skills[6:9],
                "description": description or (
                    f"Opportunité {title} chez {company} ({location})."
                ),
            })

            if len(collected) >= limit:
                break

        return collected
