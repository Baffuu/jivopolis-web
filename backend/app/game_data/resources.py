from pydantic import BaseModel


class ResourceDef(BaseModel):
    """Definition of a mineable resource."""

    key: str
    ru_name: str
    chance: float = 1.0
    maximum: int = 1
    cost: int = -1


RESOURCES: dict[str, ResourceDef] = {
    "cobble": ResourceDef(
        key="cobble",
        ru_name="Булыжник",
        chance=0.75,
        maximum=9,
        cost=2,
    ),
    "coal": ResourceDef(
        key="coal",
        ru_name="Уголь",
        chance=0.0,
        maximum=0,
        cost=7,
    ),
    "iron": ResourceDef(
        key="iron",
        ru_name="Железо",
        chance=0.1,
        maximum=5,
        cost=12,
    ),
    "gold": ResourceDef(
        key="gold",
        ru_name="Золото",
        chance=0.05,
        maximum=3,
        cost=45,
    ),
    "gem": ResourceDef(
        key="gem",
        ru_name="Алмаз",
        chance=0.01,
        maximum=2,
        cost=110,
    ),
    "topaz": ResourceDef(
        key="topaz",
        ru_name="Топаз",
        chance=0.005,
        maximum=1,
        cost=200,
    ),
}
