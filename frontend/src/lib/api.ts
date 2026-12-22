import {
  AchievementEntry,
  ActionResultResponse,
  ActivitiesStatus,
  AdminClanRow,
  AdminMarketRow,
  AdminOverview,
  AdminPlayerDetail,
  AdminPlayerRow,
  Arc2State,
  ArenaStatus,
  AuthMeResponse,
  BlackMarketInfo,
  BlackjackState,
  BootstrapResponse,
  BountyBoard,
  BusinessInfo,
  CareerInfo,
  CasinoSpinResponse,
  ChatMsg,
  CityOrderItem,
  ClanBattleStandings,
  ClanDetail,
  ClanSummary,
  CombatMove,
  CryptoOverviewEntry,
  DailyCacheItem,
  DailyStreakInfo,
  DiceGameState,
  DirectTradeEntry,
  DuelsFeed,
  ExpressRaceInfo,
  FishCastResponse,
  FishJournalInfo,
  FishPullResponse,
  FriendEntry,
  GarageInfo,
  GardenInfo,
  GearOverview,
  HomeInfo,
  InventoryEntry,
  LeaderboardCategory,
  LeaderboardEntry,
  LifeFeedResponse,
  LotteryInfo,
  MapMarkers,
  MarketListingEntry,
  MemoryState,
  MineGridState,
  MultiLeaderRow,
  NearbyPlayer,
  OnboardingGuide,
  OscarOverview,
  Pass1945Info,
  PetInfo,
  Player,
  PlayerSearchHit,
  PublicPlayerCard,
  QuizAnswerResponse,
  QuizChallenge,
  RadioBroadcast,
  RaidBossInfo,
  ReferralsInfo,
  RumorsFeed,
  ShopInfo,
  StoryState,
  StreetDuel,
  StreetEncounter,
  TerminalState,
  TitlesOverview,
  TowerLeaderEntry,
  TowerOverview,
  TowerSeasonHistoryEntry,
  TravelActionResponse,
  TravelOptionsResponse,
  WeeklyPassOverview,
  WorldMeta,
  WorldState,
} from "../types/game";
import { getInitData } from "./telegram";

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const initData = getInitData();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };

  if (initData) {
    headers["X-Telegram-Init-Data"] = initData;
  }

  const res = await fetch(path, { ...options, headers });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    let message = "Ошибка запроса";
    if (typeof err?.detail === "string") {
      message = err.detail;
    } else if (Array.isArray(err?.detail)) {
      message = err.detail
        .map((item: { msg?: string }) => item?.msg || "Некорректные данные")
        .join("; ");
    }
    throw new Error(message);
  }
  return res.json() as Promise<T>;
}

