export interface Player {
  telegram_id: number;
  nickname: string;
  bio: string;
  race: string;
  mask_item_key: string | null;
  photo_file_id?: string | null;
  display_emoji: string;
  profile_type: "public" | "private";
  nonick_cmds: boolean;
  balance: number;
  health: number;
  level: number;
  xp: number;
  current_level_xp: number;
  next_level_xp: number | null;
  is_dead: boolean;
  is_imprisoned: boolean;
  prison_seconds_left: number;
  oscar_purchases: number;
  current_place: string;
  metro_line: number;
  travel_destination: string | null;
  travel_transport: string | null;
  travel_finishes_at: string | null;
  delivery_place: string | null;
  delivery_deadline_at: string | null;
  prison_until: string | null;
  clan_id: number | null;
  rank: number;
  is_ready: boolean;
  notifications_enabled?: boolean;
  inviter_id?: number | null;
  last_seen_at?: string | null;
  created_at?: string | null;
  total_jackpots: number;
  gears_today: number;
  tower_floor?: number;
  tower_best_floor?: number;
  tower_hp?: number;
  tower_run_wins?: number;
  duel_wins?: number;
  duel_losses?: number;
  story_ending_key?: string | null;
  story_title?: string | null;
  story_perk_label?: string | null;
  showcase_items?: string[];
  title_key?: string | null;
  frame_key?: string | null;
  mood_status?: string | null;
  pass_1945_active?: boolean;
  pass_1945_until?: string | null;
  login_streak?: number;
  active_buff_key?: string | null;
  active_buff_label?: string | null;
  active_buff_until?: string | null;
  gear_tool_key?: string | null;
  gear_charm_key?: string | null;
  is_admin?: boolean;
}

export interface AuthMeResponse {
  registered: boolean;
  telegram_id: number;
  telegram_name: string;
  player: Player | null;
  bot_username?: string | null;
  is_admin?: boolean;
}

export interface BootstrapResponse extends AuthMeResponse {
  meta_version: string;
  world_state?: WorldState;
  inventory?: InventoryEntry[];
  travel_options?: TravelOptionsResponse;
  nearby_players?: NearbyPlayer[];
  shops?: ShopInfo[];
  activities_status?: ActivitiesStatus;
  life_feed?: LifeFeedResponse;
  local_clans?: ClanSummary[];
  duels?: DuelsFeed;
  story?: StoryState;
  weekly_pass?: WeeklyPassOverview;
  onboarding?: OnboardingGuide;
  streak?: DailyStreakInfo;
  pet_badge?: { emoji: string; name: string } | null;
  pending_trades_count?: number;
  raid_boss?: RaidBossInfo;
}

export interface InventoryEntry {
  item_key: string;
  quantity: number;
  ru_name: string;
  emoji: string;
  type: string | null;
  type_param?: number | null;
  cost: number;
  description: string | null;
  limited_stock_left?: number | null;
}

export interface AchievementEntry {
  key: string;
  ru_name: string;
  description: string;
  category: string;
  money_reward: number;
  xp_reward: number;
  special_reward: string | null;
  completion_progress: number;
  progress: number;
  unlocked: boolean;
  unlocked_at: string | null;
}

export interface LeaderboardEntry {
  telegram_id: number;
  nickname: string;
  race: string;
  photo_file_id?: string | null;
  display_emoji: string;
  balance: number;
  level: number;
}

export interface PlayerSearchHit {
  telegram_id: number;
  nickname: string;
  race: string;
  display_emoji: string;
  photo_file_id?: string | null;
  level: number;
  same_place: boolean;
}

export interface RaceDef {
  emoji: string;
  key: string;
  ru_name: string;
  image_url: string;
  perk_title: string;
  perk_desc: string;
  lore: string;
}

export interface LocationDef {
  key: string;
  name: string;
  description: string;
  place: string;
  category: string;
}

export interface WorldMeta {
  races: RaceDef[];
  locations: LocationDef[];
  city_stations: string[];
  metro_lines: { index: number; name: string; stations: string[] }[];
  regtrain_stations: { place: string; station: string }[];
  village_bus_stations: string[];
  autostations: string[];
  express_train_stations: { place: string; station: string }[];
  tram_route: string[];
  walk_links: { from_place: string; to_place: string; duration_seconds: number }[];
  transport_costs: Record<string, number>;
  level_thresholds: number[];
  level_descriptions: Record<string, string>;
}

