from pydantic import BaseModel


class AchievementDef(BaseModel):
    """Definition of an in-game achievement."""

    key: str
    ru_name: str
    description: str
    category: str
    money_reward: int = 0
    xp_reward: int = 0
    special_reward: str | None = None
    completion_progress: int = 0
    implemented: bool = True


ACHIEVEMENTS: dict[str, AchievementDef] = {
    "mask_achieve": AchievementDef(
        key="mask_achieve",
        ru_name="👺 Маскарад",
        description="Наденьте любую маску",
        category="👾 Игровой процесс",
        money_reward=25,
        xp_reward=5,
    ),
    "auto_achieve": AchievementDef(
        key="auto_achieve",
        ru_name="🚗 Личное авто",
        description="Купите любой автомобиль в Автопарке",
        category="👾 Игровой процесс",
        money_reward=195,
        xp_reward=15,
    ),
    "sell_achieve": AchievementDef(
        key="sell_achieve",
        ru_name="💲 Барыга",
        description="Продайте 10 любых товаров на Центральном рынке",
        category="👾 Игровой процесс",
        money_reward=100,
        xp_reward=10,
        completion_progress=10,
    ),
    "fish_achieve": AchievementDef(
        key="fish_achieve",
        ru_name="🐚 Охотник за сокровищами",
        description="Получите 3 ракушки в результате рыбалок. Рыбачить можно в посёлке Морской",
        category="👾 Игровой процесс",
        money_reward=400,
        xp_reward=27,
        completion_progress=3,
        special_reward="beaver",
    ),
    "proc_achieve": AchievementDef(
        key="proc_achieve",
        ru_name="🧙‍♂️ Философский камень",
        description="Превратите булыжник в золото с помощью завода в местности Уголь",
        category="👾 Игровой процесс",
        money_reward=200,
        xp_reward=10,
    ),
    "oscar_achieve": AchievementDef(
        key="oscar_achieve",
        ru_name="🏆 Дайте мне Оскар",
        description="Прокачайте свои отношения с Оскаром (владельцем лавки в деревне Остинт) до уровня Топаз",
        category="👾 Игровой процесс",
        money_reward=200,
        xp_reward=17,
    ),
    "rescue_achieve": AchievementDef(
        key="rescue_achieve",
        ru_name="💊 Аркадий Паровозов",
        description="Воскресите мёртвого игрока с помощью таблетки",
        category="👾 Игровой процесс",
        money_reward=100,
        xp_reward=5,
        implemented=True,
    ),
    "heal_achieve": AchievementDef(
        key="heal_achieve",
        ru_name="🩺 Профессиональный Айболит",
        description="Вылечите таблетками 20 людей",
        category="👾 Игровой процесс",
        completion_progress=20,
        money_reward=500,
        xp_reward=20,
        special_reward="stethoscope",
        implemented=True,
    ),
    "luck_achieve": AchievementDef(
        key="luck_achieve",
        ru_name="🍀 Удача в придачу",
        description="Поймайте джекпот, играя в казино в Игровом клубе",
        category="🌚 Развлечения и криминал",
        money_reward=50,
        xp_reward=7,
    ),
    "jackpot_achieve": AchievementDef(
        key="jackpot_achieve",
        ru_name="🎰 Профессиональный игрок",
        description="10 раз поймайте джекпот, играя в казино в Игровом клубе",
        category="🌚 Развлечения и криминал",
        money_reward=500,
        xp_reward=32,
        completion_progress=10,
        special_reward="key",
    ),
    "shoot_achieve": AchievementDef(
        key="shoot_achieve",
        ru_name="😎 Криминальный район",
        description="Выстрелите в игрока из пистолета, при этом не промахнитесь и не попадите в тюрьму",
        category="🌚 Развлечения и криминал",
        money_reward=100,
        xp_reward=5,
        implemented=True,
    ),
    "cab_achieve": AchievementDef(
        key="cab_achieve",
        ru_name="🚖 Дорого-богато",
        description="Прокатитесь на такси от самой первой местности до последней в списке или наоборот",
        category="🚖 Путешествия",
        money_reward=150,
        xp_reward=15,
    ),
    "shuttle_achieve": AchievementDef(
        key="shuttle_achieve",
        ru_name="🚐 Вдалеке от цивилизации",
        description="Уедьте из города в любую деревню с помощью Автовокзала Живополиса",
        category="🚖 Путешествия",
        money_reward=120,
        xp_reward=10,
    ),
    "plane_achieve": AchievementDef(
        key="plane_achieve",
        ru_name="✈ Пять минут, полёт нормальный",
        description="Полетите куда-нибудь на самолёте",
        category="🚖 Путешествия",
        money_reward=200,
        xp_reward=17,
    ),
    "tram_achieve": AchievementDef(
        key="tram_achieve",
        ru_name="🚋 Якая неспадзяванка...",
        description="Попадите в аварию при попытке покататься на трамвае в Борисове",
        category="🚖 Путешествия",
        money_reward=150,
        xp_reward=15,
    ),
    "walk_achieve": AchievementDef(
        key="walk_achieve",
        ru_name="🚶‍♂️ На своих двоих",
        description="20 раз походите пешком",
        category="🚖 Путешествия",
        money_reward=100,
        xp_reward=10,
        completion_progress=20,
    ),
    "courier_achieve": AchievementDef(
        key="courier_achieve",
        ru_name="🛵 Здоров, работяги!",
        description="Устройтесь на работу курьером в Жодинской пиццерии и отвезите заказ в местность Борисовский завод",
        category="🚖 Путешествия",
        money_reward=75,
        xp_reward=9,
    ),
    "lightning_achieve": AchievementDef(
        key="lightning_achieve",
        ru_name="⚡ Между нами молния",
        description="Получите удар молнией, выйдя в город во время грозы",
        category="👾 Игровой процесс",
        money_reward=150,
        xp_reward=8,
    ),
    "all_achieve": AchievementDef(
        key="all_achieve",
        ru_name="🏆 И это всё?",
        description="Получите все доступные на данный момент достижения (кроме этого, разумеется)",
        category="❌ Прочее",
        money_reward=1000,
        xp_reward=64,
        special_reward="parrot",
    ),
}
