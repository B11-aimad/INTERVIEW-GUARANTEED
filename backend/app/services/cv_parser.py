from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any


class CVParseError(Exception):
    """Erreur levée lorsque le CV ne peut pas être lu ou parsé proprement."""


MAX_CV_SIZE_BYTES = 5 * 1024 * 1024  # 5 Mo

KNOWN_SKILLS = [
    "python", "sql", "postgresql", "mysql", "sqlite", "fastapi", "django", "flask",
    "streamlit", "react", "javascript", "typescript", "html", "css", "docker",
    "kubernetes", "git", "linux", "machine learning", "deep learning", "nlp",
    "llm", "rag", "langchain", "langgraph", "pandas", "numpy", "scikit-learn",
    "pytorch", "tensorflow", "spark", "airflow", "power bi", "tableau", "excel",
    "aws", "azure", "gcp", "ci/cd", "rest api", "graphql", "java", "c++", "c#",
]

KNOWN_LANGUAGES = {
    "français": "Français",
    "francais": "Français",
    "french": "Français",
    "anglais": "Anglais",
    "english": "Anglais",
    "arabe": "Arabe",
    "arabic": "Arabe",
    "espagnol": "Espagnol",
    "spanish": "Espagnol",
    "allemand": "Allemand",
    "german": "Allemand",
    "italien": "Italien",
}

EXPERIENCE_HEADERS = {
    "expérience", "expériences", "experience", "experiences",
    "expériences professionnelles", "parcours professionnel", "work experience",
}
EDUCATION_HEADERS = {
    "formation", "formations", "éducation", "education", "diplômes", "études",
}
LANGUAGE_HEADERS = {
    "langue", "langues", "languages",
}
SKILL_HEADERS = {
    "compétence", "compétences", "skills", "technical skills", "compétences techniques",
}


def _clean_text(raw: str) -> str:
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_text_from_pdf(file_bytes: bytes) -> str:
    text_parts: list[str] = []

    # 1. Tentative via pdfplumber
    try:
        import pdfplumber  # type: ignore

        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text() or ""
                if page_text.strip():
                    text_parts.append(page_text)
    except ImportError:
        pass
    except Exception:
        pass

    # 2. Repli via pypdf si nécessaire
    if not text_parts:
        try:
            from pypdf import PdfReader  # type: ignore

            reader = PdfReader(io.BytesIO(file_bytes))
            for page in reader.pages:
                page_text = page.extract_text() or ""
                if page_text.strip():
                    text_parts.append(page_text)
        except ImportError:
            pass
        except Exception:
            pass

    extracted = _clean_text("\n".join(text_parts))
    if extracted:
        return extracted

    # 3. Repli OCR (PDF scanné) si pytesseract + pdf2image sont disponibles
    try:
        from pdf2image import convert_from_bytes  # type: ignore
        import pytesseract  # type: ignore

        images = convert_from_bytes(file_bytes)
        ocr_chunks: list[str] = []
        for img in images:
            ocr_txt = pytesseract.image_to_string(img, lang="fra+eng") or ""
            if ocr_txt.strip():
                ocr_chunks.append(ocr_txt)
        ocr_text = _clean_text("\n".join(ocr_chunks))
        if ocr_text:
            return ocr_text
    except ImportError:
        raise CVParseError(
            "Le PDF semble scanné ou sans couche texte, et les dépendances OCR "
            "(pytesseract / pdf2image) ne sont pas installées."
        )
    except Exception as exc:
        raise CVParseError(f"Échec de l'extraction OCR du PDF : {exc}") from exc

    raise CVParseError(
        "Aucun texte exploitable n'a pu être extrait de ce PDF (fichier scanné ou vide)."
    )


def extract_text_from_docx(file_bytes: bytes) -> str:
    try:
        from docx import Document  # type: ignore
    except ImportError as exc:
        raise CVParseError(
            "La bibliothèque 'python-docx' est requise pour lire les fichiers .docx."
        ) from exc

    try:
        doc = Document(io.BytesIO(file_bytes))
        lines: list[str] = []
        for p in doc.paragraphs:
            if p.text and p.text.strip():
                lines.append(p.text.strip())
        for table in doc.tables:
            for row in table.rows:
                row_vals = [c.text.strip() for c in row.cells if c.text and c.text.strip()]
                if row_vals:
                    lines.append(" | ".join(row_vals))
        cleaned = _clean_text("\n".join(lines))
        if not cleaned:
            raise CVParseError("Le fichier DOCX ne contient aucun texte exploitable.")
        return cleaned
    except CVParseError:
        raise
    except Exception as exc:
        raise CVParseError(f"Impossible de lire le fichier DOCX : {exc}") from exc


def extract_cv_text(
    *,
    filename: str | None = None,
    file_bytes: bytes | None = None,
    raw_text: str | None = None,
) -> tuple[str, str]:
    """Retourne (texte_extrait, source_type) depuis un fichier PDF/DOCX ou un texte brut."""
    if file_bytes is not None:
        if len(file_bytes) == 0:
            raise CVParseError("Le fichier téléversé est vide.")
        if len(file_bytes) > MAX_CV_SIZE_BYTES:
            raise CVParseError("La taille du fichier dépasse la limite autorisée de 5 Mo.")

        ext = Path(filename or "").suffix.lower()
        if ext == ".pdf":
            return extract_text_from_pdf(file_bytes), "pdf"
        if ext == ".docx":
            return extract_text_from_docx(file_bytes), "docx"
        raise CVParseError(
            f"Format de fichier non supporté ('{ext or 'inconnu'}'). Formats acceptés : .pdf, .docx."
        )

    if raw_text is not None:
        cleaned = _clean_text(raw_text)
        if not cleaned:
            raise CVParseError("Le texte du CV est vide.")
        return cleaned, "text"

    raise CVParseError("Veuillez fournir un fichier CV (.pdf ou .docx) ou coller le texte du CV.")