export interface WeatherDay {
  day: number;
  code: number;
  emoji: string;
  label: string;
}

export interface CityEventInfo {
  key: string;
  title: string;
  short_desc: string;
  bonus_tag: string;
  icon_key: string;
  accent: "sky" | "gold" | "mint" | "red";
  seconds_left?: number;
  is_override?: boolean;
}

export interface WorldState {
  treasury: number;
  weather_code: string;
  weather_today: WeatherDay;
  weather_forecast: WeatherDay[];
  limited_stock: Record<string, number>;
  next_restock_seconds?: number;
  next_crypto_seconds?: number;
  market_sell_coef?: number;
  seasonal_mode?: string;
  active_event?: CityEventInfo;
  available_events?: CityEventInfo[];
  crypto_rates: {
    crypto_key: string;
    current_value: number;
    prev_value: number | null;
    history: number[];
  }[];
}

export interface TicketInfo {
  key: string;
  ru_name: string;
  emoji: string;
  cost: number;
  owned: number;
}

export interface TravelDestination {
  place: string;
  label: string;
  duration_seconds: number;
  cost: number;
  stops?: number;
}

export interface TransportModeOption {
  mode: string;
  title: string;
  emoji: string;
  ticket_key: string | null;
  ticket_count: number;
  flat_cost: number | null;
  locked_reason: string | null;
  current_line?: number;
  current_line_name?: string;
  line_is_citylines?: boolean;
  route_stops?: string[];
  transfers?: { line_index: number; name: string }[];
  destinations: TravelDestination[];
}

export interface TravelOptionsResponse {
  current_place: string;
  metro_line: number;
  tickets: TicketInfo[];
  modes: TransportModeOption[];
}

export interface TravelActionResponse {
  player: Player;
  crashed: boolean;
  events: string[];
}

export interface NearbyPlayer {
  telegram_id: number;
  nickname: string;
  race: string;
  display_emoji: string;
  level: number;
}

export interface ShopItemInfo {
  key: string;
  ru_name: string;
  emoji: string;
  cost: number;
  description: string | null;
  type: string | null;
  type_param?: number | null;
  stock: number | null;
  owned: number;
}

export interface ShopInfo {
  key: string;
  name: string;
  emoji: string;
  description: string;
  accessible: boolean;
  locked_reason: string | null;
  places: string[];
  items: ShopItemInfo[];
}

export interface OscarOverview {
  at_location: boolean;
  oscar_purchases: number;
  tiers: {
    tier: string;
    ru_name: string;
    required_purchases: number;
    unlocked: boolean;
    owned_resource: number;
    items: {
      key: string;
      ru_name: string;
      emoji: string;
      description: string | null;
      resource_key: string;
      resource_name: string;
      resource_cost: number;
    }[];
  }[];
}

export interface MarketListingEntry {
  id: number;
  seller_id: number;
  seller_name: string;
  seller_emoji: string;
  item_key: string;
  ru_name: string;
  emoji: string;
  quantity: number;
  price: number;
  created_at: string;
}

export interface CryptoOverviewEntry {
  crypto_key: string;
  ru_name: string;
  emoji: string;
  current_value: number;
  prev_value: number | null;
  change_pct: number;
  history: number[];
  owned: number;
}

export interface ActionResultResponse {
  player: Player;
  events: string[];
  treasury?: number | null;
}

export interface ActivitiesStatus {
  current_place: string;
  gears_today: number;
  gears_limit: number;
  inventory_counts: Record<string, number>;
  cooldowns: Record<string, number>;
  delivery: {
    place: string | null;
    deadline_at: string | null;
  };
}

export interface QuizChallenge {
  game: string;
  token: string;
  question: string;
  options: { value: string; label: string }[];
  duration_seconds: number;
  expires_at: string;
  reward_text: string;
}

export interface QuizAnswerResponse {
  player: Player;
  correct: boolean;
  events: string[];
}

export interface CasinoSpinResponse {
  player: Player;
  spin: { roll: number; prize: number; jackpot: boolean };
  events: string[];
}

export interface DailyQuest {
  key: string;
  title: string;
  description: string;
  progress: number;
  target: number;
  completed: boolean;
  claimed: boolean;
  reward_money: number;
  reward_xp: number;
  reward_item: string | null;
}

export interface HomeRecipeIngredient {
  item_key: string;
  ru_name: string;
  emoji: string;
  need: number;
  have: number;
}

