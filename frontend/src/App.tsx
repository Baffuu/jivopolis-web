import {
  Backpack,
  Home,
  Map as MapIcon,
  MessageCircle,
  Smartphone,
} from "lucide-react";
import { lazy, Suspense, useCallback, useEffect, useRef, useState } from "react";
import { api } from "./lib/api";
import { playSfx } from "./lib/sounds";
import { initTelegramApp } from "./lib/telegram";
import { useRealtimeStream } from "./lib/useRealtimeStream";
import {
  AchievementEntry,
  ActivitiesStatus,
  AuthMeResponse,
  BootstrapResponse,
  ChatMsg,
  ClanSummary,
  CryptoOverviewEntry,
  DailyStreakInfo,
  DuelsFeed,
  InventoryEntry,
  LeaderboardEntry,
  LifeFeedResponse,
  MarketListingEntry,
  NearbyPlayer,
  OnboardingGuide,
  OscarOverview,
  Player,
  RaidBossInfo,
  ShopInfo,
  StoryState,
  StreetEncounter,
  TravelOptionsResponse,
  WeeklyPassOverview,
  WorldMeta,
  WorldState,
} from "./types/game";
import { TopHud } from "./components/TopHud";
import { OnboardingView } from "./components/OnboardingView";
import { IntroCutsceneView } from "./components/IntroCutsceneView";
import { SceneHub } from "./components/SceneHub";
import type { LocalTarget } from "./components/LocalActionModal";
import type { PhoneApp } from "./components/ZhivophoneModal";

const BackpackModal = lazy(() =>
  import("./components/BackpackModal").then((m) => ({ default: m.BackpackModal }))
);
const TransitModal = lazy(() =>
  import("./components/TransitModal").then((m) => ({ default: m.TransitModal }))
);
const LocalActionModal = lazy(() =>
  import("./components/LocalActionModal").then((m) => ({ default: m.LocalActionModal }))
);
const ZhivophoneModal = lazy(() =>
  import("./components/ZhivophoneModal").then((m) => ({ default: m.ZhivophoneModal }))
);
const HomeModal = lazy(() =>
  import("./components/HomeModal").then((m) => ({ default: m.HomeModal }))
);
const PlayerProfileModal = lazy(() =>
  import("./components/PlayerProfileModal").then((m) => ({ default: m.PlayerProfileModal }))
);
const DuelModal = lazy(() =>
  import("./components/DuelModal").then((m) => ({ default: m.DuelModal }))
);
const StoryModal = lazy(() =>
  import("./components/StoryModal").then((m) => ({ default: m.StoryModal }))
);
const EncounterModal = lazy(() =>
  import("./components/EncounterModal").then((m) => ({ default: m.EncounterModal }))
);
const MiniGamesModal = lazy(() =>
  import("./components/MiniGamesDrawer").then((m) => ({ default: m.MiniGamesModal }))
);
const CityLifePlusModal = lazy(() =>
  import("./components/CityLifePlusModal").then((m) => ({ default: m.CityLifePlusModal }))
);
const RaidBossModal = lazy(() =>
  import("./components/RaidBossModal").then((m) => ({ default: m.RaidBossModal }))
);

const WORLD_META_CACHE_KEY = "jivopolis_world_meta_v1";
const BOOT_CACHE_KEY = "jivopolis_boot_cache_v1";

