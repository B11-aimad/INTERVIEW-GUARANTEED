from app.connectors.base import BaseConnector
from app.connectors.remoteok import RemoteOKConnector
from app.connectors.arbeitnow import ArbeitnowConnector


class ConnectorRegistry:
    """Registre central des connecteurs d'offres d'emploi."""

    def __init__(self) -> None:
        self._connectors: dict[str, BaseConnector] = {}

    def register(self, connector: BaseConnector) -> None:
        name = connector.name.strip()

        if not name:
            raise ValueError("Le nom du connecteur ne peut pas être vide.")

        if name in self._connectors:
            raise ValueError(f"Connecteur déjà enregistré : {name}")

        self._connectors[name] = connector

    def get_all(self) -> list[BaseConnector]:
        return list(self._connectors.values())

    def get(self, name: str) -> BaseConnector | None:
        return self._connectors.get(name)

    def names(self) -> list[str]:
        return list(self._connectors.keys())


def create_default_registry() -> ConnectorRegistry:
    registry = ConnectorRegistry()
    registry.register(RemoteOKConnector())
    registry.register(ArbeitnowConnector())
    return registry