export interface HomeRecipe {
  key: string;
  title: string;
  desc: string;
  output_emoji: string;
  output_name: string;
  output_qty: number;
  ingredients: HomeRecipeIngredient[];
  can_cook: boolean;
}

export interface HomeInfo {
  owned: boolean;
  district: string | null;
  address: number | null;
  level: number;
  level_name: string;
  at_home: boolean;
  rest_cooldown: number;
  rest_hp: number;
  rest_interval_minutes?: number;
  next_tier: {
    name: string;
    rest_hp: number;
    cash_cost: number;
    materials: Record<string, number>;
  } | null;
  materials_owned: Record<string, number>;
  decor?: {
    key: string;
    name: string;
    perk: string;
    cash_cost: number;
    materials: Record<string, number>;
    owned: boolean;
  }[];
  recipes: HomeRecipe[];
}

export interface LifeEventEntry {
  id: number;
  is_global: boolean;
  category: string;
  text: string;
  created_at: string;
}

export interface LifeFeedResponse {
  greeting: string;
  dispatch: string;
  quests: DailyQuest[];
  home: HomeInfo;
  chronicle: LifeEventEntry[];
}

export interface ArenaChallenger {
  key: string;
  name: string;
  emoji: string;
  power: number;
  reward: number;
  xp: number;
  medal: string;
  desc: string;
}

export interface ArenaStatus {
  at_arena: boolean;
  cooldown: number;
  is_ready: boolean;
  bonuses: { gun: boolean; vest: boolean; ninja: boolean };
  challengers: ArenaChallenger[];
}

export interface PublicPlayerCard {
  telegram_id: number;
  nickname: string;
  race: string;
  photo_file_id?: string | null;
  display_emoji: string;
  profile_type: string;
  bio: string;
  level: number;
  xp: number;
  health: number;
  is_dead: boolean;
  is_imprisoned: boolean;
  is_in_transit?: boolean;
  balance: number | null;
  current_place: string | null;
  same_place: boolean;
  is_ready: boolean;
  rank: number;
  home_summary: string | null;
  clan_name: string | null;
  inviter_id?: number | null;
  inviter_nickname?: string | null;
  created_at: string;
  last_seen_at: string;
  duel_wins?: number;
  duel_losses?: number;
  tower_best_floor?: number;
  story_ending_key?: string | null;
  story_title?: string | null;
  story_perk_label?: string | null;
  showcase_items?: {
    item_key: string;
    ru_name: string;
    emoji: string;
    type: string | null;
  }[];
  title_key?: string | null;
  frame_key?: string | null;
  mood_status?: string | null;
  pet_summary?: string | null;
  pass_1945_active?: boolean;
}

export interface ReferralsInfo {
  telegram_id: number;
  start_param: string;
  invited_count: number;
  invited: {
    telegram_id: number;
    nickname: string;
    race: string;
    level: number;
    created_at: string;
  }[];
}

export interface ClanSummary {
  clan_id: number;
  name: string;
  clan_type: string;
  balance: number;
  owner_id: number | null;
  hq_place: string | null;
  address: number | null;
  description: string | null;
  member_count: number;
  addon_location: boolean;
  addon_gameclub: boolean;
}

export interface ClanDetail {
  clan_id: number;
  name: string;
  clan_type: string;
  balance: number;
  owner_id: number | null;
  is_owner: boolean;
  is_member: boolean;
  hq_place: string | null;
  address: number | null;
  description: string | null;
  invite_link?: string | null;
  photo_file_id?: string | null;
  cows: number;
  addon_location: boolean;
  addon_gameclub: boolean;
  game_timeout?: number;
  withdraw_ready_in?: number;
  lootbox_ready_in?: number;
  weekly?: {
    week_key: string;
    seconds_left: number;
    points: number;
    goals: {
      key: string;
      title: string;
      desc: string;
      target: number;
      progress: number;
      completed: boolean;
      claimed_by_me: boolean;
      claimed_count: number;
      member_cash: number;
      member_xp: number;
      clan_cash: number;
    }[];
  };
  filters?: Record<string, boolean>;
  filter_labels?: Record<string, string>;
  buildings: {
    key: string;
    name: string;
    description: string;
    cost: number;
    built: boolean;
    level: number;
    max_level?: number;
    admins_only?: boolean;
    upgrade_cost?: number | null;
    sell_refund?: number;
  }[];
  members: {
    telegram_id: number;
    nickname: string;
    race: string;
    level: number;
    balance: number | null;
  }[];
}