function readCachedWorldMeta(expectedVersion?: string): WorldMeta | null {
  try {
    const raw = window.localStorage.getItem(WORLD_META_CACHE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as { version?: string; data?: WorldMeta };
    if (!parsed?.data) return null;
    if (expectedVersion && parsed.version !== expectedVersion) return null;
    return parsed.data;
  } catch {
    return null;
  }
}

function writeCachedWorldMeta(version: string, data: WorldMeta): void {
  try {
    window.localStorage.setItem(WORLD_META_CACHE_KEY, JSON.stringify({ version, data }));
  } catch {
    // ignore storage quota errors
  }
}

function readCachedBootstrap(): BootstrapResponse | null {
  try {
    const raw = window.sessionStorage.getItem(BOOT_CACHE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as BootstrapResponse;
    return parsed && typeof parsed.meta_version === "string" ? parsed : null;
  } catch {
    return null;
  }
}

function writeCachedBootstrap(data: BootstrapResponse): void {
  try {
    window.sessionStorage.setItem(BOOT_CACHE_KEY, JSON.stringify(data));
  } catch {
    // ignore storage quota errors
  }
}

function clearCachedBootstrap(): void {
  try {
    window.sessionStorage.removeItem(BOOT_CACHE_KEY);
  } catch {
    // ignore
  }
}

export function App() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [auth, setAuth] = useState<AuthMeResponse | null>(null);
  const [player, setPlayer] = useState<Player | null>(null);
  const [worldMeta, setWorldMeta] = useState<WorldMeta | null>(null);
  const [worldState, setWorldState] = useState<WorldState | null>(null);
  const [inventory, setInventory] = useState<InventoryEntry[]>([]);
  const [achievements, setAchievements] = useState<AchievementEntry[]>([]);
  const [leaderboard, setLeaderboard] = useState<LeaderboardEntry[]>([]);
  const [travelOptions, setTravelOptions] = useState<TravelOptionsResponse | null>(null);
  const [nearbyPlayers, setNearbyPlayers] = useState<NearbyPlayer[]>([]);
  const [shops, setShops] = useState<ShopInfo[]>([]);
  const [allShops, setAllShops] = useState<ShopInfo[]>([]);
  const [oscar, setOscar] = useState<OscarOverview | null>(null);
  const [market, setMarket] = useState<MarketListingEntry[]>([]);
  const [crypto, setCrypto] = useState<CryptoOverviewEntry[]>([]);
  const [activitiesStatus, setActivitiesStatus] = useState<ActivitiesStatus | null>(null);
  const [lifeFeed, setLifeFeed] = useState<LifeFeedResponse | null>(null);
  const [localClans, setLocalClans] = useState<ClanSummary[]>([]);
  const [duelsFeed, setDuelsFeed] = useState<DuelsFeed>({ active: null, recent: [] });
  const [showDuelModal, setShowDuelModal] = useState(false);
  const [story, setStory] = useState<StoryState | null>(null);
  const [showStory, setShowStory] = useState(false);
  const [weeklyPass, setWeeklyPass] = useState<WeeklyPassOverview | null>(null);
  const [onboarding, setOnboarding] = useState<OnboardingGuide | null>(null);
  const [streak, setStreak] = useState<DailyStreakInfo | null>(null);
  const [petBadge, setPetBadge] = useState<{ emoji: string; name: string } | null>(null);
  const [pendingTradesCount, setPendingTradesCount] = useState(0);
  const [unreadChatCount, setUnreadChatCount] = useState(0);
  const [raidBoss, setRaidBoss] = useState<RaidBossInfo | null>(null);
  const [showRaidModal, setShowRaidModal] = useState(false);
  const [activeEncounter, setActiveEncounter] = useState<StreetEncounter | null>(null);
  const [miniGamesTab, setMiniGamesTab] = useState<"dice" | "mine" | "terminal" | "blackjack" | "memory" | "caches" | "kiosk" | null>(null);
  const [plusTab, setPlusTab] = useState<"chat" | "friends" | "pet" | "garage" | "market" | "career" | "collection" | "club" | null>(null);
  const [lastChatMsg, setLastChatMsg] = useState<ChatMsg | null>(null);
  const [notices, setNotices] = useState<{ id: number; text: string }[]>([]);

  const [showBackpack, setShowBackpack] = useState(false);
  const [showTransit, setShowTransit] = useState(false);
  const [showHome, setShowHome] = useState(false);
  const [introCutscene, setIntroCutscene] = useState<{ inviterBonus: boolean } | null>(null);
  const [inspectTargetId, setInspectTargetId] = useState<number | null>(null);
  const [phoneState, setPhoneState] = useState<{ app: PhoneApp; clanId?: number } | null>(null);
  const [localTarget, setLocalTarget] = useState<LocalTarget | null>(null);

  const pushNotices = useCallback((items: string[]) => {
    if (items.length === 0) return;
    setNotices((prev) =>
      [...items.map((text, idx) => ({ id: Date.now() + idx + Math.random(), text })), ...prev].slice(
        0,
        3
      )
    );
  }, []);

  useEffect(() => {
    if (notices.length === 0) return;
    const id = window.setTimeout(() => {
      setNotices((prev) => prev.slice(0, -1));
    }, 4500);
    return () => window.clearTimeout(id);
  }, [notices]);

  // Realtime SSE stream + gentle 60s safety refresh for background stats.
  const currentPid = player?.telegram_id ?? null;
  const currentPidRef = useRef<number | null>(currentPid);
  currentPidRef.current = currentPid;
  const plusTabRef = useRef(plusTab);
  plusTabRef.current = plusTab;

  const applyBootstrap = useCallback((boot: BootstrapResponse) => {
    setAuth({
      registered: boot.registered,
      telegram_id: boot.telegram_id,
      telegram_name: boot.telegram_name,
      player: boot.player,
      bot_username: boot.bot_username,
      is_admin: boot.is_admin,
    });
    if (!boot.registered || !boot.player) return;
    currentPidRef.current = boot.player.telegram_id;
    setPlayer(boot.player);
    if (boot.world_state) setWorldState(boot.world_state);
    if (boot.inventory) setInventory(boot.inventory);
    if (boot.travel_options) setTravelOptions(boot.travel_options);
    if (boot.nearby_players) setNearbyPlayers(boot.nearby_players);
    if (boot.shops) setShops(boot.shops);
    if (boot.activities_status) setActivitiesStatus(boot.activities_status);
    if (boot.life_feed) setLifeFeed(boot.life_feed);
    if (boot.local_clans) setLocalClans(boot.local_clans);
    if (boot.duels) setDuelsFeed(boot.duels);
    if (boot.story) setStory(boot.story);
    if (boot.weekly_pass) setWeeklyPass(boot.weekly_pass);
    if (boot.onboarding) setOnboarding(boot.onboarding);
    if (boot.streak) setStreak(boot.streak);
    if (boot.pet_badge !== undefined) setPetBadge(boot.pet_badge ?? null);
    if (boot.pending_trades_count !== undefined) {
      setPendingTradesCount(boot.pending_trades_count);
    }
    if (boot.raid_boss) setRaidBoss(boot.raid_boss);
    writeCachedBootstrap(boot);
  }, []);

  useRealtimeStream(Boolean(currentPid), (ev) => {
    const toastMsg =
      typeof ev.data?.toast === "string" && ev.data.toast.trim() ? ev.data.toast : null;
    if (toastMsg) {
      pushNotices([toastMsg]);
      playSfx(ev.type === "duel_update" ? "event" : ev.type === "social_update" ? "coin" : "tap");
    }
    if (ev.type === "duel_update") {
      void api.getDuels().then(setDuelsFeed).catch(() => {});
    } else if (ev.type === "chat_message" && ev.data?.message) {
      const msg = ev.data.message as unknown as ChatMsg;
      setLastChatMsg(msg);
      if (plusTabRef.current !== "chat" && msg.user_id !== currentPidRef.current) {
        setUnreadChatCount((c) => Math.min(99, c + 1));
      }
    } else if (ev.type === "social_update" || ev.type === "chronicle_update" || ev.type === "clan_update") {
      void api.bootstrap().then(applyBootstrap).catch(() => {});
    }
  });
  useEffect(() => {
    if (!currentPid) return;
    const pulseId = window.setInterval(() => {
      if (document.hidden) return;
      void api.bootstrap().then(applyBootstrap).catch(() => {});
    }, 60000);
    return () => {
      window.clearInterval(pulseId);
    };
  }, [currentPid, applyBootstrap]);

  // Live 1-second cooldown & prison timer tick so modal buttons never freeze
  useEffect(() => {
    const id = window.setInterval(() => {
      setActivitiesStatus((prev) => {
        if (!prev) return prev;
        let changed = false;
        const nextCds: Record<string, number> = {};
        for (const [k, v] of Object.entries(prev.cooldowns)) {
          // Only trigger full-app 1s ticks for short actionable timers (<= 1h);
          // 24h mailbox timers stay visually accurate without 86,400 re-renders.
          if (v > 0 && v <= 3600) {
            nextCds[k] = v - 1;
            changed = true;
          } else {
            nextCds[k] = v;
          }
        }
        return changed ? { ...prev, cooldowns: nextCds } : prev;
      });
      setPlayer((prev) => {
        if (!prev || prev.prison_seconds_left <= 0) return prev;
        const nextLeft = prev.prison_seconds_left - 1;
        return {
          ...prev,
          prison_seconds_left: nextLeft,
          is_imprisoned: nextLeft > 0,
        };
      });
    }, 1000);
    return () => window.clearInterval(id);
  }, []);

  const refreshSecondaryData = useCallback(async (scope: "phone" | "oscar" | "market" | "all") => {
    if (scope === "oscar") {
      const data = await api.getOscar().catch(() => null);
      if (data) setOscar(data);
      return;
    }
    if (scope === "market") {
      const data = await api.getMarket().catch(() => null);
      if (data) setMarket(data);
      return;
    }
    if (scope === "phone") {
      const [ach, lb, marketData, cryptoData, fullShops] = await Promise.all([
        api.getAchievements().catch(() => null),
        api.getLeaderboard().catch(() => null),
        api.getMarket().catch(() => null),
        api.getCrypto().catch(() => null),
        api.getShops().catch(() => null),
      ]);
      if (ach) setAchievements(ach);
      if (lb) setLeaderboard(lb);
      if (marketData) setMarket(marketData);
      if (cryptoData) setCrypto(cryptoData);
      if (fullShops) setAllShops(fullShops);
      return;
    }
    const [ach, lb, marketData, cryptoData, fullShops] = await Promise.all([
      api.getAchievements().catch(() => null),
      api.getLeaderboard().catch(() => null),
      api.getMarket().catch(() => null),
      api.getCrypto().catch(() => null),
      api.getShops().catch(() => null),
    ]);
    if (ach) setAchievements(ach);
    if (lb) setLeaderboard(lb);
    if (marketData) setMarket(marketData);
    if (cryptoData) setCrypto(cryptoData);
    if (fullShops) setAllShops(fullShops);
    if (scope === "all") {
      const osc = await api.getOscar().catch(() => null);
      if (osc) setOscar(osc);
    }
  }, []);

  const loadPlayerData = useCallback(async (_placeHint?: string) => {
    const boot = await api.bootstrap();
    applyBootstrap(boot);
    if (showTransit) {
      void api.getTravelOptions().then(setTravelOptions).catch(() => {});
      void api.getShops().then(setAllShops).catch(() => {});
    }
    if (localTarget) {
      void refreshSecondaryData("oscar");
    }
    if (phoneState) {
      void refreshSecondaryData("phone");
    }
  }, [applyBootstrap, localTarget, phoneState, refreshSecondaryData, showTransit]);

  useEffect(() => {
    initTelegramApp();
    let cancelled = false;
    const cachedMeta = readCachedWorldMeta();
    const cachedBoot = readCachedBootstrap();
    if (cachedMeta) {
      setWorldMeta(cachedMeta);
    }
    if (cachedMeta && cachedBoot) {
      applyBootstrap(cachedBoot);
      setLoading(false);
    }

    (async () => {
      try {
        const boot = await api.bootstrap();
        if (cancelled) return;
        applyBootstrap(boot);

        const freshCached = readCachedWorldMeta(boot.meta_version);
        if (freshCached) {
          setWorldMeta(freshCached);
        } else {
          const meta = await api.getWorldMeta();
          if (cancelled) return;
          setWorldMeta(meta);
          writeCachedWorldMeta(boot.meta_version, meta);
        }
      } catch (err) {
        if (!cancelled && !(cachedMeta && cachedBoot)) {
          setError(err instanceof Error ? err.message : "Не удалось подключиться к серверу");
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [applyBootstrap]);

  useEffect(() => {
    if (!currentPid || !showTransit) return;
    void api.getTravelOptions().then(setTravelOptions).catch(() => {});
    void api.getShops().then(setAllShops).catch(() => {});
  }, [currentPid, showTransit, player?.current_place]);

  useEffect(() => {
    if (!currentPid) return;
    if (phoneState) void refreshSecondaryData("phone");
  }, [currentPid, phoneState, refreshSecondaryData]);

  useEffect(() => {
    if (!currentPid) return;
    if (localTarget?.kind === "location" && localTarget.loc.key === "oscar_shop") {
      void refreshSecondaryData("oscar");
    }
  }, [currentPid, localTarget, refreshSecondaryData]);

  useEffect(() => {
    if (!currentPid) return;
    if (plusTab === "market") void refreshSecondaryData("market");
  }, [currentPid, plusTab, refreshSecondaryData]);

  const lightPlayerSync = useCallback(
    (nextPlayer: Player, events: string[] = []) => {
      setPlayer(nextPlayer);
      if (events.length > 0) pushNotices(events);
      playSfx("tap");
    },
    [pushNotices]
  );

  const refreshStreetLight = useCallback(async () => {
    const boot = await api.bootstrap();
    applyBootstrap(boot);
  }, [applyBootstrap]);

  const syncActionResult = useCallback(
    async (res: { player: Player; events: string[] }) => {
      setPlayer(res.player);
      pushNotices(res.events);
      const joined = res.events.join(" ").toLowerCase();
      if (/арест|сломал|промах|потерпел|потер|минус/.test(joined)) {
        playSfx("hit");
      } else if (/трофей башни|городской ивент|ивент запущен/.test(joined)) {
        playSfx("event");
      } else if (/отправил|прибыл/.test(joined)) {
        playSfx("travel");
      } else if (/достиж|выигр|побед|джекпот|лутбокс/.test(joined)) {
        playSfx("win");
      } else if (/\+\$|\$|монет|купил|продал|перевёл/.test(joined)) {
        playSfx("coin");
      } else {
        playSfx("tap");
      }
      await loadPlayerData(res.player.current_place);
    },
    [loadPlayerData, pushNotices]
  );

  const withAction = async (
    fn: () => Promise<{ player: Player; events: string[] }>
  ): Promise<boolean> => {
    try {
      const res = await fn();
      await syncActionResult(res);
      return true;
    } catch (err) {
      playSfx("error");
      pushNotices([err instanceof Error ? err.message : "Ошибка действия"]);
      return false;
    }
  };

  const handleRegister = async (payload: {
    nickname: string;
    race: string;
    inviter_id?: number;
  }) => {
    const created = await api.register(payload);
    currentPidRef.current = created.telegram_id;
    setIntroCutscene({ inviterBonus: Boolean(payload.inviter_id) });
    setPlayer(created);
    setAuth((prev) => (prev ? { ...prev, registered: true, player: created } : prev));
    await loadPlayerData(created.current_place);
  };

  const handleCompleteTravel = useCallback(async () => {
    try {
      const res = await api.completeTravel();
      await syncActionResult(res);
    } catch (err) {
      pushNotices([err instanceof Error ? err.message : "Ошибка завершения поездки"]);
    }
  }, [pushNotices, syncActionResult]);

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center p-6 text-center">
        <div className="space-y-2">
          <div className="font-display text-2xl font-bold text-[#efb15c] animate-pulse">
            Живополис
          </div>
          <div className="text-xs text-[#9aa0b4]">Зажигаем фонари города…</div>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="min-h-screen flex items-center justify-center p-6 text-center">
        <div className="max-w-sm comic-panel rounded-2xl p-6 space-y-2 border-[#ef4459]">
          <div className="font-bold text-rose-200">Ошибка подключения</div>
          <p className="text-xs text-rose-300/80">{error}</p>
        </div>
      </div>
    );
  }

  if (!player && worldMeta && auth) {
    return (
      <OnboardingView
        defaultName={auth.telegram_name}
        races={worldMeta.races}
        onRegister={handleRegister}
      />
    );
  }

  if (!player || !worldMeta) {
    return null;
  }

  if (introCutscene) {
    const raceDef = worldMeta.races.find((r) => r.emoji === player.race);
    return (
      <IntroCutsceneView
        player={player}
        raceDef={raceDef}
        inviterBonus={introCutscene.inviterBonus}
        onFinish={() => setIntroCutscene(null)}
      />
    );
  }

  const localLocations = worldMeta.locations.filter(
    (loc) => loc.place === player.current_place
  );
  const localShops = shops.filter(
    (s) => s.places.length > 0 && s.places.includes(player.current_place)
  );
  const totalItems = inventory.reduce((sum, i) => sum + i.quantity, 0);

  return (
    <div className="min-h-screen pb-24">
      <TopHud
        player={player}
        worldState={worldState}
        petBadge={petBadge}
        onCompleteTravel={handleCompleteTravel}
        onOpenPassport={() => setPhoneState({ app: "passport" })}
        onOpenWeather={() => setPhoneState({ app: "weather" })}
      />

      {/* Comic Toast Alerts above overlays */}
      {notices.length > 0 && (
        <div className="fixed top-16 left-0 right-0 z-50 max-w-lg mx-auto px-4 space-y-1.5 pointer-events-none">
          {notices.map((n) => (
            <div
              key={n.id}
              className="modal-pop comic-paper rounded-xl border-l-[6px] border-l-[#ef4459] px-3.5 py-2.5 text-xs font-extrabold"
            >
              {n.text}
            </div>
          ))}
        </div>
      )}

      <main className="max-w-lg mx-auto px-4 pt-4">
        <SceneHub
          player={player}
          worldState={worldState}
          localLocations={localLocations}
          localShops={localShops}
          localClans={localClans}
          nearbyPlayers={nearbyPlayers}
          activitiesStatus={activitiesStatus}
          lifeFeed={lifeFeed}
          story={story}
          activeDuel={duelsFeed.active}
          raidBoss={raidBoss}
          weeklyPass={weeklyPass}
          onboarding={onboarding}
          streak={streak}
          plusBadgeCount={unreadChatCount + pendingTradesCount}
          onOpenLocation={(loc) => setLocalTarget({ kind: "location", loc })}
          onOpenShop={(shopKey) => setLocalTarget({ kind: "shop", shopKey })}
          onOpenMailbox={() => void withAction(() => api.openLootbox())}
          onOpenTransit={() => setShowTransit(true)}
          onOpenHome={() => setShowHome(true)}
          onOpenClan={(clanId) => setPhoneState({ app: "clans", clanId })}
          onOpenRadio={() => setPhoneState({ app: "radio" })}
          onOpenStory={() => setShowStory(true)}
          onOpenDuel={() => setShowDuelModal(true)}
          onOpenRaid={() => setShowRaidModal(true)}
          onOpenEncounter={async () => {
            try {
              const res = await api.startEncounter();
              setActiveEncounter(res.encounter);
            } catch (err) {
              playSfx("error");
              pushNotices([err instanceof Error ? err.message : "Сейчас на улице тихо"]);
            }
          }}
          onOpenMiniGames={(tab) => setMiniGamesTab(tab)}
          onOpenPlus={(tab) => {
            const next = tab ?? "chat";
            if (next === "chat") setUnreadChatCount(0);
            setPlusTab(next);
          }}
          onInspectPlayer={(id) => setInspectTargetId(id)}
          onExploreStreet={async () => {
            const exploreCd = activitiesStatus?.cooldowns?.explore ?? 0;
            const encounterCd = activitiesStatus?.cooldowns?.encounter ?? 0;
            if (exploreCd === 0) {
              const ok = await withAction(() => api.exploreStreet());
              if (ok && encounterCd === 0) {
                try {
                  const res = await api.startEncounter();
                  setActiveEncounter(res.encounter);
                } catch {
                  // Encounter unavailable right now; stroll loot already delivered
                }
              }
              return;
            }
            if (encounterCd === 0) {
              try {
                const res = await api.startEncounter();
                setActiveEncounter(res.encounter);
              } catch (err) {
                playSfx("error");
                pushNotices([err instanceof Error ? err.message : "Сейчас на улице тихо"]);
              }
            }
          }}
          onClaimQuest={async (qKey) => {
            try {
              const res = await api.claimQuest(qKey);
              lightPlayerSync(res.player, res.events);
              await refreshStreetLight();
            } catch (err) {
              playSfx("error");
              pushNotices([err instanceof Error ? err.message : "Ошибка задания"]);
            }
          }}
          onClaimPassTier={async (tier) => {
            try {
              const res = await api.claimWeeklyPassTier(tier);
              setWeeklyPass(res.pass_info);
              lightPlayerSync(res.player, res.events);
              await refreshStreetLight();
            } catch (err) {
              playSfx("error");
              pushNotices([err instanceof Error ? err.message : "Ошибка пропуска"]);
            }
          }}
          onClaimOnboarding={async () => {
            try {
              const res = await api.claimOnboarding();
              setOnboarding(res.guide);
              lightPlayerSync(res.player, res.events);
              await refreshStreetLight();
            } catch (err) {
              playSfx("error");
              pushNotices([err instanceof Error ? err.message : "Ошибка гида новичка"]);
            }
          }}
          onClaimStreak={async () => {
            try {
              const res = await api.claimDailyStreak();
              setStreak(res.streak);
              lightPlayerSync(res.player, res.events);
              await refreshStreetLight();
            } catch (err) {
              playSfx("error");
              pushNotices([err instanceof Error ? err.message : "Ошибка ежедневной награды"]);
            }
          }}
          onRespawn={async () => {
            await withAction(() => api.respawn());
          }}
          onDoOddJob={async () => {
            await withAction(() => api.doOddJob());
          }}
        />
      </main>

      {/* Minimal 5-tab Mobile Bottom Navigation */}
      <nav className="fixed bottom-0 inset-x-0 z-30 bg-[#100e17]/97 border-t border-white/[0.08]">
        <div className="max-w-lg mx-auto px-2 py-1.5 grid grid-cols-5 gap-1">
          {(
            [
              {
                key: "city",
                label: "Город",
                Icon: Home,
                active:
                  !showBackpack && !showTransit && !showHome && !phoneState && !localTarget && !plusTab,
                badge: 0,
                onClick: () => {
                  setShowBackpack(false);
                  setShowTransit(false);
                  setShowHome(false);
                  setPhoneState(null);
                  setLocalTarget(null);
                  setInspectTargetId(null);
                  setPlusTab(null);
                },
              },
              {
                key: "map",
                label: "Карта",
                Icon: MapIcon,
                active: showTransit,
                badge: 0,
                onClick: () => setShowTransit(true),
              },
              {
                key: "plus",
                label: "Плюс",
                Icon: MessageCircle,
                active: Boolean(plusTab),
                badge: unreadChatCount + pendingTradesCount,
                onClick: () => {
                  setUnreadChatCount(0);
                  setPlusTab("chat");
                },
              },
              {
                key: "bag",
                label: "Рюкзак",
                Icon: Backpack,
                active: showBackpack,
                badge: totalItems,
                onClick: () => setShowBackpack(true),
              },
              {
                key: "phone",
                label: "Телефон",
                Icon: Smartphone,
                active: Boolean(phoneState),
                badge: 0,
                onClick: () => setPhoneState({ app: "home" }),
              },
            ] as const
          ).map(({ key, label, Icon, active, badge, onClick }) => (
            <button
              key={key}
              type="button"
              onClick={onClick}
              className={`relative rounded-xl py-1.5 flex flex-col items-center justify-center gap-0.5 transition ${
                active
                  ? "text-[#ffbe3b] bg-[#ffbe3b]/10"
                  : "text-[#a9a2b8] hover:text-[#f5ebd4]"
              }`}
            >
              <Icon className="w-5 h-5" strokeWidth={active ? 2.4 : 1.9} />
              <span className="text-[10px] font-medium leading-none">{label}</span>
              {badge > 0 && (
                <span
                  className={`absolute top-0.5 right-[20%] min-w-[16px] h-4 rounded-full px-1 flex items-center justify-center text-[9px] font-mono-num font-bold leading-none ${
                    key === "plus"
                      ? "bg-[#ef4459] text-white"
                      : "bg-white/15 text-[#f5ebd4]"
                  }`}
                >
                  {badge > 99 ? "99+" : badge}
                </span>
              )}
            </button>
          ))}
        </div>
      </nav>

      <Suspense fallback={null}>
      {activeEncounter && (
        <EncounterModal
          encounter={activeEncounter}
          playerBalance={player.balance}
          playerRace={player.race}
          onResolve={async (choiceId) => {
            try {
              const res = await api.resolveEncounter(choiceId);
              await syncActionResult({ player: res.player, events: res.events });
              return res.outcome;
            } catch (err) {
              playSfx("error");
              pushNotices([err instanceof Error ? err.message : "Ошибка встречи"]);
              return null;
            }
          }}
          onClose={() => setActiveEncounter(null)}
        />
      )}

      {showRaidModal && raidBoss && (
        <RaidBossModal
          player={player}
          raid={raidBoss}
          onUpdateRaid={setRaidBoss}
          onSync={(res) => lightPlayerSync(res.player, res.events)}
          onNotify={(msg) => pushNotices([msg])}
          onClose={() => setShowRaidModal(false)}
        />
      )}

      {miniGamesTab && (
        <MiniGamesModal
          initialTab={miniGamesTab}
          player={player}
          onSync={syncActionResult}
          onNotify={(msg) => pushNotices([msg])}
          onClose={() => setMiniGamesTab(null)}
        />
      )}

      {plusTab && (
        <CityLifePlusModal
          initialTab={plusTab}
          player={player}
          inventory={inventory}
          liveChatEvent={lastChatMsg}
          onSync={syncActionResult}
          onLightPlayerSync={lightPlayerSync}
          onInspectPlayer={(id) => {
            setPlusTab(null);
            setInspectTargetId(id);
          }}
          onNotify={(msg) => pushNotices([msg])}
          onClose={() => setPlusTab(null)}
        />
      )}

      {showStory && story && (
        <StoryModal
          player={player}
          story={story}
          onClose={() => setShowStory(false)}
          onOpenTransit={() => setShowTransit(true)}
          onAdvance={async (stepKey, choiceId) => {
            try {
              const res = await api.advanceStory(stepKey, choiceId);
              setPlayer(res.player);
              setStory(res.story);
              pushNotices(res.events);
              await loadPlayerData(res.player.current_place);
              return res.npc_reply;
            } catch (err) {
              playSfx("error");
              pushNotices([err instanceof Error ? err.message : "Ошибка сюжета"]);
              return null;
            }
          }}
          onCompleteSideCase={async (caseKey, choiceId) => {
            try {
              const res = await api.completeSideCase(caseKey, choiceId);
              setPlayer(res.player);
              setStory(res.story);
              pushNotices(res.events);
              await loadPlayerData(res.player.current_place);
              return res.npc_reply;
            } catch (err) {
              playSfx("error");
              pushNotices([err instanceof Error ? err.message : "Ошибка побочного дела"]);
              return null;
            }
          }}
          onClaimContract={async (contractKey) => {
            try {
              const res = await api.claimStoryContract(contractKey);
              setPlayer(res.player);
              setStory(res.story);
              pushNotices(res.events);
              await loadPlayerData(res.player.current_place);
              return res.npc_reply;
            } catch (err) {
              playSfx("error");
              pushNotices([err instanceof Error ? err.message : "Ошибка контракта"]);
              return null;
            }
          }}
        />
      )}

      {showBackpack && (
        <BackpackModal
          player={player}
          items={inventory}
          onClose={() => setShowBackpack(false)}
          onEquipMask={async (key) => {
            try {
              const updated = await api.setMask(key);
              lightPlayerSync(updated, [key ? "Маска надета" : "Маска снята"]);
            } catch (err) {
              pushNotices([err instanceof Error ? err.message : "Ошибка"]);
            }
          }}
          onEatItem={async (key) => {
            try {
              const prevHp = player.health;
              const updated = await api.eatItem(key);
              const delta = updated.health - prevHp;
              setPlayer(updated);
              pushNotices([
                delta > 0
                  ? `❤️ Здоровье +${delta} HP (${updated.health}/100)`
                  : delta < 0
                  ? `🤢 Отравление! ${delta} HP (${updated.health}/100)`
                  : "Использовано",
              ]);
              await loadPlayerData(updated.current_place);
            } catch (err) {
              pushNotices([err instanceof Error ? err.message : "Ошибка"]);
            }
          }}
          onOpenLootbox={async () => {
            await withAction(() => api.openLootbox());
          }}
          onSellState={async (key, qty) => {
            await withAction(() => api.sellToState(key, qty));
          }}
          onListOnMarket={async (key, qty, price) => {
            try {
              const res = await api.listOnMarket(key, qty, price);
              setPlayer(res.player);
              pushNotices([`📦 Выставлено на барахолку ×${qty} за $${price}`]);
              await loadPlayerData(res.player.current_place);
            } catch (err) {
              pushNotices([err instanceof Error ? err.message : "Ошибка"]);
            }
          }}
          onOpenTransit={() => setShowTransit(true)}
          onOpenRadio={() => setPhoneState({ app: "radio" })}
          onOpenPhone={() => setPhoneState({ app: "home" })}
          onLightPlayerSync={lightPlayerSync}
        />
      )}

      {showTransit && !travelOptions && (
        <div
          className="fixed inset-0 z-40 bg-black/85 flex items-center justify-center p-4"
          onClick={() => setShowTransit(false)}
        >
          <div className="rounded-2xl bg-[#181523] border border-white/10 px-5 py-4 text-xs text-[#e6dfd1]">
            Загружаем маршруты…
          </div>
        </div>
      )}

      {showTransit && travelOptions && (
        <TransitModal
          player={player}
          options={travelOptions}
          worldMeta={worldMeta}
          shops={allShops.length > 0 ? allShops : shops}
          onClose={() => setShowTransit(false)}
          onStartTravel={async (mode, dest) =>
            withAction(() => api.startTravel(mode, dest))
          }
          onSwitchMetroLine={async (idx) => {
            try {
              const updated = await api.switchMetroLine(idx);
              lightPlayerSync(updated, [`Пересадка на линию ${idx + 1}`]);
              const freshOpts = await api.getTravelOptions();
              setTravelOptions(freshOpts);
            } catch (err) {
              pushNotices([err instanceof Error ? err.message : "Ошибка пересадки"]);
            }
          }}
          onBuyTicket={async (key, qty) => {
            try {
              const updated = await api.buyTicket(key, qty);
              setPlayer(updated);
              pushNotices([`Куплено билетов: ${qty}`]);
              await loadPlayerData(updated.current_place);
            } catch (err) {
              pushNotices([err instanceof Error ? err.message : "Ошибка покупки билета"]);
            }
          }}
        />
      )}

      {showHome && lifeFeed?.home && (
        <HomeModal
          player={player}
          home={lifeFeed.home}
          onClose={() => setShowHome(false)}
          onBuildHome={async (mode) => {
            await withAction(() => api.buildHome(mode));
          }}
          onRestHome={async () => {
            await withAction(() => api.restHome());
          }}
          onCookHome={async (recipeKey) => {
            await withAction(() => api.cookHome(recipeKey));
          }}
          onBuyDecor={async (decorKey, mode) => {
            await withAction(() => api.buyHomeDecor(decorKey, mode));
          }}
          onLightPlayerSync={lightPlayerSync}
          onNotify={(msg) => pushNotices([msg])}
        />
      )}

      {inspectTargetId !== null && (
        <PlayerProfileModal
          targetId={inspectTargetId}
          viewer={player}
          inventory={inventory}
          onClose={() => setInspectTargetId(null)}
          onHealPlayer={async (tid) => {
            await withAction(() => api.healPlayer(tid));
          }}
          onTransferMoney={async (tid, amt) => {
            await withAction(() => api.transferMoney(tid, amt));
          }}
          onGiftItem={async (tid, itemKey, qty) => {
            await withAction(() => api.giftItem(tid, itemKey, qty));
          }}
          onAttackPlayer={async (tid, weapon) => {
            await withAction(() => api.attackPlayer(tid, weapon));
          }}
          onChallengeDuel={async (tid, stake) => {
            try {
              const res = await api.challengeDuel(tid, stake);
              setPlayer(res.player);
              setDuelsFeed((prev) => ({ ...prev, active: res.duel }));
              pushNotices(res.events);
              setInspectTargetId(null);
              setShowDuelModal(true);
              await loadPlayerData(res.player.current_place);
            } catch (err) {
              playSfx("error");
              pushNotices([err instanceof Error ? err.message : "Не удалось вызвать на дуэль"]);
            }
          }}
        />
      )}

      {showDuelModal && (
        <DuelModal
          player={player}
          duels={duelsFeed}
          onSync={async (res) => {
            setPlayer(res.player);
            pushNotices(res.events);
            await loadPlayerData(res.player.current_place);
          }}
          onRefreshDuels={async () => {
            const fresh = await api.getDuels();
            setDuelsFeed(fresh);
          }}
          onClose={() => setShowDuelModal(false)}
        />
      )}

      {localTarget && (
        <LocalActionModal
          target={localTarget}
          player={player}
          shops={shops}
          oscar={oscar}
          inventory={inventory}
          activitiesStatus={activitiesStatus}
          worldState={worldState}
          onClose={() => setLocalTarget(null)}
          onSwitchTarget={(next) => setLocalTarget(next)}
          onBuyShopItem={async (sk, ik, q) => {
            await withAction(() => api.buyFromShop(sk, ik, q));
          }}
          onBuyOscar={async (ik) => {
            await withAction(() => api.buyOscar(ik));
          }}
          onSellState={async (ik, q) => {
            await withAction(() => api.sellToState(ik, q));
          }}
          onMilkCow={async () => {
            await withAction(() => api.milkCow());
          }}
          onMine={async () => {
            await withAction(() => api.goMining());
          }}
          onProcess={async () => {
            await withAction(() => api.processResources());
          }}
          onCastFish={async () => {
            try {
              const cast = await api.fishCast();
              await loadPlayerData(player.current_place);
              return cast;
            } catch (err) {
              pushNotices([err instanceof Error ? err.message : "Ошибка заброса"]);
              return null;
            }
          }}
          onPullFish={async (token, timedOut) => {
            await withAction(() => api.fishPull(token, timedOut));
          }}
          onStartPizza={async () => {
            await withAction(() => api.startOwlpizza());
          }}
          onStartQuiz={async (game) => {
            try {
              return await api.startQuiz(game);
            } catch (err) {
              pushNotices([err instanceof Error ? err.message : "Ошибка"]);
              throw err;
            }
          }}
          onAnswerQuiz={async (token, ans) => {
            let correct = false;
            try {
              const res = await api.answerQuiz(token, ans);
              correct = res.correct;
              await syncActionResult({ player: res.player, events: res.events });
            } catch (err) {
              pushNotices([err instanceof Error ? err.message : "Ошибка"]);
            }
            return correct;
          }}
          onDonateBank={async (amt) => {
            await withAction(() => api.donateBank(amt));
          }}
          onRobBank={async () => {
            await withAction(() => api.robBank());
          }}
          onFightArena={async (opp, st) => {
            await withAction(() => api.fightArena(opp, st));
          }}
          onToggleReady={async (ready) => {
            try {
              const updated = await api.updateProfile({ is_ready: ready });
              setPlayer(updated);
              pushNotices([ready ? "Боевая готовность включена" : "Переключено на мирный режим"]);
              await loadPlayerData(updated.current_place);
            } catch (err) {
              pushNotices([err instanceof Error ? err.message : "Ошибка"]);
            }
          }}
          onVisitLocation={async (locationKey) => {
            await withAction(() => api.visitLocation(locationKey));
          }}
          onSyncTowerResult={syncActionResult}
          onInspectPlayer={(id) => {
            setLocalTarget(null);
            setInspectTargetId(id);
          }}
        />
      )}

      {phoneState && (
        <ZhivophoneModal
          initialApp={phoneState.app}
          initialClanId={phoneState.clanId}
          player={player}
          botUsername={auth?.bot_username}
          races={worldMeta.races}
          worldMeta={worldMeta}
          achievements={achievements}
          inventory={inventory}
          leaderboard={leaderboard}
          crypto={crypto}
          market={market}
          shops={allShops.length > 0 ? allShops : shops}
          worldState={worldState}
          activitiesStatus={activitiesStatus}
          onClose={() => setPhoneState(null)}
          onUpdateProfile={async (payload) => {
            try {
              const updated = await api.updateProfile(payload);
              lightPlayerSync(updated, ["Профиль обновлён"]);
            } catch (err) {
              pushNotices([err instanceof Error ? err.message : "Ошибка"]);
            }
          }}
          onTradeCrypto={async (key, side, qty) => {
            await withAction(() => api.tradeCrypto(key, side, qty));
          }}
          onBuyMarket={async (id) => {
            await withAction(() => api.buyFromMarket(id));
          }}
          onBuyShopItem={async (sk, ik, q) => {
            await withAction(() => api.buyFromShop(sk, ik, q));
          }}
          onSpinCasino={async () => {
            try {
              const res = await api.spinCasino();
              setPlayer(res.player);
              pushNotices(res.events);
              await loadPlayerData(res.player.current_place);
              return res.spin;
            } catch (err) {
              pushNotices([err instanceof Error ? err.message : "Ошибка автомата"]);
              throw err;
            }
          }}
          onSyncClanAction={syncActionResult}
          onNotify={(msg) => pushNotices([msg])}
          onDeleteAccount={async () => {
            try {
              await api.deleteAccount();
              clearCachedBootstrap();
              setPhoneState(null);
              setIntroCutscene(null);
              setShowStory(false);
              setStory(null);
              setPlayer(null);
              setAuth((prev) => (prev ? { ...prev, registered: false, player: null } : prev));
              pushNotices(["Аккаунт удалён"]);
            } catch (err) {
              pushNotices([err instanceof Error ? err.message : "Ошибка удаления"]);
            }
          }}
          onReplayIntro={() => {
            setPhoneState(null);
            setIntroCutscene({ inviterBonus: false });
          }}
          onInspectPlayer={(id) => {
            setPhoneState(null);
            setInspectTargetId(id);
          }}
          onRefreshAll={async () => {
            const boot = await api.bootstrap();
            applyBootstrap(boot);
            if (phoneState) await refreshSecondaryData("phone");
          }}
        />
      )}
      </Suspense>
    </div>
  );
}

export default App;
