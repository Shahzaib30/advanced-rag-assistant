"""Plain data types shared by the retrieval, lead and API layers."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Chunk:
    id: str
    text: str
    document: str
    section: str = ""
    page: int | None = None

    @property
    def search_text(self) -> str:
        """Text used for search and shown to the model: the section title gives a bare fact its subject."""
        return f"{self.section}\n\n{self.text}" if self.section else self.text


@dataclass(frozen=True)
class Lead:
    email: str
    name: str | None = None
    check_in_date: str | None = None

    @property
    def missing(self) -> list[str]:
        fields = {"full name": self.name, "check-in date": self.check_in_date}
        return [label for label, value in fields.items() if not value]
