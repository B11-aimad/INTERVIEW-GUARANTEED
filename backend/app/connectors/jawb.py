"""Connecteur Jawb.ma (flux RSS général) pour INTERVIEW-GUARANTEED-IMAD.

ÉTAT JURIDIQUE : une demande d'autorisation a été envoyée à Jawb.ma.
AUCUNE autorisation n'a encore été obtenue. Par conséquent :

* ``fetch()`` retourne une liste vide tant que l'activation n'est pas faite ;
* aucune requête HTTP n'est émise vers Jawb.ma dans l'état actuel ;
* le connecteur n'est PAS ajouté au registre de production (``registry.py``
  n'est pas modifié) ;
* les tests utilisent uniquement des XML fictifs fournis en mémoire.

ACTIVATION FUTURE (uniquement après accord écrit de Jawb.ma) :
    1. passer ``JAWB_AUTHORIZATION_GRANTED`` à ``True`` ci-dessous
       (ou instancier ``JawbConnector(authorized=True)``) ;
    2. relire les CGU (https://jawb.ma/cgu) et la documentation
       (https://jawb.ma/api-recrutement) ;
    3. enregistrer le connecteur dans ``registry.py`` (hors périmètre de ce
       fichier).

Documentation utilisée (aucun autre endpoint ni paramètre n'est inventé) :
    * flux RSS général : ``/rss.xml`` (50 annonces les plus récentes) ;
    * intervalle minimal entre deux interrogations : 5 minutes.
Le filtrage par mot-clé est fait localement, côté client.
"""

from __future__ import annotations

import hashlib
import logging
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlparse

from app.connectors.base import BaseConnector
from app.connectors.utils import (
    extract_skills_from_text,
    strip_html,
    valid_http_url,
)

logger = logging.getLogger(__name__)

# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------

# Interrupteur d'activation : à ne passer à True qu'après autorisation écrite.
JAWB_AUTHORIZATION_GRANTED: bool = False

JAWB_RSS_URL = "https://jawb.ma/rss.xml"  # flux général documenté
MIN_INTERVAL_SECONDS = 300  # documentation : pas moins de 5 minutes
MAX_RSS_ITEMS = 50  # le flux général expose 50 annonces
REQUEST_TIMEOUT_SECONDS = 15
MAX_XML_BYTES = 2_000_000  # garde-fou contre les réponses démesurées
USER_AGENT = "INTERVIEW-GUARANTEED-IMAD/1.0 (projet universitaire)"

# Les 12 champs obligatoires et normalisés d'une offre.
OFFER_FIELDS: tuple[str, ...] = (
    "id",
    "title",
    "company",
    "location",
    "contract_type",
    "remote_allowed",
    "min_years_experience",
    "source",
    "apply_url",
    "required_skills",
    "preferred_skills",
    "description",
)

# --------------------------------------------------------------------------
# Heuristiques textuelles (sur texte normalisé : minuscules, sans accents)
# --------------------------------------------------------------------------

_CONTRACT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("CDI", re.compile(r"\bcdi\b")),
    ("CDD", re.compile(r"\bcdd\b")),
    ("Alternance", re.compile(r"\balternance\b|\bapprentissage\b")),
    ("Stage", re.compile(r"\bstage\b|\binternship\b|\bstagiaire\b")),
    ("Freelance", re.compile(r"\bfreelance\b|\bfree-lance\b")),
    ("Interim", re.compile(r"\binterim\b")),
)

_REMOTE_YES = re.compile(
    r"\bteletravail\b|\bremote\b|\ba distance\b|\bwork from home\b"
)
_REMOTE_NO = re.compile(
    r"\b(?:pas de|sans|aucun)\s+teletravail\b|\bno remote\b|\bnon remote\b"
)

_EXP_PATTERNS: tuple[re.Pattern[str], ...] = (
    # « 3 ans d'expérience », « 5+ years of experience »
    re.compile(
        r"(\d{1,2})\s*\+?\s*(?:ans?|years?)\s*(?:d\W?\s*|of\s+)?"
        r"(?:experience|exp)\b"
    ),
    # « expérience : 3 ans », « expérience de 2 ans »
    re.compile(
        r"experience(?:\s+(?:de|d|of|minimum|min))*\s*:?\s*"
        r"(\d{1,2})\s*\+?\s*(?:ans?|years?)\b"
    ),
)


