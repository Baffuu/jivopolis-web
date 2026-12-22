import { useEffect, useState } from "react";
import {
  Briefcase,
  Car,
  Fish,
  Heart,
  MessageCircle,
  PawPrint,
  Send,
  ShoppingBag,
  Ticket,
  Users,
  X,
} from "lucide-react";
import { api } from "../lib/api";
import { playSfx } from "../lib/sounds";
import { haptic } from "../lib/telegram";
import {
  BlackMarketInfo,
  BountyBoard,
  CareerInfo,
  ChatMsg,
  CityOrderItem,
  DailyStreakInfo,
  DirectTradeEntry,
  ExpressRaceInfo,
  FishJournalInfo,
  FriendEntry,
  GarageInfo,
  InventoryEntry,
  LotteryInfo,
  Pass1945Info,
  PetInfo,
  Player,
  RumorsFeed,
  TitlesOverview,
} from "../types/game";

export type PlusTab = "chat" | "friends" | "pet" | "garage" | "market" | "career" | "collection" | "club";

interface Props {
  initialTab?: PlusTab;
  player: Player;
  inventory: InventoryEntry[];
  liveChatEvent?: ChatMsg | null;
  onSync: (res: { player: Player; events: string[] }) => Promise<void>;
  onLightPlayerSync?: (player: Player, events?: string[]) => void;
  onInspectPlayer: (id: number) => void;
  onNotify: (msg: string) => void;
  onClose: () => void;
}

const PART_UI: Record<string, { emoji: string; label: string }> = {
  gear: { emoji: "⚙️", label: "Шестерня" },
  bolt: { emoji: "🔩", label: "Болт" },
  spark: { emoji: "⚡", label: "Искра" },
  battery: { emoji: "🔋", label: "Батарея" },
};