def _extract_skills(text: str) -> list[str]:
    lower = text.lower()
    found: set[str] = set()
    for skill in KNOWN_SKILLS:
        pattern = r"(?<![a-z0-9+#.])" + re.escape(skill) + r"(?![a-z0-9+#.])"
        if re.search(pattern, lower):
            formatted = (
                skill.upper()
                if skill in {"sql", "nlp", "llm", "rag", "aws", "gcp", "ci/cd", "c++", "c#"}
                else skill.title()
            )
            found.add(formatted)
    return sorted(found)


def _extract_languages(text: str) -> list[dict[str, str | None]]:
    languages: list[dict[str, str | None]] = []
    seen: set[str] = set()
    for line in text.splitlines():
        low = line.lower().strip()
        for key, canonical in KNOWN_LANGUAGES.items():
            if re.search(rf"\b{re.escape(key)}\b", low) and canonical not in seen:
                seen.add(canonical)
                level = None
                for lvl in ("natif", "bilingue", "courant", "c2", "c1", "b2", "b1", "a2", "fluent", "native"):
                    if re.search(rf"\b{lvl}\b", low):
                        level = lvl.capitalize()
                        break
                languages.append({"name": canonical, "level": level})
    return languages


def _split_sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {
        "header": [],
        "experiences": [],
        "educations": [],
        "skills": [],
        "languages": [],
        "other": [],
    }
    current_section = "header"

    for line in text.splitlines():
        clean = line.strip()
        if not clean:
            continue
        norm_header = re.sub(r"[:\-–—•*#]+$", "", clean).strip().lower()

        if norm_header in EXPERIENCE_HEADERS:
            current_section = "experiences"
            continue
        if norm_header in EDUCATION_HEADERS:
            current_section = "educations"
            continue
        if norm_header in LANGUAGE_HEADERS:
            current_section = "languages"
            continue
        if norm_header in SKILL_HEADERS:
            current_section = "skills"
            continue

        sections[current_section].append(clean)

    return sections


def _extract_experiences(lines: list[str]) -> list[dict[str, Any]]:
    experiences: list[dict[str, Any]] = []
    date_pattern = re.compile(r"\b(20\d{2}|19\d{2})\b")

    for line in lines:
        years = date_pattern.findall(line)
        start_date = years[0] if len(years) >= 1 else None
        end_date = years[1] if len(years) >= 2 else ("Présent" if len(years) == 1 and re.search(r"présent|actuel|en cours", line, re.I) else None)

        parts = [p.strip(" •-–—") for p in re.split(r"\s+[|\-–—/]\s+", line) if p.strip(" •-–—")]
        if len(parts) >= 2:
            role = parts[0][:200]
            company = parts[1][:200]
        else:
            role = line[:200]
            company = "À préciser"

        experiences.append(
            {
                "role": role,
                "company": company,
                "start_date": start_date,
                "end_date": end_date,
                "description": line[:1000],
            }
        )

    return experiences[:10]


def _extract_educations(lines: list[str]) -> list[dict[str, Any]]:
    educations: list[dict[str, Any]] = []
    year_pattern = re.compile(r"\b(20\d{2}|19\d{2})\b")

    for line in lines:
        years = year_pattern.findall(line)
        year = years[-1] if years else None
        parts = [p.strip(" •-–—") for p in re.split(r"\s+[|\-–—/]\s+", line) if p.strip(" •-–—")]
        degree = parts[0][:200] if parts else line[:200]
        institution = parts[1][:200] if len(parts) >= 2 else "Établissement"
        educations.append(
            {
                "degree": degree,
                "institution": institution,
                "year": year,
            }
        )

    return educations[:8]


def parse_cv_to_profile_draft(
    *,
    filename: str | None = None,
    file_bytes: bytes | None = None,
    raw_text: str | None = None,
) -> dict[str, Any]:
    """Extrait et structure un brouillon de profil candidat strictement fidèle au CV."""
    text, source_type = extract_cv_text(
        filename=filename,
        file_bytes=file_bytes,
        raw_text=raw_text,
    )

    sections = _split_sections(text)
    header_lines = sections["header"]

    # Titre de profil : seconde ligne significative si disponible, sinon première ligne
    if len(header_lines) >= 2:
        headline = header_lines[1][:200]
    elif len(header_lines) == 1:
        headline = header_lines[0][:200]
    else:
        headline = text.splitlines()[0][:200]

    # Résumé : extrait fidèle des premières lignes significatives (sans invention)
    summary_source = " ".join(header_lines[:4]) if header_lines else text[:600]
    summary = summary_source.strip()[:1200]

    skills = _extract_skills(text)
    experiences = _extract_experiences(sections["experiences"])
    educations = _extract_educations(sections["educations"])
    languages = _extract_languages(text)

    return {
        "source_type": source_type,
        "filename": filename,
        "extracted_text_length": len(text),
        "headline": headline,
        "summary": summary,
        "skills": skills,
        "experiences": experiences,
        "educations": educations,
        "languages": languages,
    }