def _normalize(text: str) -> str:
    """Minuscules + suppression des accents (pour recherches/heuristiques)."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return stripped.lower()


def _collapse_spaces(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


_DANGEROUS_BLOCKS = re.compile(
    r"<(script|style)\b[^>]*>.*?</\1\s*>|<!--.*?-->", re.IGNORECASE | re.DOTALL
)


def _clean_html(raw: str) -> str:
    """Supprime scripts/styles/commentaires AVEC leur contenu, puis appelle
    ``strip_html`` (qui, selon son implémentation, peut ne retirer que les
    balises), et normalise les espaces."""
    without_blocks = _DANGEROUS_BLOCKS.sub(" ", raw or "")
    return _collapse_spaces(strip_html(without_blocks))


class JawbConnector(BaseConnector):
    """Connecteur du flux RSS général de Jawb.ma (désactivé par défaut)."""

    name = "Jawb"

    # État partagé entre instances pour respecter l'intervalle de 5 minutes,
    # même si le service recrée le connecteur à chaque requête.
    _lock = threading.Lock()
    _last_request_ts: float | None = None
    _cached_xml: bytes | None = None

    def __init__(self, authorized: bool | None = None) -> None:
        """``authorized=None`` lit l'interrupteur de module (False par défaut)."""
        self.authorized: bool = (
            JAWB_AUTHORIZATION_GRANTED if authorized is None else bool(authorized)
        )
        # Dates de publication (datetime UTC) indexées par id d'offre.
        # Champ temporaire séparé : volontairement HORS des 12 champs.
        self.last_published_dates: dict[str, datetime] = {}

    # ------------------------------------------------------------------
    # API publique
    # ------------------------------------------------------------------

    def fetch(
        self, query: str | None = None, limit: int = 15
    ) -> list[dict[str, Any]]:
        """Retourne les offres Jawb, ou ``[]`` tant que non autorisé.

        Sans autorisation : aucune requête réseau, liste vide.
        """
        if not self.authorized:
            logger.info(
                "Jawb : connecteur désactivé (autorisation de Jawb.ma non "
                "obtenue) -> aucune requête, liste vide."
            )
            return []

        if not isinstance(limit, int) or limit <= 0:
            return []

        xml_content = self._get_rss_xml()
        if xml_content is None:
            return []
        return self.parse_rss(xml_content, query=query, limit=limit)

    def parse_rss(
        self,
        xml_content: str | bytes,
        query: str | None = None,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        """Transforme un flux RSS 2.0 (en mémoire) en offres normalisées.

        * XML invalide / dangereux / vide -> ``[]`` (erreur journalisée) ;
        * filtre facultatif par mot-clé, dédoublonnage par id stable,
          puis application de ``limit``.
        """
        self.last_published_dates = {}

        data = self._to_safe_bytes(xml_content)
        if data is None:
            return []

        try:
            root = ET.fromstring(data)
        except ET.ParseError as exc:
            logger.error("Jawb : XML invalide (%s).", exc)
            return []

        items = list(root.iter("item"))
        if not items:
            logger.warning("Jawb : aucun <item> trouvé dans le flux.")
            return []

        if limit is not None and limit <= 0:
            return []

        tokens = [t for t in _normalize(query or "").split() if t]
        offers: list[dict[str, Any]] = []
        seen_ids: set[str] = set()

        for item in items:
            try:
                built = self._build_offer(item)
            except Exception:  # une annonce défectueuse ne casse pas le lot
                logger.exception("Jawb : annonce ignorée (erreur inattendue).")
                continue
            if built is None:
                continue
            offer, published, search_text = built

            if offer["id"] in seen_ids:
                logger.debug("Jawb : doublon ignoré (%s).", offer["id"])
                continue
            if tokens and not all(tok in search_text for tok in tokens):
                continue

            seen_ids.add(offer["id"])
            offers.append(offer)
            if published is not None:
                self.last_published_dates[offer["id"]] = published
            if limit is not None and len(offers) >= limit:
                break

        logger.info("Jawb : %d offre(s) retournée(s).", len(offers))
        return offers

    # ------------------------------------------------------------------
    # Utilitaires publics (testables)
    # ------------------------------------------------------------------

    @staticmethod
    def parse_date(value: str | None) -> datetime | None:
        """Date RSS (RFC 822) -> datetime UTC aware ; ``None`` si invalide."""
        if not value or not isinstance(value, str):
            return None
        try:
            parsed = parsedate_to_datetime(value.strip())
        except (TypeError, ValueError, IndexError):
            return None
        if parsed is None:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)

    @staticmethod
    def validate_offer(offer: dict[str, Any]) -> bool:
        """Vérifie que l'offre a exactement les 12 champs et les bons types."""
        if set(offer.keys()) != set(OFFER_FIELDS):
            return False
        return (
            isinstance(offer["id"], str)
            and isinstance(offer["title"], str)
            and (offer["company"] is None or isinstance(offer["company"], str))
            and (offer["location"] is None or isinstance(offer["location"], str))
            and (
                offer["contract_type"] is None
                or isinstance(offer["contract_type"], str)
            )
            and isinstance(offer["remote_allowed"], bool)
            and (
                offer["min_years_experience"] is None
                or (
                    isinstance(offer["min_years_experience"], int)
                    and not isinstance(offer["min_years_experience"], bool)
                )
            )
            and offer["source"] == "Jawb"
            and (offer["apply_url"] is None or isinstance(offer["apply_url"], str))
            and isinstance(offer["required_skills"], list)
            and isinstance(offer["preferred_skills"], list)
            and isinstance(offer["description"], str)
        )

    # ------------------------------------------------------------------
    # Construction d'une offre
    # ------------------------------------------------------------------

    def _build_offer(
        self, item: ET.Element
    ) -> tuple[dict[str, Any], datetime | None, str] | None:
        """<item> RSS -> (offre à 12 champs, date UTC, texte de recherche)."""
        title = _clean_html(self._text(item, "title"))
        if not title:
            logger.debug("Jawb : annonce sans titre ignorée.")
            return None

        description = _clean_html(self._text(item, "description"))
        link = self._text(item, "link")
        guid = self._text(item, "guid")
        pub_raw = self._text(item, "pubDate")
        categories = [
            _collapse_spaces(c.text)
            for c in item.findall("category")
            if c.text and c.text.strip()
        ]

        published = self.parse_date(pub_raw)
        if pub_raw and published is None:
            logger.debug("Jawb : date illisible (%r).", pub_raw)

        apply_url = self._clean_url(link)

        full_text = " ".join([title, description, *categories])
        normalized = _normalize(full_text)
        required, preferred = self._extract_skills(full_text)

        offer: dict[str, Any] = {
            "id": self._stable_id(guid, link, title, pub_raw),
            "title": title,
            # Le RSS standard n'expose pas de champs société/lieu dédiés ;
            # on ne les invente pas.
            "company": None,
            "location": None,
            "contract_type": self._detect_contract(normalized),
            "remote_allowed": self._detect_remote(normalized),
            "min_years_experience": self._detect_experience(normalized),
            "source": "Jawb",
            "apply_url": apply_url,
            "required_skills": required,
            "preferred_skills": preferred,
            "description": description,
        }
        return offer, published, normalized

    @staticmethod
    def _text(item: ET.Element, tag: str) -> str:
        child = item.find(tag)
        if child is None or child.text is None:
            return ""
        return child.text.strip()

    @staticmethod
    def _stable_id(guid: str, link: str, title: str, pub_raw: str) -> str:
        """Id stable : guid > lien > (titre|date), haché en SHA-1 tronqué."""
        raw = guid or link or f"{title}|{pub_raw}"
        digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]
        return f"jawb-{digest}"

    @staticmethod
    def _clean_url(raw: str | None) -> str | None:
        """Valide une URL http(s) ; ``None`` sinon (offre conservée)."""
        if not raw or not isinstance(raw, str):
            return None
        candidate = raw.strip()
        try:
            checked = valid_http_url(candidate)
        except Exception:
            return None
        # Selon l'implémentation : bool ou str|None -> on gère les deux.
        if checked is True:
            url = candidate
        elif isinstance(checked, str) and checked:
            url = checked
        else:
            return None
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return None
        return url

    @staticmethod
    def _extract_skills(text: str) -> tuple[list, list]:
        """Appelle l'utilitaire partagé ; tolère liste seule ou paire."""
        try:
            result = extract_skills_from_text(text)
        except Exception:
            logger.exception("Jawb : échec de l'extraction de compétences.")
            return [], []
        if isinstance(result, tuple) and len(result) == 2:
            required, preferred = result
        else:
            required, preferred = result, []
        return list(required or []), list(preferred or [])

    @staticmethod
    def _detect_contract(normalized: str) -> str | None:
        for label, pattern in _CONTRACT_PATTERNS:
            if pattern.search(normalized):
                return label
        return None

    @staticmethod
    def _detect_remote(normalized: str) -> bool:
        if _REMOTE_NO.search(normalized):
            return False
        return bool(_REMOTE_YES.search(normalized))

    @staticmethod
    def _detect_experience(normalized: str) -> int | None:
        for pattern in _EXP_PATTERNS:
            match = pattern.search(normalized)
            if match:
                years = int(match.group(1))
                if 0 <= years <= 40:
                    return years
        return None

    # ------------------------------------------------------------------
    # XML : sécurité
    # ------------------------------------------------------------------

    @staticmethod
    def _to_safe_bytes(xml_content: str | bytes | None) -> bytes | None:
        """Convertit en bytes et refuse vide / trop gros / DOCTYPE / ENTITY.

        ElementTree n'est pas protégé contre les entités malveillantes
        (« billion laughs ») : un flux RSS légitime n'en a pas besoin.
        """
        if xml_content is None:
            logger.error("Jawb : contenu XML absent.")
            return None
        if isinstance(xml_content, str):
            data = xml_content.encode("utf-8")
        elif isinstance(xml_content, (bytes, bytearray)):
            data = bytes(xml_content)
        else:
            logger.error("Jawb : type de contenu XML non supporté.")
            return None

        if not data.strip():
            logger.error("Jawb : contenu XML vide.")
            return None
        if len(data) > MAX_XML_BYTES:
            logger.error("Jawb : XML trop volumineux (%d octets).", len(data))
            return None
        upper = data.upper()
        if b"<!DOCTYPE" in upper or b"<!ENTITY" in upper:
            logger.error("Jawb : XML refusé (DOCTYPE/ENTITY interdits).")
            return None
        return data

    # ------------------------------------------------------------------
    # Réseau (jamais appelé tant que non autorisé)
    # ------------------------------------------------------------------

    def _get_rss_xml(self) -> bytes | None:
        """Retourne le XML en respectant l'intervalle minimal de 5 minutes.

        Dans l'intervalle, on réutilise le dernier flux en cache.
        """
        cls = type(self)
        with cls._lock:
            now = time.monotonic()
            last = cls._last_request_ts
            if last is not None and (now - last) < MIN_INTERVAL_SECONDS:
                logger.info("Jawb : intervalle < 5 min, utilisation du cache.")
                return cls._cached_xml

            # Horodatage avant l'appel : même un échec ne déclenche pas de
            # nouvelle requête avant 5 minutes.
            cls._last_request_ts = now
            try:
                cls._cached_xml = self._download(JAWB_RSS_URL)
            except Exception as exc:  # réseau, HTTP, taille...
                logger.error("Jawb : échec du téléchargement (%s).", exc)
                return cls._cached_xml  # éventuel ancien cache, sinon None
            return cls._cached_xml

    def _download(self, url: str) -> bytes:
        """GET HTTPS simple (stdlib). Surchargeable/mockable dans les tests."""
        if not url.startswith("https://jawb.ma/"):
            raise ValueError("URL hors périmètre documenté.")
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/rss+xml, application/xml;q=0.9",
            },
        )
        with urllib.request.urlopen(  # noqa: S310 (URL https contrôlée)
            request, timeout=REQUEST_TIMEOUT_SECONDS
        ) as response:
            payload = response.read(MAX_XML_BYTES + 1)
        if len(payload) > MAX_XML_BYTES:
            raise ValueError("Réponse trop volumineuse.")
        return payload