"""REVENANT — detector base class."""

from __future__ import annotations

from abc import ABC, abstractmethod

from ..models import AuditInput, Finding


class Detector(ABC):
    #: short machine code for the vector this detector covers
    vector: str = ""
    #: human name
    name: str = ""
    #: the highest severity this vector can ever justify
    severity_cap: str = "high"

    @abstractmethod
    def run(self, audit: AuditInput) -> list[Finding]:
        """Return zero or more findings. Empty list = clean for this vector."""
        raise NotImplementedError