export interface RadioBroadcast {
  has_radio: boolean;
  frequency: string;
  station_name: string;
  script: string;
  tts_script?: string;
  lines: string[];
  voices?: { key: "dmitry" | "svetlana"; label: string }[];
}

export interface FishCastResponse {
  cast_token: string;
  bite_delay_ms: number;
  window_ms: number;
}

export interface FishPullResponse {
  player: Player;
  caught: boolean;
  events: string[];
}

export interface AdminPlayerRow {
  telegram_id: number;
  nickname: string;
  bio?: string;
  race: string;
  balance: number;
  health: number;
  level: number;
  xp: number;
  current_place: string;
  rank: number;
  oscar_purchases?: number;
  is_banned: boolean;
  is_dead: boolean;
  is_imprisoned: boolean;
  prison_seconds_left: number;
  clan_id: number | null;
  tower_floor?: number;
  tower_best_floor?: number;
  duel_wins?: number;
  duel_losses?: number;
}

export interface AdminPlayerDetail {
  player: AdminPlayerRow;
  inventory: {
    item_key: string;
    quantity: number;
    ru_name: string;
    emoji: string;
  }[];
  home: string | null;
  clan_name: string | null;
}

export interface AdminClanRow {
  telegram_chat_id: number;
  name: string;
  clan_type: "public" | "private";
  balance: number;
  owner_id: number | null;
  hq_place: string | null;
  address: number | null;
  lootboxes: number;
  cows: number;
  members_count: number;
  buildings_count: number;
}

export interface AdminMarketRow {
  id: number;
  seller_id: number;
  seller_name: string;
  item_key: string;
  emoji: string;
  ru_name: string;
  quantity: number;
  price: number;
}

export interface AdminOverview {
  stats: {
    total_users: number;
    dead_users: number;
    imprisoned_users: number;
    banned_users: number;
    traveling_users: number;
    total_clans: number;
    total_market_listings?: number;
    total_duels?: number;
    treasury: number;
  };
  world: {
    weather_code: string;
    weather_today: { code: number; emoji: string; label: string };
    seasonal_mode: string;
    arena_season?: number;
    limited_stock: Record<string, number>;
    active_event?: CityEventInfo;
    available_events?: CityEventInfo[];
    crypto_rates?: {
      crypto_key: string;
      ru_name: string;
      current_value: number;
      prev_value: number | null;
    }[];
  };
  beta: {
    env_ids: number[];
    admin_ids: number[];
    db_entries: { telegram_id: number; added_by: number | null; note: string | null }[];
  };
  items_catalog: { key: string; ru_name: string; emoji: string; cost: number }[];
  places: string[];
  recent_events?: {
    id: number;
    user_id: number | null;
    category: string;
    text: string;
    created_at: string;
  }[];
}

export type CombatMove = "quick" | "heavy" | "guard" | "trick";

export interface TowerActiveRun {
  floor: number;
  round_num: number;
  enemy_name: string;
  enemy_emoji: string;
  enemy_race: string;
  enemy_title: string;
  enemy_style: string;
  enemy_style_hint: string;
  enemy_is_boss: boolean;
  enemy_hp: number;
  enemy_max_hp: number;
  enemy_atk: number;
  enemy_energy: number;
  player_hp: number;
  player_max_hp: number;
  player_energy: number;
  log: string[];
  player_race: string;
}

export interface TowerLeaderEntry {
  place: number;
  telegram_id: number;
  nickname: string;
  race: string;
  display_emoji: string;
  photo_file_id?: string | null;
  level: number;
  tower_best_floor: number;
  tower_floor: number;
}

export interface TowerMilestone {
  floor: number;
  title: string;
  reward_label: string;
  money: number;
  items: Record<string, number>;
  unlocked: boolean;
  claimed: boolean;
}

export interface TowerOverview {
  at_arena: boolean;
  arena_season?: number;
  tower_floor: number;
  tower_best_floor: number;
  tower_hp: number;
  tower_max_hp: number;
  tower_run_wins: number;
  next_reward_money: number;
  next_reward_xp: number;
  next_is_boss: boolean;
  event_bonus_active?: boolean;
  badges: string[];
  milestones?: TowerMilestone[];
  active_run: TowerActiveRun | null;
  leaderboard: TowerLeaderEntry[];
  season_history?: TowerSeasonHistoryEntry[];
  last_outcome?: "ongoing" | "won" | "lost";
  last_round_line?: string;
}

