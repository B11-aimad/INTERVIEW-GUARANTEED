
from abc import ABC, abstractmethod
from typing import Any


class BaseConnector(ABC):
    """
    Interface commune pour tous les connecteurs d'offres d'emploi.
    """

    name: str

    @abstractmethod
    def fetch(
        self,
        query: str | None = None,
        limit: int = 15,
    ) -> list[dict[str, Any]]:
        """
        Récupère les offres depuis une source externe.
        Chaque offre doit respecter le format attendu par offers_service.
        """
        raise NotImplementedError
