from pydantic import BaseModel, Field

from .world import EXPRESS_TRAIN_STATIONS, VILLAGE_BUS_STATIONS


class ShopDef(BaseModel):
    key: str
    name: str
    emoji: str
    description: str
    places: list[str] = Field(default_factory=list)
    required_item: str | None = None
    min_level: int = 0
    tip_per_item: int = 0
    items: list[str]


LIMITED_ITEMS: list[str] = ["baguette", "tea", "pita", "pelmeni", "meat_on_bone"]

OSCAR_TIERS: dict[str, int] = {
    "gold": 0,
    "gem": 5,
    "topaz": 15,
}

_EXPRESS_PLACES = [s["place"] for s in EXPRESS_TRAIN_STATIONS]

SHOPS: dict[str, ShopDef] = {
    "shop_24": ShopDef(
        key="shop_24",
        name="Круглосуточный 24/7",
        emoji="🏪",
        description="Доступен из любой точки мира. Содержит дефицитные товары!",
        places=[],
        items=["baguette", "pelmeni", "ramen", "meat_on_bone", "cheburek", "pita", "tea"],
    ),
    "candy_shop": ShopDef(
        key="candy_shop",
        name="СладкоЁжка",
        emoji="🍰",
        description="Кондитерская с очень вкусной едой",
        places=["Георгиевская"],
        items=["doughnut", "cookie", "chocolate", "cake", "ice_cream", "shaved_ice", "coffee"],
    ),
    "fruit_shop": ShopDef(
        key="fruit_shop",
        name="Натурал",
        emoji="🍏",
        description="Магазин со свежими фруктами и овощами",
        places=["Макеевка"],
        items=["apple", "cucumber", "tomato", "kiwi", "coconut"],
    ),
    "japan_shop": ShopDef(
        key="japan_shop",
        name="Япон Енот",
        emoji="🍱",
        description="Ресторан восточной кухни",
        places=["ТЦ МиГ", "Площадь Максима"],
        items=["bento", "rice", "spaghetti", "ramen", "sake"],
    ),
    "enot_kebab_shop": ShopDef(
        key="enot_kebab_shop",
        name="Енот Кебаб",
        emoji="🍔",
        description="Закусочная с лучшими бургерами и шаурмой",
        places=list(dict.fromkeys(["ТЦ МиГ", "Площадь Максима", *VILLAGE_BUS_STATIONS, *_EXPRESS_PLACES])),
        items=["burger", "fries", "shawarma", "cheburek", "beer"],
    ),
    "xmas_shop": ShopDef(
        key="xmas_shop",
        name="ModaShop: Новогодний",
        emoji="🎄",
        description="Праздничные маски и сувениры",
        places=["ТЦ МиГ"],
        items=[
            "snowman", "snowflake", "xmas_tree", "fairy",
            "santa_claus", "mrs_claus", "party_popper", "fireworks", "confetti",
        ],
    ),
    "mask_shop": ShopDef(
        key="mask_shop",
        name="ModaShop: Маскарад",
        emoji="👺",
        description="Оригинальные маски для вашего образа",
        places=["ТЦ МиГ"],
        items=["clown", "ghost", "alien", "robot", "shit", "moyai"],
    ),
    "zoo_shop": ShopDef(
        key="zoo_shop",
        name="Зоопарк",
        emoji="🦊",
        description="Животные и маски зверей (не забудьте корову для фермы!)",
        places=["Зоопарк"],
        items=["walrus", "cow", "hedgehog", "wolf", "fox", "hamster"],
    ),
    "botan_garden_shop": ShopDef(
        key="botan_garden_shop",
        name="Ботанический сад",
        emoji="🌲",
        description="Редкие растения и цветочные маски",
        places=["Ботаническая"],
        items=["clover", "palm", "rose", "tulip", "potted_plant"],
    ),
    "phone_shop": ShopDef(
        key="phone_shop",
        name="Техника им. Шелби",
        emoji="📱",
        description="Электронные гаджеты и средства связи",
        places=["Генерала Шелби", "Площадь Максима"],
        items=["phone", "radio"],
    ),
    "car_shop": ShopDef(
        key="car_shop",
        name="Автопарк им. Кота",
        emoji="🚗",
        description="Лучшие автомобили Живополиса (требуется 8 уровень)",
        places=["Автопарк им. Кота"],
        min_level=8,
        items=["red_car", "blue_car", "racing_car"],
    ),
    "building_shop": ShopDef(
        key="building_shop",
        name="Строймаг Максимдом",
        emoji="🧱",
        description="Техника и строительные материалы",
        places=["Площадь Максима"],
        items=["window", "brick", "door"],
    ),
    "hospital_shop": ShopDef(
        key="hospital_shop",
        name="Больничная аптека",
        emoji="🏥",
        description="Таблетки для лечения и воскрешения игроков",
        places=[
            "Райбольница",
            "Старокотайский ФАП",
            "Смиловичи (больница)",
            "Борисовская райбольница",
        ],
        items=["pill"],
    ),
    "pickaxe_shop": ShopDef(
        key="pickaxe_shop",
        name="Магазин шахтёра",
        emoji="⛏",
        description="Кирки для добычи ископаемых в Посёлке Горном",
        places=["Агзамогорск"],
        items=["pickaxe"],
    ),
    "rod_shop": ShopDef(
        key="rod_shop",
        name="Магазин снастей",
        emoji="🎣",
        description="Удочки для рыбалки в Морском",
        places=["Морской"],
        items=["fishing_rod"],
    ),
    "owlpizza_shop": ShopDef(
        key="owlpizza_shop",
        name="Пиццерия Owlpizza",
        emoji="🍕",
        description="Горячая пицца и кофе в Жодино",
        places=["Жодино"],
        items=["pizza", "coffee", "tea"],
    ),
    "darkweb": ShopDef(
        key="darkweb",
        name="Тёмный переулок",
        emoji="🤫",
        description="Секретные товары для обладателей Старого ключа",
        places=[],
        required_item="key",
        items=["gun", "poison", "vest", "bomb", "ninja", "japanese_goblin"],
    ),
    "delivery": ShopDef(
        key="delivery",
        name="Доставка на телефон",
        emoji="🚚",
        description="Заказ товаров из ТЦ МиГ куда угодно (+$15 к цене за доставку)",
        places=[],
        required_item="phone",
        tip_per_item=15,
        items=[
            "snowman", "snowflake", "xmas_tree", "fairy",
            "santa_claus", "mrs_claus", "party_popper", "fireworks",
            "confetti", "clown", "ghost", "alien", "robot", "shit",
            "moyai", "spaghetti", "rice", "bento",
        ],
    ),
}
