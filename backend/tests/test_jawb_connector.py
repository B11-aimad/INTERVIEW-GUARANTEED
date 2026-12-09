"""Tests du connecteur Jawb avec des XML ENTIÈREMENT FICTIFS (en mémoire).

Aucune requête réseau, aucune donnée réelle de Jawb.ma.
Lancement (depuis le dossier backend) :  python tests/test_jawb_connector.py
(compatible pytest également)
"""

from __future__ import annotations

import sys
from datetime import timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.connectors import jawb as jawb_module  # noqa: E402
from app.connectors.jawb import OFFER_FIELDS, JawbConnector  # noqa: E402

# Données 100 % inventées (domaines réservés example.com / example.org).
FAKE_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
  <title>Flux fictif</title>
  <item>
    <title>Développeur Python (CDI)</title>
    <link>https://example.com/offres/1</link>
    <guid>fake-guid-1</guid>
    <pubDate>Tue, 03 Jun 2025 10:00:00 +0200</pubDate>
    <description><![CDATA[<p>Poste en <b>télétravail</b>. 3 ans d'expérience.
    Python, SQL et Docker.</p><script>alert(1)</script>]]></description>
  </item>
  <item>
    <title>Développeur Python (CDI)</title>
    <link>https://example.com/offres/1-bis</link>
    <guid>fake-guid-1</guid>
    <description>Doublon du même guid</description>
  </item>
  <item>
    <title>Stage data analyst</title>
    <link>javascript:alert(1)</link>
    <guid>fake-guid-2</guid>
    <pubDate>date invalide</pubDate>
    <description>Stage de 6 mois. Excel et SQL.</description>
  </item>
  <item>
    <title></title>
    <link>https://example.com/offres/3</link>
    <description>Sans titre : ignorée</description>
  </item>
  <item>
    <title>Comptable</title>
    <description>Aucun lien, aucune date.</description>
  </item>
</channel></rss>"""


def _check(offer: dict) -> None:
    assert set(offer) == set(OFFER_FIELDS) and len(offer) == 12, offer.keys()
    assert JawbConnector.validate_offer(offer), offer
    assert "published" not in offer and "pubDate" not in offer


def test_import_and_disabled_fetch() -> None:
    conn = JawbConnector()
    assert conn.name == "Jawb"
    assert conn.authorized is False
    assert conn.fetch() == []
    assert conn.fetch(query="python", limit=5) == []


def test_parse_rss_basic() -> None:
    conn = JawbConnector()
    offers = conn.parse_rss(FAKE_RSS)
    # doublon + sans titre éliminés -> 3 offres
    assert len(offers) == 3, [o["title"] for o in offers]
    for offer in offers:
        _check(offer)

    first = offers[0]
    assert first["title"] == "Développeur Python (CDI)"
    assert first["contract_type"] == "CDI"
    assert first["remote_allowed"] is True
    assert first["min_years_experience"] == 3
    assert first["apply_url"] == "https://example.com/offres/1"
    assert "<" not in first["description"] and "alert" not in first["description"]
    assert first["source"] == "Jawb"
    # ids stables entre deux parsings
    assert [o["id"] for o in offers] == [
        o["id"] for o in JawbConnector().parse_rss(FAKE_RSS)
    ]


def test_urls_and_dates() -> None:
    conn = JawbConnector()
    offers = conn.parse_rss(FAKE_RSS)
    by_title = {o["title"]: o for o in offers}
    assert by_title["Stage data analyst"]["apply_url"] is None  # javascript:
    assert by_title["Comptable"]["apply_url"] is None  # lien absent
    assert by_title["Stage data analyst"]["contract_type"] == "Stage"

    # Dates : conversion en UTC ; invalide/absente -> pas de date
    dates = conn.last_published_dates
    first_id = offers[0]["id"]
    assert dates[first_id].tzinfo is not None
    assert dates[first_id].utcoffset() == timedelta(0)
    assert dates[first_id].hour == 8  # 10:00 +0200 -> 08:00 UTC
    assert by_title["Stage data analyst"]["id"] not in dates
    assert by_title["Comptable"]["id"] not in dates
    assert JawbConnector.parse_date("Tue, 03 Jun 2025 10:00:00 GMT").tzinfo == (
        timezone.utc
    )
    assert JawbConnector.parse_date("n'importe quoi") is None
    assert JawbConnector.parse_date(None) is None


def test_query_and_limit() -> None:
    conn = JawbConnector()
    assert len(conn.parse_rss(FAKE_RSS, query="python")) == 1
    assert len(conn.parse_rss(FAKE_RSS, query="DEVELOPPEUR")) == 1  # accents
    assert conn.parse_rss(FAKE_RSS, query="introuvable") == []
    assert len(conn.parse_rss(FAKE_RSS, limit=2)) == 2
    assert conn.parse_rss(FAKE_RSS, limit=0) == []


def test_invalid_xml() -> None:
    conn = JawbConnector()
    bomb = (
        '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]>'
        "<rss><channel><item><title>&a;</title></item></channel></rss>"
    )
    for bad in ("", "   ", "pas du xml", "<rss><channel><item>", None, bomb,
                "<rss><channel></channel></rss>", b"\xff\xfe\x00"):
        assert conn.parse_rss(bad) == [], bad  # type: ignore[arg-type]


def test_enabled_flow_without_network() -> None:
    """Chemin « autorisé » simulé : le téléchargement est remplacé en mémoire."""
    calls: list[str] = []

    class Fake(JawbConnector):
        def _download(self, url: str) -> bytes:  # aucun réseau
            calls.append(url)
            return FAKE_RSS.encode("utf-8")

    JawbConnector._last_request_ts = None
    JawbConnector._cached_xml = None
    conn = Fake(authorized=True)
    assert len(conn.fetch(limit=10)) == 3
    assert len(conn.fetch(query="python")) == 1  # cache : < 5 min
    assert len(calls) == 1, "intervalle de 5 minutes non respecté"
    # remise à zéro de l'état partagé
    JawbConnector._last_request_ts = None
    JawbConnector._cached_xml = None


def test_switch_default_is_off() -> None:
    assert jawb_module.JAWB_AUTHORIZATION_GRANTED is False


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in tests:
        fn()
        print(f"OK  {fn.__name__}")
    print(f"\n{len(tests)} tests réussis (XML fictifs, aucun accès réseau).")