export const api = {
  authMe: () => request<AuthMeResponse>("/api/auth/me"),
  bootstrap: () => request<BootstrapResponse>("/api/bootstrap"),
  register: (payload: { nickname?: string; race: string; inviter_id?: number }) =>
    request<Player>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getProfile: () => request<Player>("/api/player/profile"),
  updateProfile: (payload: {
    nickname?: string;
    bio?: string;
    profile_type?: "public" | "private";
    is_ready?: boolean;
    notifications_enabled?: boolean;
    nonick_cmds?: boolean;
    photo_file_id?: string;
    reset_nickname?: boolean;
    clear_bio?: boolean;
    clear_photo?: boolean;
  }) =>
    request<Player>("/api/player/profile", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteAccount: () =>
    request<{ deleted: boolean; telegram_id: number }>("/api/player/account", {
      method: "DELETE",
    }),
  createDonateLink: (tier: "tea" | "mega") =>
    request<{ invoice_url: string; currency: string; amount: number }>("/api/player/donate-link", {
      method: "POST",
      body: JSON.stringify({ tier }),
    }),
  getInventory: () => request<InventoryEntry[]>("/api/player/inventory"),
  setMask: (item_key: string | null) =>
    request<Player>("/api/player/mask", {
      method: "POST",
      body: JSON.stringify({ item_key }),
    }),
  setShowcase: (item_keys: string[]) =>
    request<Player>("/api/player/showcase", {
      method: "POST",
      body: JSON.stringify({ item_keys }),
    }),
  eatItem: (item_key: string) =>
    request<Player>("/api/player/eat", {
      method: "POST",
      body: JSON.stringify({ item_key }),
    }),
  respawn: () =>
    request<ActionResultResponse>("/api/player/respawn", { method: "POST" }),
  doOddJob: () =>
    request<ActionResultResponse>("/api/activities/odd-job", { method: "POST" }),
  getAchievements: () => request<AchievementEntry[]>("/api/player/achievements"),
  getLeaderboard: () => request<LeaderboardEntry[]>("/api/player/leaderboard"),
  getWorldMeta: () => request<WorldMeta>("/api/world/meta"),
  getWorldState: () => request<WorldState>("/api/world/state"),
  getRadio: () => request<RadioBroadcast>("/api/world/radio"),
  fetchRadioAudioBlobUrl: async (voice: "dmitry" | "svetlana"): Promise<string> => {
    const initData = getInitData();
    const headers: Record<string, string> = {};
    if (initData) headers["X-Telegram-Init-Data"] = initData;
    const res = await fetch(`/api/world/radio/audio?voice=${voice}`, { headers });
    if (!res.ok) throw new Error("TTS unavailable");
    const blob = await res.blob();
    return URL.createObjectURL(blob);
  },

  // Travel
  getTravelOptions: () => request<TravelOptionsResponse>("/api/travel/options"),
  startTravel: (mode: string, destination: string) =>
    request<TravelActionResponse>("/api/travel/start", {
      method: "POST",
      body: JSON.stringify({ mode, destination }),
    }),
  completeTravel: () =>
    request<TravelActionResponse>("/api/travel/complete", {
      method: "POST",
    }),
  switchMetroLine: (line_index: number) =>
    request<Player>("/api/travel/metro-line", {
      method: "POST",
      body: JSON.stringify({ line_index }),
    }),
  buyTicket: (item_key: string, quantity = 1) =>
    request<Player>("/api/travel/tickets/buy", {
      method: "POST",
      body: JSON.stringify({ item_key, quantity }),
    }),
  getNearbyPlayers: () => request<NearbyPlayer[]>("/api/travel/nearby"),
  getMapMarkers: () => request<MapMarkers>("/api/travel/map-markers"),

  // Economy
  getShops: () => request<ShopInfo[]>("/api/economy/shops"),
  buyFromShop: (shop_key: string, item_key: string, quantity = 1) =>
    request<ActionResultResponse>("/api/economy/shops/buy", {
      method: "POST",
      body: JSON.stringify({ shop_key, item_key, quantity }),
    }),
  getOscar: () => request<OscarOverview>("/api/economy/oscar"),
  buyOscar: (item_key: string) =>
    request<ActionResultResponse>("/api/economy/oscar/buy", {
      method: "POST",
      body: JSON.stringify({ item_key }),
    }),
  sellToState: (item_key: string, quantity = 1) =>
    request<ActionResultResponse>("/api/economy/sell-state", {
      method: "POST",
      body: JSON.stringify({ item_key, quantity }),
    }),
  getMarket: () => request<MarketListingEntry[]>("/api/economy/market"),
  listOnMarket: (item_key: string, quantity: number, price: number) =>
    request<{ id: number; status: string; player: Player }>("/api/economy/market/list", {
      method: "POST",
      body: JSON.stringify({ item_key, quantity, price }),
    }),
  buyFromMarket: (listing_id: number) =>
    request<ActionResultResponse>(`/api/economy/market/${listing_id}/buy`, {
      method: "POST",
    }),
  getCrypto: () => request<CryptoOverviewEntry[]>("/api/economy/crypto"),
  tradeCrypto: (crypto_key: string, side: "buy" | "sell", quantity = 1) =>
    request<ActionResultResponse>("/api/economy/crypto/trade", {
      method: "POST",
      body: JSON.stringify({ crypto_key, side, quantity }),
    }),
  donateBank: (amount: number) =>
    request<ActionResultResponse>("/api/economy/bank/donate", {
      method: "POST",
      body: JSON.stringify({ amount }),
    }),
  robBank: () =>
    request<ActionResultResponse>("/api/economy/bank/rob", {
      method: "POST",
    }),

  // Activities & Minigames
  getActivitiesStatus: () => request<ActivitiesStatus>("/api/activities/status"),
  milkCow: () =>
    request<ActionResultResponse>("/api/activities/farm/milk", { method: "POST" }),
  goMining: () =>
    request<ActionResultResponse>("/api/activities/mine", { method: "POST" }),
  processResources: () =>
    request<ActionResultResponse>("/api/activities/process", { method: "POST" }),
  goFishing: () =>
    request<ActionResultResponse>("/api/activities/fish", { method: "POST" }),
  fishCast: () =>
    request<FishCastResponse>("/api/activities/fish/cast", { method: "POST" }),
  fishPull: (cast_token: string, timed_out = false) =>
    request<FishPullResponse>("/api/activities/fish/pull", {
      method: "POST",
      body: JSON.stringify({ cast_token, timed_out }),
    }),
  startOwlpizza: () =>
    request<ActionResultResponse>("/api/activities/owlpizza/start", {
      method: "POST",
    }),
  startQuiz: (game: "gears" | "math" | "geo") =>
    request<QuizChallenge>("/api/activities/quiz/start", {
      method: "POST",
      body: JSON.stringify({ game }),
    }),
  answerQuiz: (token: string, answer: string) =>
    request<QuizAnswerResponse>("/api/activities/quiz/answer", {
      method: "POST",
      body: JSON.stringify({ token, answer }),
    }),
  openLootbox: () =>
    request<ActionResultResponse>("/api/activities/lootbox/open", {
      method: "POST",
    }),
  spinCasino: () =>
    request<CasinoSpinResponse>("/api/activities/casino/spin", { method: "POST" }),
  visitLocation: (location_key: string) =>
    request<ActionResultResponse>(`/api/activities/visit/${location_key}`, {
      method: "POST",
    }),

  // Life, Home, Quests & Arena
  getLifeFeed: () => request<LifeFeedResponse>("/api/life/feed"),
  exploreStreet: () =>
    request<ActionResultResponse>("/api/life/explore", { method: "POST" }),
  claimQuest: (quest_key: string) =>
    request<ActionResultResponse>(`/api/life/quests/${quest_key}/claim`, {
      method: "POST",
    }),
  getHome: () => request<HomeInfo>("/api/life/home"),
  buildHome: (payment_mode: "cash" | "materials") =>
    request<{ player: Player; home: HomeInfo; events: string[] }>("/api/life/home/build", {
      method: "POST",
      body: JSON.stringify({ payment_mode }),
    }),
  restHome: () =>
    request<{ player: Player; home: HomeInfo; events: string[] }>("/api/life/home/rest", {
      method: "POST",
    }),
  cookHome: (recipe_key: string) =>
    request<{ player: Player; home: HomeInfo; events: string[] }>("/api/life/home/cook", {
      method: "POST",
      body: JSON.stringify({ recipe_key }),
    }),
  buyHomeDecor: (decor_key: string, payment_mode: "cash" | "materials") =>
    request<{ player: Player; home: HomeInfo; events: string[] }>("/api/life/home/decor", {
      method: "POST",
      body: JSON.stringify({ decor_key, payment_mode }),
    }),
  getWeeklyPass: () => request<WeeklyPassOverview>("/api/life/pass"),
  claimWeeklyPassTier: (tier: number) =>
    request<{ player: Player; pass_info: WeeklyPassOverview; events: string[] }>(
      `/api/life/pass/claim/${tier}`,
      { method: "POST" }
    ),
  getArena: () => request<ArenaStatus>("/api/life/arena"),
  fightArena: (opponent_key: string, stance: "strike" | "guard" | "trick") =>
    request<{
      player: Player;
      result: { won: boolean; medal: string | null };
      arena: ArenaStatus;
      events: string[];
    }>("/api/life/arena/fight", {
      method: "POST",
      body: JSON.stringify({ opponent_key, stance }),
    }),
  getArenaTower: () => request<TowerOverview>("/api/life/arena/tower"),
  startArenaTower: () =>
    request<{ player: Player; tower: TowerOverview; events: string[] }>(
      "/api/life/arena/tower/start",
      { method: "POST" }
    ),
  playArenaTowerTurn: (move: CombatMove) =>
    request<{ player: Player; tower: TowerOverview; events: string[] }>(
      "/api/life/arena/tower/turn",
      { method: "POST", body: JSON.stringify({ move }) }
    ),
  getArenaTowerLeaderboard: () =>
    request<TowerLeaderEntry[]>("/api/life/arena/tower/leaderboard"),
  getArenaTowerSeasons: () =>
    request<TowerSeasonHistoryEntry[]>("/api/life/arena/tower/seasons"),

  // Social & P2P Interactions
  inspectPlayer: (targetId: number) =>
    request<PublicPlayerCard>(`/api/social/player/${targetId}`),
  searchPlayers: (q: string) =>
    request<PlayerSearchHit[]>(`/api/social/search?q=${encodeURIComponent(q)}`),
  transferMoney: (target_id: number, amount: number) =>
    request<ActionResultResponse>("/api/social/transfer", {
      method: "POST",
      body: JSON.stringify({ target_id, amount }),
    }),
  giftItem: (target_id: number, item_key: string, quantity = 1) =>
    request<ActionResultResponse>("/api/social/gift", {
      method: "POST",
      body: JSON.stringify({ target_id, item_key, quantity }),
    }),
  healPlayer: (target_id: number) =>
    request<ActionResultResponse>("/api/social/heal", {
      method: "POST",
      body: JSON.stringify({ target_id }),
    }),
  attackPlayer: (target_id: number, weapon_key: "gun" | "poison") =>
    request<ActionResultResponse>("/api/social/attack", {
      method: "POST",
      body: JSON.stringify({ target_id, weapon_key }),
    }),
  getReferrals: () => request<ReferralsInfo>("/api/social/referrals"),
  getDuels: () => request<DuelsFeed>("/api/social/duels"),
  challengeDuel: (target_id: number, stake = 0) =>
    request<{ player: Player; duel: StreetDuel; events: string[] }>(
      "/api/social/duels/challenge",
      { method: "POST", body: JSON.stringify({ target_id, stake }) }
    ),
  respondDuel: (duel_id: number, accept: boolean) =>
    request<{ player: Player; duel: StreetDuel; events: string[] }>(
      `/api/social/duels/${duel_id}/respond`,
      { method: "POST", body: JSON.stringify({ accept }) }
    ),
  submitDuelMove: (duel_id: number, move: CombatMove, force_timeout = false) =>
    request<{ player: Player; duel: StreetDuel; events: string[] }>(
      `/api/social/duels/${duel_id}/move`,
      { method: "POST", body: JSON.stringify({ move, force_timeout }) }
    ),

  // Clans
  listClans: (place?: string, address?: number, districtOnly = false) => {
    const params = new URLSearchParams();
    if (place) params.set("place", place);
    if (address) params.set("address", String(address));
    if (districtOnly) params.set("district_only", "true");
    const qs = params.toString();
    return request<ClanSummary[]>(`/api/clans/${qs ? `?${qs}` : ""}`);
  },
  getMyClan: () => request<ClanDetail | null>("/api/clans/mine"),
  getClanBattle: () => request<ClanBattleStandings>("/api/clans/battle"),
  claimClanGoal: (goalKey: string) =>
    request<{ player: Player; clan: ClanDetail; events: string[] }>(
      `/api/clans/goals/${goalKey}/claim`,
      { method: "POST" }
    ),
  getClan: (clanId: number) => request<ClanDetail | null>(`/api/clans/${clanId}`),
  createClan: (payload: { name: string; description: string; is_public: boolean }) =>
    request<{ player: Player; clan: ClanDetail; events: string[] }>("/api/clans/create", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  joinClan: (clanId: number) =>
    request<{ player: Player; clan: ClanDetail; events: string[] }>(`/api/clans/${clanId}/join`, {
      method: "POST",
    }),
  leaveClan: () =>
    request<ActionResultResponse>("/api/clans/leave", { method: "POST" }),
  donateClan: (amount: number) =>
    request<{ player: Player; clan: ClanDetail; events: string[] }>("/api/clans/donate", {
      method: "POST",
      body: JSON.stringify({ amount }),
    }),
  relocateClan: () =>
    request<{ player: Player; clan: ClanDetail; events: string[] }>("/api/clans/relocate", {
      method: "POST",
    }),
  buyClanAddon: (addonKey: string) =>
    request<{ player: Player; clan: ClanDetail; events: string[] }>(`/api/clans/addon/${addonKey}`, {
      method: "POST",
    }),
  buildClanBuilding: (buildingKey: string) =>
    request<{ player: Player; clan: ClanDetail; events: string[] }>(`/api/clans/buildings/${buildingKey}`, {
      method: "POST",
    }),
  distributeClanMail: () =>
    request<{ player: Player; clan: ClanDetail; events: string[] }>("/api/clans/mail/distribute", {
      method: "POST",
    }),
  buyClanStore: (item_key: "juice" | "fondue" | "pill") =>
    request<ActionResultResponse>("/api/clans/store/buy", {
      method: "POST",
      body: JSON.stringify({ item_key }),
    }),
  clanFarmAction: (action: "donate_cow" | "milk") =>
    request<{ player: Player; clan: ClanDetail; events: string[] }>("/api/clans/farm/action", {
      method: "POST",
      body: JSON.stringify({ action }),
    }),
  robClan: (clanId: number) =>
    request<ActionResultResponse>(`/api/clans/${clanId}/rob`, { method: "POST" }),
  clanPatrol: () =>
    request<{ player: Player; clan: ClanDetail; events: string[] }>("/api/clans/patrol", {
      method: "POST",
    }),
  upgradeClanBuilding: (buildingKey: string) =>
    request<{ player: Player; clan: ClanDetail; events: string[] }>(
      `/api/clans/buildings/${buildingKey}/upgrade`,
      { method: "POST" }
    ),
  sellClanBuilding: (buildingKey: string) =>
    request<{ player: Player; clan: ClanDetail; events: string[] }>(
      `/api/clans/buildings/${buildingKey}`,
      { method: "DELETE" }
    ),
  sellClanAddon: (addonKey: string) =>
    request<{ player: Player; clan: ClanDetail; events: string[] }>(
      `/api/clans/addon/${addonKey}`,
      { method: "DELETE" }
    ),
  withdrawClanMoney: (amount: number) =>
    request<{ player: Player; clan: ClanDetail; events: string[] }>("/api/clans/withdraw", {
      method: "POST",
      body: JSON.stringify({ amount }),
    }),
  editClanProfile: (payload: {
    name?: string;
    description?: string;
    invite_link?: string;
    clan_type?: "public" | "private";
    game_timeout?: number;
    photo_file_id?: string;
    clear_photo?: boolean;
  }) =>
    request<{ player: Player; clan: ClanDetail; events: string[] }>("/api/clans/profile", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  demolishClanHq: () =>
    request<{ player: Player; clan: ClanDetail; events: string[] }>("/api/clans/hq/demolish", {
      method: "POST",
    }),
  disbandClan: () =>
    request<ActionResultResponse>("/api/clans/mine", { method: "DELETE" }),
  toggleClanFilter: (filter_key: string, enabled: boolean) =>
    request<{ player: Player; clan: ClanDetail; events: string[] }>("/api/clans/filters", {
      method: "PATCH",
      body: JSON.stringify({ filter_key, enabled }),
    }),
  callClanMembers: () =>
    request<{ player: Player; clan: ClanDetail; events: string[] }>("/api/clans/call", {
      method: "POST",
    }),
  spinClanCasino: () =>
    request<{
      player: Player;
      clan: ClanDetail;
      spin: {
        dice_value: number;
        symbols: string[];
        total_win: number;
        jackpot: boolean;
        clan_tax: number;
        treasury_tax: number;
        cooldown_seconds: number;
      };
      events: string[];
    }>("/api/clans/casino/spin", { method: "POST" }),

  // Admin Panel (ADMIN_IDS only)
  adminGetOverview: () => request<AdminOverview>("/api/admin/overview"),
  adminListPlayers: (q = "", filter: "all" | "banned" | "imprisoned" | "dead" | "staff" = "all") =>
    request<AdminPlayerRow[]>(
      `/api/admin/players?q=${encodeURIComponent(q)}&filter=${encodeURIComponent(filter)}`
    ),
  adminGetPlayerDetail: (target_id: number) =>
    request<AdminPlayerDetail>(`/api/admin/players/${target_id}`),
  adminPreban: (telegram_id: number, banned = true) =>
    request<{ event: string; player: AdminPlayerRow }>("/api/admin/players/preban", {
      method: "POST",
      body: JSON.stringify({ telegram_id, banned }),
    }),
  adminAddBeta: (telegram_id: number, note?: string) =>
    request<{ created: boolean; event: string; beta: AdminOverview["beta"] }>("/api/admin/beta", {
      method: "POST",
      body: JSON.stringify({ telegram_id, note }),
    }),
  adminRemoveBeta: (target_id: number) =>
    request<{ removed: boolean; event: string; beta: AdminOverview["beta"] }>(
      `/api/admin/beta/${target_id}`,
      { method: "DELETE" }
    ),
  adminPlayerAction: (
    target_id: number,
    payload: {
      action:
        | "add_money"
        | "add_xp"
        | "restore"
        | "give_item"
        | "move_place"
        | "set_ban"
        | "set_fields"
        | "set_prison"
        | "reset_tower"
        | "delete_player";
      amount?: number;
      item_key?: string;
      place?: string;
      banned?: boolean;
      nickname?: string;
      bio?: string;
      balance?: number;
      health?: number;
      xp?: number;
      rank?: number;
      oscar_purchases?: number;
    }
  ) =>
    request<{ event: string; player?: AdminPlayerRow; deleted?: boolean }>(
      `/api/admin/players/${target_id}/action`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),
  adminListClans: () => request<AdminClanRow[]>("/api/admin/clans"),
  adminClanAction: (
    clan_id: number,
    payload: {
      action: "adjust_balance" | "rename" | "set_type" | "give_lootbox" | "disband";
      amount?: number;
      name?: string;
      clan_type?: "public" | "private";
    }
  ) =>
    request<{ event: string; disbanded?: boolean }>(`/api/admin/clans/${clan_id}/action`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  adminListMarket: () => request<AdminMarketRow[]>("/api/admin/market"),
  adminRemoveMarket: (listing_id: number) =>
    request<{ event: string }>(`/api/admin/market/${listing_id}`, { method: "DELETE" }),
  adminWorldAction: (payload: {
    action:
      | "adjust_treasury"
      | "refill_shop24"
      | "tick_world"
      | "set_weather"
      | "set_limited_stock"
      | "set_crypto"
      | "broadcast"
      | "set_city_event"
      | "finish_tower_season"
      | "finish_clan_battle"
      | "draw_lottery";
    amount?: number;
    weather_code?: number;
    item_key?: string;
    crypto_key?: string;
    event_key?: string | null;
    message?: string;
  }) =>
    request<{ event: string }>("/api/admin/world/action", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getStory: () => request<StoryState>("/api/story"),
  advanceStory: (step_key: string, choice_id: string) =>
    request<{ player: Player; story: StoryState; events: string[]; npc_reply: string }>(
      "/api/story/advance",
      { method: "POST", body: JSON.stringify({ step_key, choice_id }) }
    ),
  completeSideCase: (case_key: string, choice_id: string) =>
    request<{ player: Player; story: StoryState; events: string[]; npc_reply: string }>(
      "/api/story/side-case",
      { method: "POST", body: JSON.stringify({ case_key, choice_id }) }
    ),
  claimStoryContract: (contract_key: string) =>
    request<{ player: Player; story: StoryState; events: string[]; npc_reply: string }>(
      "/api/story/contract",
      { method: "POST", body: JSON.stringify({ contract_key }) }
    ),

  // Branching encounters, Dice, Mine Grid & District Kiosks
  startEncounter: () =>
    request<{ encounter: StreetEncounter }>("/api/content/encounter/start", {
      method: "POST",
    }),
  resolveEncounter: (choice_id: string) =>
    request<{ player: Player; outcome: string; events: string[] }>(
      "/api/content/encounter/resolve",
      { method: "POST", body: JSON.stringify({ choice_id }) }
    ),
  getDice: () => request<DiceGameState>("/api/content/dice"),
  startDice: (stake: 5 | 15 | 30) =>
    request<{ player: Player; state: DiceGameState; events: string[] }>(
      "/api/content/dice/start",
      { method: "POST", body: JSON.stringify({ stake }) }
    ),
  rollDice: () =>
    request<{ player: Player; state: DiceGameState; events: string[] }>(
      "/api/content/dice/roll",
      { method: "POST" }
    ),
  cashoutDice: () =>
    request<{ player: Player; state: DiceGameState; events: string[] }>(
      "/api/content/dice/cashout",
      { method: "POST" }
    ),
  getMineGrid: () => request<MineGridState>("/api/content/mine-grid"),
  startMineGrid: () =>
    request<{ player: Player; state: MineGridState; events: string[] }>(
      "/api/content/mine-grid/start",
      { method: "POST" }
    ),
  digMineTile: (tile_index: number) =>
    request<{ player: Player; state: MineGridState; events: string[] }>(
      "/api/content/mine-grid/dig",
      { method: "POST", body: JSON.stringify({ tile_index }) }
    ),
  cashoutMineGrid: () =>
    request<{ player: Player; state: MineGridState; events: string[] }>(
      "/api/content/mine-grid/cashout",
      { method: "POST" }
    ),
  getBusiness: () => request<BusinessInfo>("/api/content/business"),
  buyBusiness: (business_type?: string) =>
    request<{ player: Player; business: BusinessInfo; events: string[] }>(
      "/api/content/business/buy",
      { method: "POST", body: JSON.stringify({ business_type }) }
    ),
  collectBusiness: () =>
    request<{ player: Player; business: BusinessInfo; events: string[] }>(
      "/api/content/business/collect",
      { method: "POST" }
    ),

  // Live Chat, Friends, Direct Trade, Titles, Pets, Garage, Conveyor, Fish Journal & Arc 2
  getChat: (channel: "global" | "local") =>
    request<ChatMsg[]>(`/api/plus/chat?channel=${channel}`),
  sendChat: (channel: "global" | "local", text: string) =>
    request<ChatMsg>("/api/plus/chat", {
      method: "POST",
      body: JSON.stringify({ channel, text }),
    }),
  getTitles: () => request<TitlesOverview>("/api/plus/titles"),
  setTitles: (payload: { title_key?: string; frame_key?: string; mood_status?: string }) =>
    request<{ player: Player; titles: TitlesOverview; events: string[] }>("/api/plus/titles", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getFriends: () => request<FriendEntry[]>("/api/plus/friends"),
  addFriend: (target_id: number) =>
    request<{ friends: FriendEntry[]; events: string[] }>("/api/plus/friends", {
      method: "POST",
      body: JSON.stringify({ target_id }),
    }),
  removeFriend: (target_id: number) =>
    request<{ friends: FriendEntry[]; events: string[] }>(`/api/plus/friends/${target_id}`, {
      method: "DELETE",
    }),
  getTrades: () => request<DirectTradeEntry[]>("/api/plus/trades"),
  offerTrade: (payload: {
    target_id: number;
    offer_item_key?: string;
    offer_item_qty?: number;
    offer_cash?: number;
    request_item_key?: string;
    request_item_qty?: number;
    request_cash?: number;
  }) =>
    request<{ trades: DirectTradeEntry[]; events: string[] }>("/api/plus/trades", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  respondTrade: (trade_id: number, accept: boolean) =>
    request<{ player: Player; trades: DirectTradeEntry[]; events: string[] }>(
      `/api/plus/trades/${trade_id}/respond`,
      { method: "POST", body: JSON.stringify({ accept }) }
    ),
  getPet: () => request<PetInfo>("/api/plus/pet"),
  adoptPet: (pet_key: string, custom_name = "") =>
    request<{ player: Player; pet: PetInfo; events: string[] }>("/api/plus/pet/adopt", {
      method: "POST",
      body: JSON.stringify({ pet_key, custom_name }),
    }),
  feedPet: (item_key: string) =>
    request<{ player: Player; pet: PetInfo; events: string[] }>("/api/plus/pet/feed", {
      method: "POST",
      body: JSON.stringify({ item_key }),
    }),
  getGarage: () => request<GarageInfo>("/api/plus/garage"),
  garageAction: (action: "select" | "upgrade", car_key?: string) =>
    request<{ player: Player; garage: GarageInfo; events: string[] }>("/api/plus/garage/action", {
      method: "POST",
      body: JSON.stringify({ action, car_key }),
    }),
  runTaxiGig: () =>
    request<{ player: Player; garage: GarageInfo; events: string[] }>("/api/plus/garage/ride", {
      method: "POST",
    }),
  startConveyor: () =>
    request<{ sequence: string[]; parts: string[]; time_limit_sec: number }>(
      "/api/plus/conveyor/start",
      { method: "POST" }
    ),
  finishConveyor: (answers: string[]) =>
    request<{ player: Player; result: { correct: number; total: number; payout: number }; events: string[] }>(
      "/api/plus/conveyor/finish",
      { method: "POST", body: JSON.stringify({ answers }) }
    ),
  getFishJournal: () => request<FishJournalInfo>("/api/plus/fish-journal"),
  claimFishMilestone: (count_req: number) =>
    request<{ player: Player; journal: FishJournalInfo; events: string[] }>(
      `/api/plus/fish-journal/claim/${count_req}`,
      { method: "POST" }
    ),
  getArc2: () => request<Arc2State>("/api/plus/arc2"),
  advanceArc2: (step_key: string, choice_id: string) =>
    request<{ player: Player; arc2: Arc2State; events: string[]; npc_reply: string }>(
      "/api/plus/arc2/advance",
      { method: "POST", body: JSON.stringify({ step_key, choice_id }) }
    ),

  // Golden Ticket 19:45 club, 7-day streak, newbie guide, NPC orders & multi-leaderboard
  getPass1945: () => request<Pass1945Info>("/api/club/pass-1945"),
  buyPass1945: () =>
    request<{ player: Player; club: Pass1945Info; events: string[] }>("/api/club/pass-1945/buy", {
      method: "POST",
    }),
  getDailyStreak: () => request<DailyStreakInfo>("/api/club/streak"),
  claimDailyStreak: () =>
    request<{ player: Player; streak: DailyStreakInfo; events: string[] }>(
      "/api/club/streak/claim",
      { method: "POST" }
    ),
  getOnboarding: () => request<OnboardingGuide>("/api/club/onboarding"),
  claimOnboarding: () =>
    request<{ player: Player; guide: OnboardingGuide; events: string[] }>(
      "/api/club/onboarding/claim",
      { method: "POST" }
    ),
  getCityOrders: () => request<CityOrderItem[]>("/api/club/orders"),
  claimCityOrder: (order_key: string) =>
    request<{ player: Player; orders: CityOrderItem[]; events: string[] }>(
      `/api/club/orders/${order_key}/claim`,
      { method: "POST" }
    ),
  getMultiLeaderboard: (category: LeaderboardCategory) =>
    request<MultiLeaderRow[]>(`/api/club/leaderboard?category=${encodeURIComponent(category)}`),

  // Fun content: 'ЖивоПост' rumors & daily poll, 'Терминал 19:45', and Hidden Caches
  getRumors: () => request<RumorsFeed>("/api/fun/rumors"),
  postRumor: (text: string, is_anonymous = false) =>
    request<{ player: Player; feed: RumorsFeed; events: string[] }>("/api/fun/rumors", {
      method: "POST",
      body: JSON.stringify({ text, is_anonymous }),
    }),
  likeRumor: (post_id: number) =>
    request<RumorsFeed>(`/api/fun/rumors/${post_id}/like`, { method: "POST" }),
  votePoll: (option_idx: number) =>
    request<{ player: Player; feed: RumorsFeed; events: string[] }>("/api/fun/poll/vote", {
      method: "POST",
      body: JSON.stringify({ option_idx }),
    }),
  getTerminal: () => request<TerminalState>("/api/fun/terminal"),
  startTerminal: () =>
    request<{ player: Player; state: TerminalState; events: string[] }>("/api/fun/terminal/start", {
      method: "POST",
    }),
  guessTerminal: (code: string) =>
    request<{ player: Player; state: TerminalState; events: string[] }>("/api/fun/terminal/guess", {
      method: "POST",
      body: JSON.stringify({ code }),
    }),
  getCaches: () => request<DailyCacheItem[]>("/api/fun/caches"),
  claimCache: (idx: number) =>
    request<{ player: Player; caches: DailyCacheItem[]; events: string[] }>(
      `/api/fun/caches/${idx}/claim`,
      { method: "POST" }
    ),

  // Mega pack: Raid Boss, Black Market, Blackjack 21, Memory, Careers, Garden, Lottery & Arc 3
  getRaidBoss: () => request<RaidBossInfo>("/api/mega/raid"),
  attackRaidBoss: (move: CombatMove) =>
    request<{ player: Player; raid: RaidBossInfo; events: string[] }>("/api/mega/raid/attack", {
      method: "POST",
      body: JSON.stringify({ move }),
    }),
  getBlackMarket: () => request<BlackMarketInfo>("/api/mega/black-market"),
  buyBlackMarketDeal: (slot: number) =>
    request<{ player: Player; market: BlackMarketInfo; events: string[] }>(
      `/api/mega/black-market/buy/${slot}`,
      { method: "POST" }
    ),
  sellHotDemand: (qty = 1) =>
    request<{ player: Player; market: BlackMarketInfo; events: string[] }>(
      "/api/mega/black-market/sell-hot",
      { method: "POST", body: JSON.stringify({ qty }) }
    ),
  getBlackjack: () => request<BlackjackState>("/api/mega/blackjack"),
  startBlackjack: (stake: 5 | 15 | 30) =>
    request<{ player: Player; state: BlackjackState; events: string[] }>(
      "/api/mega/blackjack/start",
      { method: "POST", body: JSON.stringify({ stake }) }
    ),
  actionBlackjack: (action: "hit" | "stand" | "double") =>
    request<{ player: Player; state: BlackjackState; events: string[] }>(
      "/api/mega/blackjack/action",
      { method: "POST", body: JSON.stringify({ action }) }
    ),
  getMemory: () => request<MemoryState>("/api/mega/memory"),
  startMemory: () =>
    request<{ player: Player; state: MemoryState; events: string[] }>("/api/mega/memory/start", {
      method: "POST",
    }),
  flipMemory: (idx: number) =>
    request<{ player: Player; state: MemoryState; events: string[] }>("/api/mega/memory/flip", {
      method: "POST",
      body: JSON.stringify({ idx }),
    }),
  getCareer: () => request<CareerInfo>("/api/mega/career"),
  selectCareer: (career_key: string) =>
    request<{ player: Player; career: CareerInfo; events: string[] }>("/api/mega/career/select", {
      method: "POST",
      body: JSON.stringify({ career_key }),
    }),
  doCareerShift: () =>
    request<{ player: Player; career: CareerInfo; events: string[] }>("/api/mega/career/shift", {
      method: "POST",
    }),
  getGarden: () => request<GardenInfo>("/api/mega/garden"),
  plantBed: (bed_idx: number, crop_key: string) =>
    request<{ player: Player; garden: GardenInfo; events: string[] }>("/api/mega/garden/plant", {
      method: "POST",
      body: JSON.stringify({ bed_idx, crop_key }),
    }),
  harvestBed: (idx: number) =>
    request<{ player: Player; garden: GardenInfo; events: string[] }>("/api/mega/garden/harvest", {
      method: "POST",
      body: JSON.stringify({ idx }),
    }),
  brewBuffMeal: (meal_key: string) =>
    request<{ player: Player; garden: GardenInfo; events: string[] }>("/api/mega/garden/brew", {
      method: "POST",
      body: JSON.stringify({ meal_key }),
    }),
  getLottery: () => request<LotteryInfo>("/api/mega/lottery"),
  buyLotteryTicket: () =>
    request<{ player: Player; lottery: LotteryInfo; events: string[] }>("/api/mega/lottery/buy", {
      method: "POST",
    }),
  getArc3: () => request<Arc2State>("/api/mega/arc3"),
  advanceArc3: (step_key: string, choice_id: string) =>
    request<{ player: Player; arc3: Arc2State; events: string[]; npc_reply: string }>(
      "/api/mega/arc3/advance",
      { method: "POST", body: JSON.stringify({ step_key, choice_id }) }
    ),
  getBounties: () => request<BountyBoard>("/api/mega/bounties"),
  createBounty: (item_key: string, qty: number, reward_cash: number) =>
    request<{ player: Player; bounties: BountyBoard; events: string[] }>("/api/mega/bounties", {
      method: "POST",
      body: JSON.stringify({ item_key, qty, reward_cash }),
    }),
  fulfillBounty: (bounty_id: number) =>
    request<{ player: Player; bounties: BountyBoard; events: string[] }>(
      `/api/mega/bounties/${bounty_id}/fulfill`,
      { method: "POST" }
    ),
  cancelBounty: (bounty_id: number) =>
    request<{ player: Player; bounties: BountyBoard; events: string[] }>(
      `/api/mega/bounties/${bounty_id}/cancel`,
      { method: "POST" }
    ),
  getGear: () => request<GearOverview>("/api/mega/gear"),
  equipGear: (slot: "tool" | "charm", item_key: string | null) =>
    request<{ player: Player; gear: GearOverview; events: string[] }>("/api/mega/gear/equip", {
      method: "POST",
      body: JSON.stringify({ slot, item_key }),
    }),
  getExpressRace: () => request<ExpressRaceInfo>("/api/mega/express-race"),
};