export interface TowerSeasonHistoryEntry {
  season: number;
  finished_at: string;
  winners: {
    place: number;
    telegram_id: number;
    nickname: string;
    race: string;
    best_floor: number;
    reward_cash: number;
  }[];
}

export interface MapMarkers {
  online_by_place: Record<string, number>;
  event_places: string[];
  event_key: string | null;
  story_places: string[];
  side_places: string[];
}

export interface ClanBattleStandings {
  week_key: string;
  seconds_left: number;
  prizes_note: string;
  standings: {
    place: number;
    clan_id: number;
    name: string;
    hq_place: string | null;
    member_count: number;
    points: number;
    patrols: number;
    tower_wins: number;
    city_work: number;
  }[];
  history?: {
    week_key: string;
    finished_at: string;
    winners: {
      place: number;
      clan_id: number;
      name: string;
      hq_place: string | null;
      points: number;
      reward_cash: number;
    }[];
  }[];
}

export interface WeeklyPassOverview {
  week_key: string;
  seconds_left: number;
  xp: number;
  max_xp: number;
  counters: Record<string, number>;
  tiers: {
    tier: number;
    xp_req: number;
    title: string;
    money: number;
    xp: number;
    items: Record<string, number>;
    reward_label: string;
    unlocked: boolean;
    claimed: boolean;
  }[];
}

export interface StreetDuelFighter {
  telegram_id: number;
  nickname: string;
  race: string;
  hp: number;
  max_hp: number;
  energy: number;
  moved: boolean;
}

export interface StreetDuel {
  id: number;
  place: string;
  stake: number;
  status: "pending" | "active" | "finished" | "declined" | "expired";
  round_num: number;
  winner_id: number | null;
  seconds_since_turn: number;
  can_force_timeout: boolean;
  log: string[];
  challenger: StreetDuelFighter;
  opponent: StreetDuelFighter;
}

export interface DuelsFeed {
  active: StreetDuel | null;
  recent: StreetDuel[];
}

export interface StoryNpc {
  key?: string;
  name: string;
  role: string;
  race: string;
  mask: string | null;
  sticker: string;
}

export interface StoryContract {
  key: string;
  title: string;
  scene_place: string;
  required_places: string[];
  required_place_label: string;
  narration: string;
  dialogue: string;
  hint: string;
  npc: StoryNpc;
  completed: boolean;
  can_complete: boolean;
}

export interface StoryChoice {
  id: string;
  label: string;
  hint: string;
  race_tag?: string | null;
  ending_key?: "people" | "shadow" | "destroy" | "secret" | null;
}

export interface StoryChapter {
  step_key: string;
  act: number;
  act_label: string;
  title: string;
  scene_place: string;
  required_places: string[];
  required_place_label: string;
  min_tower_best_floor: number;
  tokens_awarded: number;
  narration: string;
  dialogue: string;
  race_special: boolean;
  npc: StoryNpc;
  choices: StoryChoice[];
}

export interface StoryEnding {
  key: "people" | "shadow" | "destroy" | "secret";
  title: string;
  badge: string;
  summary: string;
  reward_label: string;
  perk_label?: string;
}

export interface StorySideCase {
  key: string;
  title: string;
  scene_place: string;
  required_places: string[];
  required_place_label: string;
  narration: string;
  dialogue: string;
  npc: StoryNpc;
  completed: boolean;
  can_complete: boolean;
  choices: StoryChoice[];
}

export interface StoryCompletedEntry {
  step_key: string;
  act_label: string;
  title: string;
  npc_name: string;
  choice_label: string;
  reply: string;
}

export interface StoryState {
  total_chapters: number;
  completed_count: number;
  tokens_found: number;
  tokens_total: number;
  is_finished: boolean;
  can_advance: boolean;
  block_reason: string | null;
  current_chapter: StoryChapter | null;
  ending: StoryEnding | null;
  completed_log: StoryCompletedEntry[];
  side_cases?: StorySideCase[];
  contracts?: StoryContract[];
}

export interface StreetEncounter {
  key: string;
  title: string;
  badge: string;
  emoji: string;
  text: string;
  choices: {
    id: string;
    label: string;
    hint: string;
    cost?: number;
    race_bonus?: string;
    race_label?: string;
  }[];
}

