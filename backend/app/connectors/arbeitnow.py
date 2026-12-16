import hashlib
import logging
from typing import Any

import requests

from app.connectors.base import BaseConnector
from app.connectors.utils import (
    strip_html,
    valid_http_url,
    extract_skills_from_text,
)

logger = logging.getLogger(__name__)


class ArbeitnowConnector(BaseConnector):
    name = "Arbeitnow"

    API_URL = "https://www.arbeitnow.com/api/job-board-api"

    def fetch(
        self,
        query: str | None = None,
        limit: int = 12,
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
            data = payload.get("data") if isinstance(payload, dict) else None

            if not isinstance(data, list):
                return []

        except (requests.RequestException, ValueError):
            logger.exception("Erreur lors de la collecte Arbeitnow")
            return []

        query_filter = (query or "").strip().lower()
        collected: list[dict[str, Any]] = []

        for item in data:
            if not isinstance(item, dict):
                continue

            if not item.get("title") or not item.get("company_name"):
                continue

            official_url = valid_http_url(item.get("url"))
            if not official_url:
                continue

            title = strip_html(str(item.get("title") or ""))
            company = strip_html(str(item.get("company_name") or ""))
            location = strip_html(
                str(item.get("location") or "Europe / Remote")
            ) or "Europe / Remote"

            description = strip_html(
                str(item.get("description") or "")
            )[:700]

            tags = [
                str(tag)
                for tag in (item.get("tags") or [])
                if isinstance(tag, (str, int, float))
            ]

            job_types = [
                str(job_type)
                for job_type in (item.get("job_types") or [])
                if isinstance(job_type, str)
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

            contract_label = (
                job_types[0]
                if job_types
                else ("CDI / Remote" if item.get("remote") else "CDI")
            )

            source_id = item.get("slug")

            if source_id:
                offer_id = f"arbeitnow-{source_id}"
            else:
                offer_id = "arbeitnow-" + hashlib.sha256(
                    official_url.encode("utf-8")
                ).hexdigest()[:24]

            collected.append({
                "id": offer_id,
                "title": title[:200],
                "company": company[:150],
                "location": location[:120],
                "contract_type": contract_label[:60],
                "remote_allowed": bool(item.get("remote", False)),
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
