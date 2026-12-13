import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class ItemDef(BaseModel):
    """Definition of an item in Jivopolis."""

    key: str
    name: str
    ru_name: str
    emoji: str = "🌀"
    cost: int = -1
    type: str | None = None
    type_param: str | int | list[Any] | None = None
    description: str | None = None
    tags: list[str] = Field(default_factory=list)

    @property
    def is_buyable(self) -> bool:
        return self.cost > 0


_CATALOG_PATH = Path(__file__).with_name("items_catalog.json")


def _load_items() -> dict[str, ItemDef]:
    raw: dict[str, dict[str, Any]] = json.loads(
        _CATALOG_PATH.read_text(encoding="utf-8")
    )
    return {key: ItemDef.model_validate(val) for key, val in raw.items()}


ITEMS: dict[str, ItemDef] = _load_items()