export interface DiceGameState {
  active: boolean;
  stake?: number;
  rolls?: number;
  bank?: number;
  last_dice?: number[];
  multiplier?: number;
  busted?: boolean;
  payout?: number;
}

export interface MineGridState {
  active: boolean;
  cells: string[];
  revealed_count?: number;
  cash_bank: number;
  items_bank: Record<string, number>;
  ended?: boolean;
  busted?: boolean;
}

export interface BusinessInfo {
  owned: boolean;
  business_type?: string;
  name?: string;
  emoji?: string;
  place?: string;
  level?: number;
  hourly_income?: number;
  pending_cash?: number;
  hours_ready?: number;
  total_earned?: number;
  upgrade_cost?: number | null;
  catalog: {
    key: string;
    name: string;
    emoji: string;
    cost: number;
    hourly_income: number;
    bonus_desc: string;
  }[];
}

export interface ChatMsg {
  id: number;
  channel: string;
  user_id: number;
  nickname: string;
  race: string;
  title_label: string | null;
  is_club?: boolean;
  text: string;
  created_at: string;
}

export interface FriendEntry {
  telegram_id: number;
  nickname: string;
  race: string;
  level: number;
  current_place: string | null;
  mood_status: string;
}

export interface DirectTradeEntry {
  id: number;
  sender_id: number;
  sender_name: string;
  receiver_id: number;
  receiver_name: string;
  offer_item_key: string | null;
  offer_item_name: string | null;
  offer_item_qty: number;
  offer_cash: number;
  request_item_key: string | null;
  request_item_name: string | null;
  request_item_qty: number;
  request_cash: number;
  status: string;
}

export interface PetInfo {
  owned: boolean;
  pet_key?: string;
  name?: string;
  emoji?: string;
  perk?: string;
  hunger?: number;
  happiness?: number;
  catalog: { key: string; name: string; emoji: string; cost: number; perk: string }[];
}

export interface GarageInfo {
  active_car: string;
  level: number;
  upgrade_cost: number | null;
  rides_done: number;
  cooldown_seconds: number;
  cars: { key: string; name: string; emoji: string; base_pay: number; unlocked: boolean; active: boolean }[];
}

export interface FishJournalInfo {
  unique_count: number;
  total_species: number;
  species: { key: string; name: string; emoji: string; caught_count: number; discovered: boolean }[];
  milestones: { count: number; title: string; money: number; xp: number; unlocked: boolean; claimed: boolean }[];
}

export interface TitlesOverview {
  active_title: string;
  active_frame: string;
  mood_status: string;
  titles: { key: string; label: string; desc: string; unlocked: boolean }[];
  frames: { key: string; label: string; css: string; unlocked: boolean }[];
}

export interface Arc2State {
  unlocked: boolean;
  is_finished: boolean;
  total_chapters: number;
  completed_count: number;
  can_advance: boolean;
  block_reason: string | null;
  current_chapter: {
    step_key: string;
    title: string;
    scene_place: string;
    required_places: string[];
    required_place_label: string;
    narration: string;
    dialogue: string;
    npc: StoryNpc;
    choices: { id: string; label: string; hint: string; reply?: string }[];
  } | null;
}

export interface Pass1945Info {
  name: string;
  active: boolean;
  until: string | null;
  seconds_left: number;
  days_left: number;
  price_cash: number;
  duration_days: number;
  perks: string[];
}

export interface DailyStreakInfo {
  claimed_today: boolean;
  streak: number;
  next_day: number;
  rewards: {
    day: number;
    money: number;
    xp: number;
    items: Record<string, number>;
    label: string;
  }[];
}

export interface OnboardingGuide {
  steps: { key: string; title: string; done: boolean }[];
  done_count: number;
  total: number;
  all_done: boolean;
  claimed: boolean;
  reward_label: string;
  day_key: string;
}

export interface CityOrderItem {
  key: string;
  npc: string;
  item_key: string;
  item_name: string;
  emoji: string;
  qty: number;
  have: number;
  money: number;
  xp: number;
  completed: boolean;
  can_claim: boolean;
}

export type LeaderboardCategory = "balance" | "tower" | "duels" | "fish" | "taxi";

export interface MultiLeaderRow {
  telegram_id: number;
  nickname: string;
  race: string;
  level: number;
  is_club: boolean;
  metric_label: string;
  value: number;
}