export function CityLifePlusModal({
  initialTab = "chat",
  player,
  inventory,
  liveChatEvent,
  onSync,
  onLightPlayerSync,
  onInspectPlayer,
  onNotify,
  onClose,
}: Props) {
  const [tab, setTab] = useState<PlusTab>(initialTab);
  const [chatChannel, setChatChannel] = useState<"global" | "local" | "rumors">("global");
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [rumors, setRumors] = useState<RumorsFeed | null>(null);
  const [rumorAnon, setRumorAnon] = useState(false);
  const [draft, setDraft] = useState("");
  const [friends, setFriends] = useState<FriendEntry[]>([]);
  const [trades, setTrades] = useState<DirectTradeEntry[]>([]);
  const [pet, setPet] = useState<PetInfo | null>(null);
  const [petName, setPetName] = useState("");
  const [garage, setGarage] = useState<GarageInfo | null>(null);
  const [journal, setJournal] = useState<FishJournalInfo | null>(null);
  const [titles, setTitles] = useState<TitlesOverview | null>(null);
  const [club, setClub] = useState<Pass1945Info | null>(null);
  const [streak, setStreak] = useState<DailyStreakInfo | null>(null);
  const [orders, setOrders] = useState<CityOrderItem[]>([]);
  const [bm, setBm] = useState<BlackMarketInfo | null>(null);
  const [lottery, setLottery] = useState<LotteryInfo | null>(null);
  const [career, setCareer] = useState<CareerInfo | null>(null);
  const [bounties, setBounties] = useState<BountyBoard | null>(null);
  const [bItem, setBItem] = useState("iron");
  const [bQty, setBQty] = useState("1");
  const [bCash, setBCash] = useState("120");
  const [express, setExpress] = useState<ExpressRaceInfo | null>(null);
  const [moodDraft, setMoodDraft] = useState(player.mood_status ?? "");
  const [conveyorSeq, setConveyorSeq] = useState<string[] | null>(null);
  const [conveyorAns, setConveyorAns] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);

  const loadChat = async (ch: "global" | "local") => {
    const rows = await api.getChat(ch).catch(() => []);
    setMessages(rows);
  };

  useEffect(() => {
    if (tab === "chat") {
      if (chatChannel === "rumors") {
        void api.getRumors().then(setRumors).catch(() => {});
      } else {
        void loadChat(chatChannel);
      }
    }
    if (tab === "friends") {
      void api.getFriends().then(setFriends).catch(() => {});
      void api.getTrades().then(setTrades).catch(() => {});
      void api.getBounties().then(setBounties).catch(() => {});
    }
    if (tab === "pet") void api.getPet().then(setPet).catch(() => {});
    if (tab === "garage") void api.getGarage().then(setGarage).catch(() => {});
    if (tab === "collection") {
      void api.getFishJournal().then(setJournal).catch(() => {});
      void api.getTitles().then((t) => {
        setTitles(t);
        setMoodDraft(t.mood_status);
      }).catch(() => {});
    }
    if (tab === "club") {
      void api.getPass1945().then(setClub).catch(() => {});
      void api.getDailyStreak().then(setStreak).catch(() => {});
      void api.getCityOrders().then(setOrders).catch(() => {});
      void api.getExpressRace().then(setExpress).catch(() => {});
    }
    if (tab === "market") {
      void api.getBlackMarket().then(setBm).catch(() => {});
      void api.getLottery().then(setLottery).catch(() => {});
    }
    if (tab === "career") {
      void api.getCareer().then(setCareer).catch(() => {});
    }
  }, [tab, chatChannel]);

  useEffect(() => {
    if (!liveChatEvent) return;
    const expectedCh = chatChannel === "global" ? "global" : player.current_place;
    if (liveChatEvent.channel === expectedCh) {
      setMessages((prev) =>
        prev.some((m) => m.id === liveChatEvent.id) ? prev : [...prev.slice(-39), liveChatEvent]
      );
    }
  }, [liveChatEvent, chatChannel, player.current_place]);

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    haptic("light");
    try {
      await fn();
    } catch (err) {
      playSfx("error");
      onNotify(err instanceof Error ? err.message : "Ошибка");
    } finally {
      setBusy(false);
    }
  };

  const foodItems = inventory.filter((i) => i.type === "food" && i.quantity > 0);

  return (
    <div className="fixed inset-0 z-40 bg-black/75 backdrop-blur-sm flex items-end sm:items-center justify-center">
      <div className="w-full max-w-lg max-h-[88vh] bg-[#14111e] border border-white/10 shadow-2xl modal-pop rounded-t-3xl sm:rounded-3xl flex flex-col overflow-hidden">
        <div className="px-4 py-3.5 bg-[#100e17] border-b border-white/[0.08] flex items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-[#f5ebd4] leading-tight">
              Живополис+
            </h2>
            <p className="text-[11px] text-[#a9a2b8]">
              Общение, питомец, гараж и клуб 19:45
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="h-8 w-8 rounded-xl bg-white/[0.06] hover:bg-white/[0.12] flex items-center justify-center text-[#f5ebd4] transition"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex gap-1 overflow-x-auto no-scrollbar px-2.5 pt-1.5 bg-[#100e17] border-b border-white/[0.08]">
          {(
            [
              { id: "chat", label: "Чат", Icon: MessageCircle },
              { id: "friends", label: "Люди", Icon: Users },
              { id: "pet", label: "Зверь", Icon: PawPrint },
              { id: "garage", label: "Гараж", Icon: Car },
              { id: "market", label: "Рынок", Icon: ShoppingBag },
              { id: "career", label: "Карьера", Icon: Briefcase },
              { id: "collection", label: "Архив", Icon: Fish },
              { id: "club", label: "19:45", Icon: Ticket },
            ] as const
          ).map(({ id, label, Icon }) => (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id)}
              className={`shrink-0 px-2.5 pb-2 pt-1.5 text-[10px] font-medium flex flex-col items-center gap-1 border-b-2 transition ${
                tab === id
                  ? "border-[#ffbe3b] text-[#ffcf56]"
                  : id === "club"
                  ? "border-transparent text-[#ffcf56]/75 hover:text-[#ffcf56]"
                  : "border-transparent text-[#a9a2b8] hover:text-[#f5ebd4]"
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              <span>{label}</span>
            </button>
          ))}
        </div>

        <div className="flex-1 overflow-y-auto p-3.5 space-y-3 bg-[#14111e]">
          {/* LIVE CHAT & CITY RUMORS FEED ('ЖивоПост') */}
          {tab === "chat" && (
            <div className="flex flex-col space-y-2.5 h-full">
              <div className="grid grid-cols-3 gap-1 rounded-xl bg-black/35 p-1">
                <button
                  type="button"
                  onClick={() => setChatChannel("global")}
                  className={`rounded-lg py-1.5 text-[11px] font-medium transition ${
                    chatChannel === "global" ? "bg-[#231f33] text-[#ffcf56]" : "text-[#a9a2b8]"
                  }`}
                >
                  Город
                </button>
                <button
                  type="button"
                  onClick={() => setChatChannel("local")}
                  className={`rounded-lg py-1.5 text-[11px] font-medium truncate px-1.5 transition ${
                    chatChannel === "local" ? "bg-[#231f33] text-[#54e3a7]" : "text-[#a9a2b8]"
                  }`}
                >
                  Район
                </button>
                <button
                  type="button"
                  onClick={() => setChatChannel("rumors")}
                  className={`rounded-lg py-1.5 text-[11px] font-medium transition ${
                    chatChannel === "rumors" ? "bg-[#231f33] text-[#f5ebd4]" : "text-[#a9a2b8]"
                  }`}
                >
                  ЖивоПост
                </button>
              </div>

              {chatChannel === "rumors" ? (
                <div className="space-y-3">
                  {rumors?.poll && (
                    <div className="soft-card rounded-2xl p-3 space-y-2">
                      <div className="flex items-start justify-between gap-2">
                        <div className="text-xs font-semibold text-[#f5ebd4]">
                          {rumors.poll.question}
                        </div>
                        <span className="text-[10px] text-[#ffcf56] shrink-0">
                          {rumors.poll.my_vote !== null ? `${rumors.poll.total_votes} гол.` : "+$30"}
                        </span>
                      </div>
                      <div className="space-y-1.5">
                        {rumors.poll.options.map((opt) => {
                          const voted = rumors.poll.my_vote !== null;
                          const mine = rumors.poll.my_vote === opt.idx;
                          return (
                            <button
                              key={opt.idx}
                              type="button"
                              disabled={busy || voted}
                              onClick={() =>
                                void run(async () => {
                                  const res = await api.votePoll(opt.idx);
                                  setRumors(res.feed);
                                  onLightPlayerSync?.(res.player, res.events);
                                  if (!onLightPlayerSync) await onSync({ player: res.player, events: res.events });
                                })
                              }
                              className={`relative w-full overflow-hidden rounded-xl border px-3 py-2 text-left text-[11px] transition ${
                                mine
                                  ? "border-[#ffbe3b]/60 bg-[#ffbe3b]/15 text-[#f5ebd4]"
                                  : "border-white/10 bg-white/[0.03] text-[#e6dfd1] hover:border-white/25"
                              }`}
                            >
                              {voted && (
                                <div
                                  className="absolute inset-y-0 left-0 bg-[#ffbe3b]/12 pointer-events-none"
                                  style={{ width: `${opt.pct}%` }}
                                />
                              )}
                              <div className="relative flex items-center justify-between gap-2">
                                <span className="truncate">{opt.label}</span>
                                {voted && (
                                  <span className="font-mono-num text-[10px] text-[#ffcf56] shrink-0">
                                    {opt.pct}%
                                  </span>
                                )}
                              </div>
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      const clean = draft.trim();
                      if (clean.length < 3) return;
                      void run(async () => {
                        const res = await api.postRumor(clean, rumorAnon);
                        setRumors(res.feed);
                        setDraft("");
                        onNotify(res.events[0] ?? "Опубликовано");
                      });
                    }}
                    className="space-y-1.5"
                  >
                    <div className="flex gap-2">
                      <input
                        value={draft}
                        onChange={(e) => setDraft(e.target.value)}
                        maxLength={220}
                        placeholder="Слух, шутка или история с улицы…"
                        className="flex-1 rounded-xl bg-black/40 border border-white/12 px-3 py-2 text-xs text-[#f5ebd4] focus:outline-none focus:border-[#ffbe3b]"
                      />
                      <button
                        type="submit"
                        disabled={busy || draft.trim().length < 3}
                        className="rounded-xl bg-[#ffbe3b] text-[#0c0a12] px-3 py-2 disabled:opacity-35"
                      >
                        <Send className="w-4 h-4" />
                      </button>
                    </div>
                    <label className="inline-flex items-center gap-1.5 text-[10px] text-[#a9a2b8] cursor-pointer select-none pl-1">
                      <input
                        type="checkbox"
                        checked={rumorAnon}
                        onChange={(e) => setRumorAnon(e.target.checked)}
                        className="accent-[#ffbe3b]"
                      />
                      <span>Опубликовать анонимно</span>
                    </label>
                  </form>

                  <div className="space-y-2 max-h-60 overflow-y-auto pr-0.5">
                    {(rumors?.posts ?? []).length === 0 ? (
                      <div className="text-center text-xs text-[#a9a2b8] py-6">
                        Лента пуста — закинь первый городской слух!
                      </div>
                    ) : (
                      (rumors?.posts ?? []).map((post) => (
                        <div
                          key={post.id}
                          className={`rounded-2xl p-3 space-y-1.5 border ${
                            post.is_club
                              ? "bg-[#2a2114]/60 border-[#ffcf56]/40"
                              : "bg-white/[0.03] border-white/[0.07]"
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2 text-[10px]">
                            <span className="font-semibold text-[#ffcf56] truncate flex items-center gap-1">
                              <span>{post.author_race}</span>
                              {post.user_id ? (
                                <button
                                  type="button"
                                  onClick={() => {
                                    onClose();
                                    onInspectPlayer(post.user_id!);
                                  }}
                                  className="hover:underline"
                                >
                                  {post.author_name}
                                </button>
                              ) : (
                                <span className="text-[#a9a2b8]">{post.author_name}</span>
                              )}
                              {post.is_club && (
                                <span className="text-[#ffcf56]">✦</span>
                              )}
                            </span>
                            <span className="text-[#8e86a0] font-mono-num shrink-0">
                              {new Date(post.created_at).toLocaleTimeString("ru-RU", {
                                hour: "2-digit",
                                minute: "2-digit",
                              })}
                            </span>
                          </div>
                          <p className="text-xs text-[#f5ebd4] leading-relaxed break-words">
                            {post.text}
                          </p>
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() =>
                              void run(async () => {
                                const feed = await api.likeRumor(post.id);
                                setRumors(feed);
                              })
                            }
                            className={`inline-flex items-center gap-1 text-[10px] font-mono-num transition ${
                              post.liked_by_me ? "text-[#ef4459]" : "text-[#a9a2b8] hover:text-[#f5ebd4]"
                            }`}
                          >
                            <Heart
                              className={`w-3 h-3 ${post.liked_by_me ? "fill-[#ef4459]" : ""}`}
                            />
                            <span>{post.likes_count}</span>
                          </button>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              ) : (
              <>
              <div className="min-h-[220px] max-h-64 overflow-y-auto comic-inset rounded-2xl p-2.5 space-y-1.5">
                {messages.length === 0 ? (
                  <div className="text-center text-xs text-[#a9a2b8] py-8">
                    Пока тихо — напиши первым!
                  </div>
                ) : (
                  messages.map((m) => (
                    <div
                      key={m.id}
                      className={`rounded-xl px-2.5 py-1.5 text-xs space-y-0.5 ${
                        m.is_club
                          ? "bg-[#2a2114]/80 border-l-[3px] border-[#ffcf56]"
                          : "bg-black/25"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2 text-[10px]">
                        <button
                          type="button"
                          onClick={() => {
                            onClose();
                            onInspectPlayer(m.user_id);
                          }}
                          className="font-bold text-[#ffbe3b] hover:underline truncate flex items-center gap-1"
                        >
                          <span className="truncate">
                            {m.race} {m.nickname}
                            {m.title_label ? ` · ${m.title_label}` : ""}
                          </span>
                          {m.is_club && (
                            <span className="shrink-0 rounded bg-[#ffcf56] px-1 py-0 text-[8px] font-display font-black text-[#07060b]">
                              ✦19:45
                            </span>
                          )}
                        </button>
                        <span className="text-[#8e86a0] font-mono-num shrink-0">
                          {new Date(m.created_at).toLocaleTimeString("ru-RU", {
                            hour: "2-digit",
                            minute: "2-digit",
                          })}
                        </span>
                      </div>
                      <div className="text-[#f5ebd4] break-words">{m.text}</div>
                    </div>
                  ))
                )}
              </div>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  const clean = draft.trim();
                  if (!clean) return;
                  void run(async () => {
                    const sent = await api.sendChat(chatChannel, clean);
                    setMessages((prev) =>
                      prev.some((x) => x.id === sent.id) ? prev : [...prev.slice(-39), sent]
                    );
                    setDraft("");
                  });
                }}
                className="flex gap-2"
              >
                <input
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  maxLength={240}
                  placeholder="Написать в ЖивЧат…"
                  className="flex-1 comic-inset rounded-xl px-3 py-2 text-xs text-[#f5ebd4] focus:outline-none focus:border-[#ffbe3b]"
                />
                <button
                  type="submit"
                  disabled={busy || !draft.trim()}
                  className="rounded-xl bg-[#ffbe3b] text-[#0c0a12] px-3 py-2 disabled:opacity-35"
                >
                  <Send className="w-4 h-4" />
                </button>
              </form>
              </>
              )}
            </div>
          )}

          {/* FRIENDS & DIRECT TRADES */}
          {tab === "friends" && (
            <div className="space-y-3">
              <div className="space-y-2">
                <div className="text-xs font-display uppercase text-[#ffbe3b]">
                  Друзья ({friends.length})
                </div>
                {friends.length === 0 ? (
                  <div className="comic-inset rounded-xl p-3 text-[11px] text-[#a9a2b8]">
                    Откройте профиль любого игрока на остановке или в чате, чтобы добавить в друзья или предложить обмен!
                  </div>
                ) : (
                  friends.map((f) => (
                    <div
                      key={f.telegram_id}
                      className="comic-inset rounded-xl px-3 py-2 flex items-center justify-between gap-2"
                    >
                      <button
                        type="button"
                        onClick={() => {
                          onClose();
                          onInspectPlayer(f.telegram_id);
                        }}
                        className="text-left min-w-0 flex-1"
                      >
                        <div className="text-xs font-bold text-[#f5ebd4] truncate">
                          {f.race} {f.nickname} · Ур.{f.level}
                        </div>
                        <div className="text-[10px] text-[#7be4ba] truncate">
                          {f.current_place ?? "Скрыт"}{f.mood_status ? ` · «${f.mood_status}»` : ""}
                        </div>
                      </button>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() =>
                          void run(async () => {
                            const res = await api.removeFriend(f.telegram_id);
                            setFriends(res.friends);
                            onNotify(res.events[0] ?? "Удалён");
                          })
                        }
                        className="text-[10px] text-rose-300 font-bold shrink-0"
                      >
                        Убрать
                      </button>
                    </div>
                  ))
                )}
              </div>

              <div className="space-y-2">
                <div className="text-xs font-display uppercase text-[#54e3a7]">
                  Прямые обмены 1-на-1 ({trades.filter((t) => t.status === "pending").length})
                </div>
                {trades.length === 0 ? (
                  <div className="comic-inset rounded-xl p-3 text-[11px] text-[#a9a2b8]">
                    Активных предложений обмена пока нет.
                  </div>
                ) : (
                  trades.map((tr) => {
                    const isIncoming = tr.receiver_id === player.telegram_id;
                    return (
                      <div key={tr.id} className="comic-inset rounded-xl p-2.5 space-y-1.5 text-[11px]">
                        <div className="flex justify-between font-bold">
                          <span className="text-[#f5ebd4]">
                            {tr.sender_name} ↔ {tr.receiver_name}
                          </span>
                          <span className="text-[#ffbe3b] uppercase text-[9px]">{tr.status}</span>
                        </div>
                        <div className="text-[#d6d0c4]">
                          Даёт: {tr.offer_item_name ? `${tr.offer_item_name}×${tr.offer_item_qty} ` : ""}${tr.offer_cash ? `$${tr.offer_cash}` : ""}
                          {" · "}Просит: {tr.request_item_name ? `${tr.request_item_name}×${tr.request_item_qty} ` : ""}${tr.request_cash ? `$${tr.request_cash}` : ""}
                        </div>
                        {tr.status === "pending" && (
                          <div className="flex gap-1.5">
                            {isIncoming && (
                              <button
                                type="button"
                                disabled={busy}
                                onClick={() =>
                                  void run(async () => {
                                    const res = await api.respondTrade(tr.id, true);
                                    setTrades(res.trades);
                                    await onSync({ player: res.player, events: res.events });
                                  })
                                }
                                className="comic-btn-mint flex-1 rounded-lg py-1 text-[10px] font-display"
                              >
                                ПРИНЯТЬ
                              </button>
                            )}
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() =>
                                void run(async () => {
                                  const res = await api.respondTrade(tr.id, false);
                                  setTrades(res.trades);
                                  onNotify(res.events[0] ?? "Закрыто");
                                })
                              }
                              className="comic-btn-red flex-1 rounded-lg py-1 text-[10px] font-display"
                            >
                              {isIncoming ? "ОТКАЗ" : "ОТМЕНА"}
                            </button>
                          </div>
                        )}
                      </div>
                    );
                  })
                )}
              </div>

              {/* P2P Bounty Board ("Биржа поручений") */}
              {bounties && (
                <div className="soft-card rounded-2xl p-3 space-y-2.5">
                  <div className="text-xs font-semibold text-[#ffcf56]">
                    Биржа поручений (P2P)
                  </div>
                  <div className="flex gap-1.5">
                    <select
                      value={bItem}
                      onChange={(e) => setBItem(e.target.value)}
                      className="flex-1 min-w-0 rounded-lg bg-black/40 border border-white/12 px-2 py-1.5 text-[11px] text-[#f5ebd4]"
                    >
                      {bounties.catalog.map((c) => (
                        <option key={c.key} value={c.key}>{c.emoji} {c.name}</option>
                      ))}
                    </select>
                    <input
                      value={bQty}
                      onChange={(e) => setBQty(e.target.value.replace(/\D/g, "").slice(0, 2))}
                      className="w-10 rounded-lg bg-black/40 border border-white/12 px-1 py-1.5 text-[11px] text-center font-mono-num text-[#f5ebd4]"
                      placeholder="шт"
                    />
                    <input
                      value={bCash}
                      onChange={(e) => setBCash(e.target.value.replace(/\D/g, "").slice(0, 5))}
                      className="w-16 rounded-lg bg-black/40 border border-white/12 px-1.5 py-1.5 text-[11px] text-center font-mono-num text-[#ffcf56]"
                      placeholder="$"
                    />
                    <button
                      type="button"
                      disabled={busy || player.balance < (Number(bCash) || 20)}
                      onClick={() =>
                        void run(async () => {
                          const r = await api.createBounty(
                            bItem,
                            Math.max(1, Number(bQty) || 1),
                            Math.max(20, Number(bCash) || 20)
                          );
                          setBounties(r.bounties);
                          if (onLightPlayerSync) onLightPlayerSync(r.player, r.events);
                          else await onSync({ player: r.player, events: r.events });
                        })
                      }
                      className="rounded-lg bg-[#ffbe3b] text-[#0c0a12] px-2.5 text-[10px] font-bold shrink-0 disabled:opacity-35"
                    >
                      +
                    </button>
                  </div>
                  {bounties.open.length === 0 ? (
                    <div className="text-[11px] text-[#a9a2b8]">Открытых поручений пока нет.</div>
                  ) : (
                    bounties.open.map((b) => (
                      <div key={b.id} className="rounded-xl bg-white/[0.03] border border-white/[0.07] px-2.5 py-2 flex items-center justify-between gap-2 text-[11px]">
                        <div className="min-w-0">
                          <div className="font-medium text-[#f5ebd4] truncate">
                            {b.emoji} {b.item_name} ×{b.qty} · <span className="text-[#ffcf56]">${b.reward_cash}</span>
                          </div>
                          <div className="text-[10px] text-[#a9a2b8]">от {b.creator_name} · есть: {b.have}</div>
                        </div>
                        {b.is_mine ? (
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => void run(async () => { const r = await api.cancelBounty(b.id); setBounties(r.bounties); if (onLightPlayerSync) onLightPlayerSync(r.player, r.events); })}
                            className="rounded-lg bg-rose-500/20 text-rose-200 px-2 py-1 text-[10px] font-semibold shrink-0"
                          >
                            Снять
                          </button>
                        ) : (
                          <button
                            type="button"
                            disabled={busy || !b.can_fulfill}
                            onClick={() => void run(async () => { const r = await api.fulfillBounty(b.id); setBounties(r.bounties); await onSync({ player: r.player, events: r.events }); })}
                            className="rounded-lg bg-[#36c98e] text-[#07120d] px-2.5 py-1 text-[10px] font-bold shrink-0 disabled:opacity-30"
                          >
                            Сдать
                          </button>
                        )}
                      </div>
                    ))
                  )}
                </div>
              )}
            </div>
          )}

          {/* COMPANION PET */}
          {tab === "pet" && (
            <div className="space-y-3">
              {pet?.owned ? (
                <div className="comic-inset rounded-2xl p-4 space-y-3">
                  <div className="flex items-center gap-3">
                    <span className="h-14 w-14 rounded-2xl bg-[#241f35] border-2 border-[#ffbe3b] flex items-center justify-center text-3xl">
                      {pet.emoji}
                    </span>
                    <div>
                      <div className="font-display text-base text-[#ffbe3b]">{pet.name}</div>
                      <div className="text-[11px] font-semibold text-[#54e3a7]">{pet.perk}</div>
                    </div>
                  </div>
                  <div className="grid grid-cols-2 gap-2 text-[10px] font-bold">
                    <div className="rounded-lg bg-black/30 p-2">Сытость: {pet.hunger}%</div>
                    <div className="rounded-lg bg-black/30 p-2">Радость: {pet.happiness}%</div>
                  </div>
                  <div className="space-y-1.5">
                    <div className="text-[10px] font-bold uppercase text-[#a9a2b8]">Покормить из рюкзака:</div>
                    {foodItems.length === 0 ? (
                      <div className="text-xs text-[#a9a2b8]">Нет еды в рюкзаке — купите яблоко или кофе!</div>
                    ) : (
                      <div className="flex flex-wrap gap-1.5">
                        {foodItems.slice(0, 8).map((f) => (
                          <button
                            key={f.item_key}
                            type="button"
                            disabled={busy}
                            onClick={() =>
                              void run(async () => {
                                const res = await api.feedPet(f.item_key);
                                setPet(res.pet);
                                await onSync({ player: res.player, events: res.events });
                              })
                            }
                            className="comic-btn rounded-lg bg-[#221d33] px-2.5 py-1.5 text-[11px] text-[#f5ebd4]"
                          >
                            {f.emoji} {f.ru_name} ({f.quantity})
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              ) : (
                <div className="space-y-2.5">
                  <input
                    value={petName}
                    onChange={(e) => setPetName(e.target.value)}
                    placeholder="Кличка питомца (необязательно)"
                    maxLength={40}
                    className="w-full comic-inset rounded-xl px-3 py-2 text-xs text-[#f5ebd4]"
                  />
                  {(pet?.catalog ?? []).map((p) => (
                    <div key={p.key} className="comic-inset rounded-2xl p-3 flex items-center justify-between gap-2">
                      <div className="min-w-0">
                        <div className="font-display text-xs text-[#f5ebd4]">
                          {p.emoji} {p.name}
                        </div>
                        <div className="text-[10px] text-[#54e3a7] font-semibold">{p.perk}</div>
                      </div>
                      <button
                        type="button"
                        disabled={busy || player.balance < p.cost}
                        onClick={() =>
                          void run(async () => {
                            const res = await api.adoptPet(p.key, petName);
                            setPet(res.pet);
                            await onSync({ player: res.player, events: res.events });
                          })
                        }
                        className="comic-btn-gold shrink-0 rounded-xl px-3 py-1.5 text-xs font-mono-num disabled:opacity-35"
                      >
                        ${p.cost}
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* GARAGE & TAXI */}
          {tab === "garage" && garage && (
            <div className="space-y-3">
              <div className="comic-paper rounded-2xl p-3 flex items-center justify-between gap-2">
                <div>
                  <div className="font-display text-xs text-[#07060b] uppercase">
                    Гараж · Ур. {garage.level}/3
                  </div>
                  <div className="text-[11px] font-bold text-[#3f374f]">
                    Рейсов выполнено: {garage.rides_done}
                  </div>
                </div>
                {garage.upgrade_cost && (
                  <button
                    type="button"
                    disabled={busy || player.balance < garage.upgrade_cost}
                    onClick={() =>
                      void run(async () => {
                        const res = await api.garageAction("upgrade");
                        setGarage(res.garage);
                        await onSync({ player: res.player, events: res.events });
                      })
                    }
                    className="comic-btn-gold rounded-xl px-3 py-1.5 text-[10px] font-display disabled:opacity-35"
                  >
                    АПГРЕЙД ${garage.upgrade_cost}
                  </button>
                )}
              </div>

              <button
                type="button"
                disabled={busy || garage.cooldown_seconds > 0}
                onClick={() =>
                  void run(async () => {
                    const res = await api.runTaxiGig();
                    setGarage(res.garage);
                    await onSync({ player: res.player, events: res.events });
                  })
                }
                className="comic-btn-mint w-full rounded-xl py-2.5 text-xs font-display uppercase disabled:opacity-40"
              >
                {garage.cooldown_seconds > 0
                  ? `Следующий заказ через ${garage.cooldown_seconds}с`
                  : "Выехать на заказ такси"}
              </button>

              <div className="space-y-2">
                {garage.cars.map((c) => (
                  <div key={c.key} className="comic-inset rounded-xl p-3 flex items-center justify-between gap-2">
                    <div>
                      <div className="text-xs font-bold text-[#f5ebd4]">
                        {c.emoji} {c.name}
                      </div>
                      <div className="text-[10px] text-[#54e3a7]">Базовая ставка: ${c.base_pay}/рейс</div>
                    </div>
                    {c.active ? (
                      <span className="comic-tag bg-[#36c98e] px-2 py-0.5 text-[9px] font-display text-[#07120d]">
                        <span>АКТИВЕН</span>
                      </span>
                    ) : (
                      <button
                        type="button"
                        disabled={busy || !c.unlocked}
                        onClick={() =>
                          void run(async () => {
                            const res = await api.garageAction("select", c.key);
                            setGarage(res.garage);
                            onNotify(res.events[0] ?? "Выбрано");
                          })
                        }
                        className="comic-btn-gold rounded-lg px-2.5 py-1 text-[10px] font-display disabled:opacity-35"
                      >
                        {c.unlocked ? "ВЫБРАТЬ" : "ЗАКРЫТО"}
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* FISH JOURNAL, FACTORY CONVEYOR & TITLES */}
          {tab === "collection" && (
            <div className="space-y-3">
              {/* Factory Conveyor Mini-Game */}
              <div className="comic-inset rounded-2xl p-3 space-y-2 border border-[#ffbe3b]/35">
                <div className="flex items-center justify-between">
                  <span className="font-display text-xs text-[#ffbe3b] uppercase">
                    ⚙️ Конвейер Электрозавода
                  </span>
                  {conveyorSeq && (
                    <span className="text-[10px] font-mono-num text-[#54e3a7]">
                      {conveyorAns.length}/{conveyorSeq.length}
                    </span>
                  )}
                </div>
                {!conveyorSeq ? (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() =>
                      void run(async () => {
                        const res = await api.startConveyor();
                        setConveyorSeq(res.sequence);
                        setConveyorAns([]);
                      })
                    }
                    className="comic-btn-gold w-full rounded-xl py-2 text-xs font-display uppercase"
                  >
                    Начать смену (6 деталей)
                  </button>
                ) : (
                  <div className="space-y-2.5">
                    <div className="flex items-center justify-center gap-1.5 text-xl bg-black/35 rounded-xl py-2">
                      {conveyorSeq.map((p, i) => (
                        <span
                          key={i}
                          className={`px-1.5 py-0.5 rounded-lg ${
                            i === conveyorAns.length
                              ? "bg-[#ffbe3b] scale-110"
                              : i < conveyorAns.length
                              ? "opacity-40"
                              : ""
                          }`}
                        >
                          {PART_UI[p]?.emoji}
                        </span>
                      ))}
                    </div>
                    <div className="grid grid-cols-4 gap-1.5">
                      {Object.entries(PART_UI).map(([k, info]) => (
                        <button
                          key={k}
                          type="button"
                          disabled={busy}
                          onClick={() => {
                            const next = [...conveyorAns, k];
                            setConveyorAns(next);
                            if (next.length >= conveyorSeq.length) {
                              void run(async () => {
                                const res = await api.finishConveyor(next);
                                setConveyorSeq(null);
                                setConveyorAns([]);
                                await onSync({ player: res.player, events: res.events });
                              });
                            }
                          }}
                          className="comic-btn rounded-xl bg-[#221d33] py-2 text-center"
                        >
                          <div className="text-lg">{info.emoji}</div>
                          <div className="text-[9px] text-[#d6d0c4]">{info.label}</div>
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              {/* Fish Encyclopedia */}
              {journal && (
                <div className="comic-inset rounded-2xl p-3 space-y-2">
                  <div className="flex items-center justify-between text-xs font-display text-[#54e3a7]">
                    <span>Энциклопедия рыбака</span>
                    <span>{journal.unique_count}/{journal.total_species}</span>
                  </div>
                  <div className="grid grid-cols-5 gap-1.5 text-center">
                    {journal.species.map((s) => (
                      <div
                        key={s.key}
                        className={`rounded-xl p-1.5 border ${
                          s.discovered
                            ? "bg-[#162d26] border-[#36c98e]/60"
                            : "bg-black/30 border-[#07060b] opacity-40"
                        }`}
                      >
                        <div className="text-lg">{s.discovered ? s.emoji : "❔"}</div>
                        <div className="text-[9px] font-mono-num text-[#f5ebd4]">{s.caught_count}</div>
                      </div>
                    ))}
                  </div>
                  <div className="space-y-1.5">
                    {journal.milestones.map((m) => (
                      <div key={m.count} className="flex items-center justify-between text-[11px] bg-black/25 rounded-lg px-2.5 py-1.5">
                        <span className="text-[#f5ebd4]">
                          {m.count} видов: {m.title} (+${m.money})
                        </span>
                        {m.claimed ? (
                          <span className="text-[#54e3a7] font-bold">✓</span>
                        ) : (
                          <button
                            type="button"
                            disabled={busy || !m.unlocked}
                            onClick={() =>
                              void run(async () => {
                                const res = await api.claimFishMilestone(m.count);
                                setJournal(res.journal);
                                await onSync({ player: res.player, events: res.events });
                              })
                            }
                            className="comic-btn-gold rounded px-2 py-0.5 text-[10px] font-display disabled:opacity-30"
                          >
                            ЗАБРАТЬ
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Titles, Frames & Mood Status */}
              {titles && (
                <div className="comic-inset rounded-2xl p-3 space-y-2.5">
                  <div className="text-xs font-display uppercase text-[#ffbe3b]">
                    Титул, рамка и статус
                  </div>
                  <div className="flex gap-1.5">
                    <input
                      value={moodDraft}
                      onChange={(e) => setMoodDraft(e.target.value)}
                      maxLength={80}
                      placeholder="Статус: ищу дуэль / еду в Горный"
                      className="flex-1 rounded-lg bg-black/35 border border-[#07060b] px-2.5 py-1.5 text-[11px] text-[#f5ebd4]"
                    />
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() =>
                        void run(async () => {
                          const res = await api.setTitles({ mood_status: moodDraft });
                          setTitles(res.titles);
                          if (onLightPlayerSync) onLightPlayerSync(res.player, res.events);
                          else await onSync({ player: res.player, events: res.events });
                        })
                      }
                      className="comic-btn-mint rounded-lg px-2.5 text-[10px] font-display"
                    >
                      OK
                    </button>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {titles.titles.map((t) => (
                      <button
                        key={t.key}
                        type="button"
                        disabled={busy || !t.unlocked}
                        onClick={() =>
                          void run(async () => {
                            const res = await api.setTitles({ title_key: t.key });
                            setTitles(res.titles);
                            if (onLightPlayerSync) onLightPlayerSync(res.player, res.events);
                            else await onSync({ player: res.player, events: res.events });
                          })
                        }
                        className={`rounded-lg px-2 py-1 text-[10px] font-bold border disabled:opacity-30 ${
                          titles.active_title === t.key
                            ? "bg-[#ffbe3b] text-[#07060b] border-[#07060b]"
                            : "bg-[#1a1626] text-[#d6d0c4] border-[#07060b]"
                        }`}
                      >
                        {t.label}
                      </button>
                    ))}
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {titles.frames.map((f) => (
                      <button
                        key={f.key}
                        type="button"
                        disabled={busy || !f.unlocked}
                        onClick={() =>
                          void run(async () => {
                            const res = await api.setTitles({ frame_key: f.key });
                            setTitles(res.titles);
                            if (onLightPlayerSync) onLightPlayerSync(res.player, res.events);
                            else await onSync({ player: res.player, events: res.events });
                          })
                        }
                        className={`rounded-lg px-2 py-1 text-[10px] font-bold border disabled:opacity-30 ${
                          titles.active_frame === f.key
                            ? "bg-[#36c98e] text-[#07120d] border-[#07060b]"
                            : "bg-[#1a1626] text-[#d6d0c4] border-[#07060b]"
                        }`}
                      >
                        Рамка: {f.label}
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* BLACK MARKET & LOTTERY 19:45 */}
          {tab === "market" && (
            <div className="space-y-3">
              {bm && (
                <div className="soft-card rounded-2xl p-3.5 space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <div className="text-xs font-semibold text-[#ffcf56]">
                      Тайный Чёрный Рынок {bm.night_bonus_active ? "· Ночь -5%" : ""}
                    </div>
                    <span className="text-[10px] font-mono-num text-[#a9a2b8]">
                      Обновится через {Math.ceil(bm.seconds_left / 60)}м
                    </span>
                  </div>
                  <div className="space-y-2">
                    {bm.deals.map((d) => (
                      <div key={d.slot} className="rounded-xl bg-white/[0.03] border border-white/[0.07] px-3 py-2 flex items-center justify-between gap-2">
                        <div className="min-w-0">
                          <div className="text-xs font-medium text-[#f5ebd4] truncate">{d.emoji} {d.name} ×{d.qty}</div>
                          <div className="text-[10px] text-[#54e3a7]">Скидка -{d.discount_pct}%</div>
                        </div>
                        <button
                          type="button"
                          disabled={busy || d.bought || player.balance < d.price}
                          onClick={() => void run(async () => { const r = await api.buyBlackMarketDeal(d.slot); setBm(r.market); await onSync({ player: r.player, events: r.events }); })}
                          className="rounded-lg bg-[#ffbe3b] text-[#0c0a12] px-3 py-1.5 text-[11px] font-mono-num font-bold shrink-0 disabled:opacity-35"
                        >
                          {d.bought ? "Куплено" : `$${d.price}`}
                        </button>
                      </div>
                    ))}
                  </div>
                  <div className="rounded-xl bg-rose-500/10 border border-rose-400/25 px-3 py-2 flex items-center justify-between gap-2">
                    <div className="min-w-0">
                      <div className="text-[11px] font-semibold text-rose-200">
                        Горячий спрос (+55%): {bm.hot_demand.emoji} {bm.hot_demand.name}
                      </div>
                      <div className="text-[10px] text-[#a9a2b8]">
                        ${bm.hot_demand.price_each}/шт. · в рюкзаке: {bm.hot_demand.have}
                      </div>
                    </div>
                    <button
                      type="button"
                      disabled={busy || bm.hot_demand.have < 1}
                      onClick={() => void run(async () => { const r = await api.sellHotDemand(1); setBm(r.market); await onSync({ player: r.player, events: r.events }); })}
                      className="rounded-lg bg-[#36c98e] text-[#07120d] px-2.5 py-1.5 text-[10px] font-bold shrink-0 disabled:opacity-35"
                    >
                      Сдать 1
                    </button>
                  </div>
                </div>
              )}

              {lottery && (
                <div className="soft-card rounded-2xl p-3.5 space-y-2">
                  <div className="flex items-center justify-between">
                    <div className="text-xs font-semibold text-[#f5ebd4]">Лотерея 19:45</div>
                    <span className="font-mono-num text-xs font-bold text-[#ffcf56]">
                      Банк: ${lottery.pot}
                    </span>
                  </div>
                  <div className="text-[11px] text-[#a9a2b8]">
                    Билетов всего: {lottery.total_tickets} · Ваших сегодня: {lottery.my_tickets}/{lottery.max_per_day}
                  </div>
                  {lottery.last_winner && (
                    <div className="rounded-lg bg-white/[0.04] px-2.5 py-1.5 text-[10px] text-[#54e3a7]">
                      Прошлый победитель ({lottery.last_winner.day_key}): <b>{lottery.last_winner.winner_name}</b> (+${lottery.last_winner.pot})
                    </div>
                  )}
                  <button
                    type="button"
                    disabled={busy || lottery.my_tickets >= lottery.max_per_day || player.balance < lottery.ticket_price}
                    onClick={() => void run(async () => { const r = await api.buyLotteryTicket(); setLottery(r.lottery); if (onLightPlayerSync) onLightPlayerSync(r.player, r.events); else await onSync({ player: r.player, events: r.events }); })}
                    className="w-full rounded-xl bg-[#ffbe3b] text-[#0c0a12] py-2 text-xs font-bold disabled:opacity-35"
                  >
                    Купить билет (${lottery.ticket_price})
                  </button>
                </div>
              )}
            </div>
          )}

          {/* CAREERS & PROFESSIONS */}
          {tab === "career" && career && (
            <div className="space-y-3">
              {career.chosen && (
                <div className="soft-card rounded-2xl p-3.5 space-y-2">
                  <div className="flex items-center justify-between">
                    <div>
                      <div className="text-sm font-semibold text-[#f5ebd4]">
                        {career.emoji} {career.name} · Ур. {career.level}/5
                      </div>
                      <div className="text-[11px] text-[#54e3a7]">{career.perk}</div>
                    </div>
                    <span className="text-[10px] font-mono-num text-[#a9a2b8]">
                      Смен: {career.shifts_done}
                    </span>
                  </div>
                  <button
                    type="button"
                    disabled={busy || career.cooldown_seconds > 0}
                    onClick={() => void run(async () => { const r = await api.doCareerShift(); setCareer(r.career); await onSync({ player: r.player, events: r.events }); })}
                    className="w-full rounded-xl bg-[#36c98e] text-[#07120d] py-2 text-xs font-bold disabled:opacity-40"
                  >
                    {career.cooldown_seconds > 0
                      ? `Перерыв (${career.cooldown_seconds}с)`
                      : "Выйти на проф. смену"}
                  </button>
                </div>
              )}
              <div className="space-y-2">
                {career.catalog.map((c) => {
                  const isCurr = career.career_key === c.key;
                  return (
                    <div key={c.key} className="soft-card rounded-2xl px-3.5 py-2.5 flex items-center justify-between gap-2">
                      <div className="min-w-0">
                        <div className="text-xs font-semibold text-[#f5ebd4]">{c.emoji} {c.name}</div>
                        <div className="text-[10px] text-[#a9a2b8] truncate">{c.perk}</div>
                      </div>
                      {isCurr ? (
                        <span className="text-[10px] font-semibold text-[#54e3a7] shrink-0">Активна</span>
                      ) : (
                        <button
                          type="button"
                          disabled={busy || (career.chosen && player.balance < 150)}
                          onClick={() => void run(async () => { const r = await api.selectCareer(c.key); setCareer(r.career); await onSync({ player: r.player, events: r.events }); })}
                          className="rounded-lg bg-[#ffbe3b] text-[#0c0a12] px-2.5 py-1 text-[10px] font-bold shrink-0 disabled:opacity-35"
                        >
                          {career.chosen ? "$150" : "Выбрать"}
                        </button>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* GOLDEN TICKET 19:45 CLUB, 7-DAY STREAK & NPC ORDERS */}
          {tab === "club" && (
            <div className="space-y-3">
              {club && (
                <div className="rounded-2xl bg-gradient-to-br from-[#2f2310] via-[#211926] to-[#13101d] border-2 border-[#ffcf56]/80 shadow-[0_0_16px_rgba(255,207,86,0.2)] p-3.5 space-y-2.5">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="font-display text-sm text-[#ffcf56] uppercase flex items-center gap-1.5">
                        <span>✦ {club.name}</span>
                      </div>
                      <div className="text-[10px] font-bold text-[#f5ebd4]/80 mt-0.5">
                        {club.active
                          ? `Активен ещё ${club.days_left} дн.`
                          : `Клубный абонемент за игровые доллары · ${club.duration_days} дней`}
                      </div>
                    </div>
                    <span
                      className={`comic-tag px-2 py-0.5 text-[9px] font-display shrink-0 ${
                        club.active ? "bg-[#36c98e] text-[#07120d]" : "bg-[#2a2335] text-[#ffcf56]"
                      }`}
                    >
                      <span>{club.active ? "АКТИВЕН" : `$${club.price_cash}`}</span>
                    </span>
                  </div>
                  <ul className="space-y-1 text-[10.5px] text-[#f5ebd4]/90 leading-snug">
                    {club.perks.map((p) => (
                      <li key={p} className="flex items-start gap-1.5">
                        <span className="text-[#ffcf56] shrink-0">✦</span>
                        <span>{p}</span>
                      </li>
                    ))}
                  </ul>
                  <button
                    type="button"
                    disabled={busy || player.balance < club.price_cash}
                    onClick={() =>
                      void run(async () => {
                        const res = await api.buyPass1945();
                        setClub(res.club);
                        await onSync({ player: res.player, events: res.events });
                      })
                    }
                    className="comic-btn-gold w-full rounded-xl py-2 text-xs font-display uppercase disabled:opacity-35"
                  >
                    {club.active
                      ? `ПРОДЛИТЬ +${club.duration_days} ДН. ($${club.price_cash})`
                      : `ОФОРМИТЬ ЗА $${club.price_cash}`}
                  </button>
                </div>
              )}

              {streak && (
                <div className="comic-inset rounded-2xl p-3 space-y-2">
                  <div className="flex items-center justify-between text-xs font-display">
                    <span className="text-[#ffbe3b] uppercase">Серия входов · 7 дней</span>
                    <span className="font-mono-num text-[#54e3a7]">Подряд: {streak.streak}</span>
                  </div>
                  <div className="grid grid-cols-7 gap-1 text-center">
                    {streak.rewards.map((r) => {
                      const done = streak.claimed_today
                        ? r.day <= ((streak.streak - 1) % 7) + 1
                        : r.day < streak.next_day;
                      const isToday = !streak.claimed_today && r.day === streak.next_day;
                      return (
                        <div
                          key={r.day}
                          title={r.label}
                          className={`rounded-lg py-1.5 border text-[9px] font-bold ${
                            done
                              ? "bg-[#152d25] border-[#36c98e] text-[#54e3a7]"
                              : isToday
                              ? "bg-[#352611] border-[#ffcf56] text-[#ffcf56]"
                              : "bg-black/25 border-[#07060b] text-[#a9a2b8]"
                          }`}
                        >
                          <div>Д{r.day}</div>
                          <div className="text-[8px] font-mono-num">${r.money}</div>
                        </div>
                      );
                    })}
                  </div>
                  {!streak.claimed_today ? (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() =>
                        void run(async () => {
                          const res = await api.claimDailyStreak();
                          setStreak(res.streak);
                          await onSync({ player: res.player, events: res.events });
                        })
                      }
                      className="comic-btn-mint w-full rounded-xl py-2 text-xs font-display uppercase"
                    >
                      ЗАБРАТЬ ДЕНЬ {streak.next_day}
                    </button>
                  ) : (
                    <div className="text-center text-[10px] font-bold text-[#54e3a7]">
                      ✓ Сегодняшняя награда уже получена!
                    </div>
                  )}
                </div>
              )}

              <div className="comic-inset rounded-2xl p-3 space-y-2">
                <div className="text-xs font-display uppercase text-[#ffbe3b]">
                  Заказы NPC на сегодня
                </div>
                {orders.length === 0 ? (
                  <div className="text-[11px] text-[#a9a2b8]">Загружаем заказы…</div>
                ) : (
                  <div className="space-y-2">
                    {orders.map((o) => (
                      <div
                        key={o.key}
                        className="rounded-xl bg-black/30 px-2.5 py-2 flex items-center justify-between gap-2"
                      >
                        <div className="min-w-0">
                          <div className="text-[11px] font-bold text-[#f5ebd4] truncate">
                            {o.emoji} {o.item_name} ×{o.qty} ·{" "}
                            <span className="text-[#54e3a7]">{o.npc}</span>
                          </div>
                          <div className="text-[10px] text-[#a9a2b8] font-mono-num">
                            Есть: {o.have}/{o.qty} · Награда: ${o.money}, +{o.xp} XP
                          </div>
                        </div>
                        {o.completed ? (
                          <span className="text-[10px] font-display text-[#54e3a7] shrink-0">✓</span>
                        ) : (
                          <button
                            type="button"
                            disabled={busy || !o.can_claim}
                            onClick={() =>
                              void run(async () => {
                                const res = await api.claimCityOrder(o.key);
                                setOrders(res.orders);
                                await onSync({ player: res.player, events: res.events });
                              })
                            }
                            className="comic-btn-gold shrink-0 rounded-lg px-2.5 py-1 text-[10px] font-display disabled:opacity-30"
                          >
                            СДАТЬ
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {express && (
                <div className="soft-card rounded-2xl p-3 space-y-2">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold text-[#ffcf56]">Гонка Экспресса ({express.week_key})</span>
                    <span className="font-mono-num text-[#54e3a7]">{express.my_points} очк.</span>
                  </div>
                  <p className="text-[10px] text-[#a9a2b8] leading-snug">{express.prizes_note}</p>
                  {express.standings.length === 0 ? (
                    <div className="text-[11px] text-[#a9a2b8]">Неделя только началась — станьте первым!</div>
                  ) : (
                    express.standings.slice(0, 5).map((r) => (
                      <div key={r.user_id} className="flex items-center justify-between text-[11px]">
                        <span className="text-[#f5ebd4] truncate">{r.place}. {r.race} {r.nickname}</span>
                        <span className="font-mono-num text-[#ffcf56] shrink-0">{r.points}</span>
                      </div>
                    ))
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
