import html
import re
from typing import Any

KNOWN_SKILLS: list[str] = [
    "Python", "FastAPI", "Django", "Flask", "SQL", "PostgreSQL",
    "MySQL", "MongoDB", "Machine Learning", "Deep Learning", "NLP",
    "Computer Vision", "Pandas", "NumPy", "Scikit-learn", "PyTorch",
    "TensorFlow", "Docker", "Kubernetes", "Git", "REST API", "CI/CD",
    "Power BI", "ETL", "AWS", "Google Cloud", "JavaScript",
    "TypeScript", "React", "PHP", "Laravel",
]

def strip_html(raw_html: str) -> str:
    if not raw_html:
        return ""
    text = html.unescape(raw_html)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()

def valid_http_url(raw_url: Any) -> str | None:
    value = str(raw_url or "").strip()
    if value.startswith(("http://", "https://")):
        return value
    return None

def extract_skills_from_text(
    text: str,
    explicit_tags: list[str] | None = None,
) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()

    for tag in explicit_tags or []:
        tag_value = (tag or "").strip()
        if not tag_value:
            continue

        for known in KNOWN_SKILLS:
            if known.lower() == tag_value.lower() or known.lower() in tag_value.lower():
                if known.lower() not in seen:
                    seen.add(known.lower())
                    found.append(known)

        if len(tag_value) <= 30 and tag_value.lower() not in seen:
            seen.add(tag_value.lower())
            found.append(tag_value.title() if tag_value.islower() else tag_value)

    lower_text = (text or "").lower()

    for known in KNOWN_SKILLS:
        pattern = r"(?<![a-z0-9+.#-])" + re.escape(known.lower()) + r"(?![a-z0-9+.#-])"
        if re.search(pattern, lower_text) and known.lower() not in seen:
            seen.add(known.lower())
            found.append(known)

    return found[:10]
