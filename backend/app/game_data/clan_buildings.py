from pydantic import BaseModel


class ClanBuildingDef(BaseModel):
    """Definition of a clan building."""

    key: str
    ru_name: str
    description: str
    price: int = 0
    upgrade_markup: int = 0
    max_level: int = 0
    admins_only: bool = False
    shop: list[str] | None = None


CLAN_BUILDINGS: dict[str, ClanBuildingDef] = {
    "mail": ClanBuildingDef(
        key="mail",
        ru_name="📦 Почтовое отделение",
        description="хороший способ обеспечивать всех участников клана лутбоксами еженедельно",
        price=700,
        upgrade_markup=100,
        max_level=50,
        admins_only=True,
    ),
    "canteen": ClanBuildingDef(
        key="canteen",
        ru_name="🍲 Столовая",
        description="участникам - дешёвая еда, клану - деньги :)",
        price=500,
        shop=["juice", "fondue"],
    ),
    "pharmacy": ClanBuildingDef(
        key="pharmacy",
        ru_name="💊 Аптека",
        description="лекарства дешевле, чем в больнице",
        price=600,
        shop=["pill"],
    ),
    "farm": ClanBuildingDef(
        key="farm",
        ru_name="🌾 Ферма",
        description="дайте участникам возможность доить своих коров",
        price=600,
    ),
}