export interface RumorPost {
  id: number;
  author_name: string;
  author_race: string;
  is_anonymous: boolean;
  is_club: boolean;
  user_id: number | null;
  text: string;
  likes_count: number;
  liked_by_me: boolean;
  created_at: string;
}

export interface CityPoll {
  day_key: string;
  question: string;
  options: { idx: number; label: string; votes: number; pct: number }[];
  my_vote: number | null;
  total_votes: number;
}

export interface RumorsFeed {
  poll: CityPoll;
  posts: RumorPost[];
}

export interface TerminalState {
  active: boolean;
  free_available: boolean;
  cost: number;
  max_attempts: number;
  history: { guess: string; marks: ("exact" | "near" | "miss")[] }[];
  won?: boolean;
  secret_revealed?: string | null;
}

export interface DailyCacheItem {
  idx: number;
  title: string;
  clue: string;
  reward_label: string;
  found: boolean;
  at_cache: boolean;
  place_revealed: string | null;
}

export interface RaidBossInfo {
  day_key: string;
  boss_key: string;
  name: string;
  emoji: string;
  place: string;
  hp: number;
  max_hp: number;
  defeated: boolean;
  my_damage: number;
  my_hits: number;
  max_hits: number;
  hits_left: number;
  leaderboard: { user_id: number; nickname: string; race: string; damage: number; hits: number }[];
  log: string[];
}

export interface BlackMarketInfo {
  window_key: string;
  seconds_left: number;
  night_bonus_active: boolean;
  deals: {
    slot: number;
    item_key: string;
    name: string;
    emoji: string;
    qty: number;
    price: number;
    discount_pct: number;
    bought: boolean;
  }[];
  hot_demand: {
    item_key: string;
    name: string;
    emoji: string;
    price_each: number;
    have: number;
  };
}

export interface BlackjackState {
  active: boolean;
  stake?: number;
  player_cards?: string[];
  player_total?: number;
  dealer_cards?: string[];
  dealer_total?: number | null;
  result?: string | null;
  payout?: number;
}

export interface MemoryState {
  active: boolean;
  free_available: boolean;
  cost: number;
  tiles: { idx: number; emoji: string | null; matched: boolean }[];
  flips?: number;
  won?: boolean;
}

export interface CareerInfo {
  chosen: boolean;
  career_key: string | null;
  name: string | null;
  emoji: string | null;
  perk: string | null;
  level: number;
  xp: number;
  next_xp: number | null;
  shifts_done: number;
  cooldown_seconds: number;
  catalog: { key: string; name: string; emoji: string; perk: string }[];
}

export interface GardenInfo {
  beds: {
    idx: number;
    empty: boolean;
    crop_key?: string;
    name?: string;
    emoji?: string;
    seconds_left?: number;
    ready?: boolean;
  }[];
  crops: Record<string, number>;
  seed_catalog: { key: string; name: string; emoji: string; grow_sec: number; cost: number }[];
  meals: { key: string; name: string; emoji: string; crop: string; need: number; perk: string }[];
}

export interface LotteryInfo {
  day_key: string;
  ticket_price: number;
  pot: number;
  total_tickets: number;
  my_tickets: number;
  max_per_day: number;
  last_winner?: {
    day_key: string;
    winner_name: string;
    pot: number;
    tickets_count: number;
  } | null;
}

export interface BountyItem {
  id: number;
  creator_id: number;
  creator_name: string;
  item_key: string;
  item_name: string;
  emoji: string;
  qty: number;
  reward_cash: number;
  have: number;
  is_mine: boolean;
  can_fulfill: boolean;
}

export interface BountyBoard {
  open: BountyItem[];
  catalog: { key: string; name: string; emoji: string }[];
}

export interface GearSlotItem {
  key: string;
  name: string;
  emoji: string;
  perk: string;
  owned: boolean;
  equipped: boolean;
}

export interface GearOverview {
  mask: string | null;
  tool: string | null;
  charm: string | null;
  tools: GearSlotItem[];
  charms: GearSlotItem[];
}

export interface ExpressRaceInfo {
  week_key: string;
  seconds_left: number;
  my_points: number;
  my_rank: number | null;
  prizes_note: string;
  standings: {
    place: number;
    user_id: number;
    nickname: string;
    race: string;
    points: number;
    caches_found: number;
    raid_hits: number;
    terminals_won: number;
    bounties_done: number;
  }[];
}
