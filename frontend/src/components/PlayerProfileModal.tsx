import { useEffect, useState } from "react";
import {
  Gift,
  Heart,
  HeartPulse,
  Home,
  MapPin,
  Send,
  Shield,
  Skull,
  Swords,
  Users,
  X,
} from "lucide-react";
import { api } from "../lib/api";
import { getAvatarFrameClass, getGameIcon } from "../lib/art";
import { InventoryEntry, Player, PublicPlayerCard } from "../types/game";
import { PlayerAvatar } from "./PlayerAvatar";
import { haptic } from "../lib/telegram";

interface Props {
  targetId: number;
  viewer: Player;
  inventory: InventoryEntry[];
  onClose: () => void;
  onHealPlayer: (targetId: number) => Promise<void>;
  onTransferMoney: (targetId: number, amount: number) => Promise<void>;
  onGiftItem: (targetId: number, itemKey: string, qty: number) => Promise<void>;
  onAttackPlayer: (targetId: number, weapon: "gun" | "poison") => Promise<void>;
  onChallengeDuel?: (targetId: number, stake: number) => Promise<void>;
}

const RANK_LABELS: Record<number, string> = {
  0: "Житель",
  1: "VIP",
  2: "Админ",
  3: "Создатель",
};

export function PlayerProfileModal({
  targetId,
  viewer,
  inventory,
  onClose,
  onHealPlayer,
  onTransferMoney,
  onGiftItem,
  onAttackPlayer,
  onChallengeDuel,
}: Props) {
  const [card, setCard] = useState<PublicPlayerCard | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [sendAmountText, setSendAmountText] = useState("25");
  const [duelStake, setDuelStake] = useState<number>(50);
  const [giftKey, setGiftKey] = useState(inventory[0]?.item_key ?? "");
  const [giftQtyText, setGiftQtyText] = useState("1");

  const loadCard = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.inspectPlayer(targetId);
      setCard(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось загрузить профиль");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadCard();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [targetId]);

  const pillCount = inventory.find((i) => i.item_key === "pill")?.quantity ?? 0;
  const gunCount = inventory.find((i) => i.item_key === "gun")?.quantity ?? 0;
  const poisonCount = inventory.find((i) => i.item_key === "poison")?.quantity ?? 0;
  const giftable = inventory.filter((i) => i.quantity > 0);
  const activeGiftItem =
    giftable.find((g) => g.item_key === giftKey) ?? giftable[0] ?? null;
  const activeGiftKey = activeGiftItem?.item_key ?? "";
  const maxGiftQty = Math.min(100, activeGiftItem?.quantity ?? 1);
  const parsedGiftQty = Math.max(1, Math.min(maxGiftQty, Math.floor(Number(giftQtyText) || 1)));
  const pvpBlockedReason = card?.is_imprisoned
    ? "Цель сейчас под охраной в тюрьме"
    : card?.is_in_transit
    ? "Цель сейчас находится в поездке"
    : card && !card.is_ready && !card.same_place
    ? "Игрок отключил боевую готовность (нужно находиться в одной локации)"
    : null;

  const isSelf = viewer.telegram_id === targetId;
  const parsedAmount = Math.max(1, Math.min(1_000_000, Math.floor(Number(sendAmountText) || 0)));

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    haptic("medium");
    try {
      await fn();
      await loadCard();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-40 bg-black/80 backdrop-blur-sm flex items-end sm:items-center justify-center">
      <div className="w-full max-w-lg max-h-[88vh] comic-panel modal-pop rounded-t-3xl sm:rounded-3xl flex flex-col overflow-hidden">
        <div className="flex items-center justify-between px-4 py-3.5 bg-[#120f1c] border-b-[2.5px] border-[#07060b]">
          <div className="flex items-center gap-2.5">
            <img
              src={getGameIcon("quest_board")}
              alt=""
              className="h-9 w-9 object-contain comic-sticker shrink-0"
            />
            <h2 className="font-display text-lg text-[#fff7e6] uppercase tracking-wide">
              Личное дело
            </h2>
          </div>
          <button
            onClick={onClose}
            className="tactile-btn h-9 w-9 rounded-xl bg-[#241f35] border-2 border-[#07060b] shadow-[2px_2px_0_#07060b] hover:bg-[#312b47] flex items-center justify-center text-[#fff7e6]"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          {loading ? (
            <div className="py-12 text-center text-xs text-[#9aa0b4]">
              Открываем личное дело…
            </div>
          ) : error || !card ? (
            <div className="rounded-2xl bg-rose-500/15 border border-rose-400/30 p-4 text-xs text-rose-200">
              {error ?? "Житель не найден"}
            </div>
          ) : (
            <>
              <div className="flex items-center gap-4">
                <PlayerAvatar
                  race={card.race}
                  displayEmoji={card.display_emoji}
                  photoFileId={card.photo_file_id}
                  telegramId={card.telegram_id}
                  alt={card.nickname}
                  sizeClass="h-24 w-24"
                  roundedClass="rounded-2xl"
                  borderClass={getAvatarFrameClass(
                    card.frame_key,
                    card.pass_1945_active,
                    "border border-[#efb15c]/40"
                  )}
                  showEffectRing
                />

                <div className="min-w-0 flex-1 space-y-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-display text-xl font-bold text-[#f4efe6] truncate">
                      {card.nickname}
                    </span>
                    {card.pass_1945_active && (
                      <span className="rounded bg-[#ffcf56] border border-[#07060b] px-1.5 py-0.5 text-[9px] font-display font-black text-[#07060b]">
                        ✦ 19:45
                      </span>
                    )}
                    <span className="rounded bg-amber-300/15 border border-amber-300/30 px-1.5 py-0.5 text-[10px] font-bold text-[#efb15c]">
                      {RANK_LABELS[card.rank] ?? "Житель"}
                    </span>
                    {card.story_title && (
                      <span
                        title={card.story_perk_label ?? undefined}
                        className="rounded bg-[#36c98e]/18 border border-[#36c98e]/45 px-1.5 py-0.5 text-[10px] font-bold text-[#68d3a5]"
                      >
                        ★ {card.story_title}
                      </span>
                    )}
                  </div>
                  {card.story_perk_label && (
                    <div className="text-[10px] font-semibold text-[#68d3a5]">
                      Бонус финала: {card.story_perk_label}
                    </div>
                  )}
                  <div className="flex flex-wrap gap-2 text-xs text-[#9aa0b4]">
                    <span>Ур.{card.level}</span>
                    {card.balance !== null && (
                      <span className="font-mono-num text-[#efb15c] font-bold">
                        · ${card.balance.toLocaleString("ru-RU")}
                      </span>
                    )}
                    <span className="inline-flex items-center gap-1 text-rose-300">
                      · {card.is_dead ? <Skull className="w-3 h-3" /> : <Heart className="w-3 h-3" />}
                      {card.health} HP
                    </span>
                  </div>
                  {card.current_place && (
                    <div className="text-[11px] text-[#7ecba1] flex items-center gap-1">
                      <MapPin className="w-3 h-3" />
                      <span>
                        {card.current_place}
                        {card.same_place ? " (рядом с вами)" : ""}
                      </span>
                    </div>
                  )}
                </div>
              </div>

              <div className="rounded-2xl comic-paper p-3.5 space-y-2 text-xs">
                <p className="text-[#1a1526] italic font-bold">«{card.bio}»</p>
                <div className="flex flex-wrap gap-1.5 pt-1 text-[11px] font-bold text-[#141020]">
                  {card.clan_name && (
                    <span className="inline-flex items-center gap-1 rounded-lg bg-[#fff8ea] border border-[#07060b] px-2 py-0.5">
                      <Users className="w-3 h-3 text-[#b45309]" />
                      {card.clan_name}
                    </span>
                  )}
                  {card.home_summary && (
                    <span className="inline-flex items-center gap-1 rounded-lg bg-[#fff8ea] border border-[#07060b] px-2 py-0.5">
                      <Home className="w-3 h-3 text-[#1a8a52]" />
                      {card.home_summary}
                    </span>
                  )}
                  <span className="inline-flex items-center gap-1 rounded-lg bg-[#fff8ea] border border-[#07060b] px-2 py-0.5">
                    <Shield className="w-3 h-3 text-[#2563eb]" />
                    {card.is_ready ? "Боевая готовность: ВКЛ" : "Мирный режим"}
                  </span>
                  {((card.duel_wins ?? 0) > 0 || (card.duel_losses ?? 0) > 0) && (
                    <span className="inline-flex items-center gap-1 rounded-lg bg-[#ffbe3b] border border-[#07060b] px-2 py-0.5 text-[#120e1b]">
                      ⚔️ Дуэли: {card.duel_wins ?? 0}В / {card.duel_losses ?? 0}П
                    </span>
                  )}
                  {(card.tower_best_floor ?? 0) > 0 && (
                    <span className="inline-flex items-center gap-1 rounded-lg bg-[#4be39b] border border-[#07060b] px-2 py-0.5 text-[#091c12]">
                      🗼 Башня: {card.tower_best_floor} эт.
                    </span>
                  )}
                  {card.pet_summary && (
                    <span className="inline-flex items-center gap-1 rounded-lg bg-[#fff8ea] border border-[#07060b] px-2 py-0.5">
                      🐾 {card.pet_summary}
                    </span>
                  )}
                  {card.mood_status && (
                    <span className="inline-flex items-center gap-1 rounded-lg bg-[#241f35] border border-[#07060b] px-2 py-0.5 text-[#ffbe3b]">
                      💬 {card.mood_status}
                    </span>
                  )}
                  {card.inviter_nickname && (
                    <span className="inline-flex items-center gap-1 rounded-lg bg-[#fff8ea] border border-[#07060b] px-2 py-0.5">
                      🤝 Пригласил: {card.inviter_nickname}
                    </span>
                  )}
                </div>
                <div className="flex flex-wrap gap-3 pt-1 text-[10px] font-semibold text-[#5a506e]">
                  <span>
                    В городе с{" "}
                    {new Date(card.created_at).toLocaleDateString("ru-RU", {
                      day: "numeric",
                      month: "short",
                      year: "numeric",
                    })}
                  </span>
                  <span>
                    · В сети:{" "}
                    {new Date(card.last_seen_at).toLocaleString("ru-RU", {
                      day: "numeric",
                      month: "short",
                      hour: "2-digit",
                      minute: "2-digit",
                    })}
                  </span>
                </div>
              </div>

              {(card.showcase_items?.length ?? 0) > 0 && (
                <div className="rounded-2xl comic-inset p-3 space-y-2 border-[2px] border-[#07060b]">
                  <div className="text-[10px] font-display uppercase text-[#ffbe3b]">
                    Витрина трофеев
                  </div>
                  <div className="grid grid-cols-4 gap-1.5">
                    {(card.showcase_items ?? []).slice(0, 4).map((it) => (
                      <div
                        key={it.item_key}
                        className="rounded-xl bg-[#1a1626] border border-[#ffbe3b]/35 p-2 text-center space-y-0.5"
                      >
                        <div className="text-xl leading-none">{it.emoji}</div>
                        <div className="text-[9px] font-bold text-[#f5ebd4] truncate">
                          {it.ru_name}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {!isSelf && !viewer.is_dead && !viewer.is_imprisoned && (
                <div className="space-y-3">
                  {/* Add Friend & Quick Trade Offer */}
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() =>
                        void run(async () => {
                          try {
                            await api.addFriend(card.telegram_id);
                          } catch {
                            // ignore duplicate
                          }
                        })
                      }
                      className="comic-btn-mint flex-1 rounded-xl py-2 text-[11px] font-display uppercase"
                    >
                      🤝 В друзья
                    </button>
                    {giftable.length > 0 && (
                      <button
                        type="button"
                        disabled={busy || !activeGiftKey}
                        onClick={() =>
                          void run(async () => {
                            try {
                              await api.offerTrade({
                                target_id: card.telegram_id,
                                offer_item_key: activeGiftKey,
                                offer_item_qty: 1,
                                request_cash: Math.max(10, parsedAmount),
                              });
                            } catch {
                              // handled by parent or invalid input
                            }
                          })
                        }
                        className="comic-btn-gold flex-1 rounded-xl py-2 text-[11px] font-display uppercase"
                      >
                        🔄 Обмен (${parsedAmount})
                      </button>
                    )}
                  </div>

                  {/* Tactical Same-Street PvP Duel Challenge */}
                  {onChallengeDuel && card.profile_type === "public" && !card.is_dead && (
                    <div className="rounded-2xl comic-inset border-[2.5px] border-[#07060b] shadow-[4px_4px_0_#07060b] p-3.5 space-y-2.5 bg-gradient-to-br from-[#2a192c] via-[#1c162b] to-[#130f1e]">
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2 min-w-0">
                          <img
                            src={getGameIcon("street_duel")}
                            alt=""
                            className="h-8 w-8 object-contain comic-sticker shrink-0"
                          />
                          <div className="text-xs font-extrabold text-[#ffbe3b] uppercase tracking-wide flex items-center gap-1.5">
                            <Swords className="w-3.5 h-3.5 text-[#ff5a79]" />
                            <span>Уличная дуэль</span>
                          </div>
                        </div>
                        <span
                          className={`comic-tag px-2 py-0.5 text-[10px] ${
                            card.same_place
                              ? "bg-[#4be39b] text-[#091c12]"
                              : "bg-[#241f35] text-[#a69eb8]"
                          }`}
                        >
                          {card.same_place ? "РЯДОМ" : "ДРУГАЯ УЛИЦА"}
                        </span>
                      </div>

                      {!card.same_place ? (
                        <p className="text-[11px] text-[#9aa0b4]">
                          Вызвать на дуэль можно только находясь на одной улице/остановке с игроком.
                        </p>
                      ) : card.is_imprisoned || card.is_in_transit ? (
                        <p className="text-[11px] text-rose-200/80">
                          {card.is_imprisoned ? "Игрок в тюрьме" : "Игрок уже в поездке"}
                        </p>
                      ) : (
                        <>
                          <div className="flex items-center gap-1.5 flex-wrap">
                            <span className="text-[10px] text-[#9aa0b4] mr-1">Ставка:</span>
                            {[0, 50, 200, 500].map((s) => (
                              <button
                                key={s}
                                type="button"
                                onClick={() => setDuelStake(s)}
                                className={`rounded-lg px-2 py-1 text-[10px] font-mono-num font-bold border ${
                                  duelStake === s
                                    ? "bg-[#efb15c] text-[#12100c] border-[#efb15c]"
                                    : "bg-black/35 text-[#d6d0c4] border-[#07060b]"
                                }`}
                              >
                                {s === 0 ? "Без ставки" : `$${s}`}
                              </button>
                            ))}
                          </div>
                          <button
                            disabled={busy || viewer.balance < duelStake || viewer.health < 15}
                            onClick={() =>
                              void (async () => {
                                setBusy(true);
                                try {
                                  await onChallengeDuel(card.telegram_id, duelStake);
                                } finally {
                                  setBusy(false);
                                }
                              })()
                            }
                            className="arcade-key-amber w-full rounded-xl py-2.5 text-xs font-extrabold disabled:opacity-35"
                          >
                            {viewer.balance < duelStake
                              ? `Не хватает $${duelStake}`
                              : `⚔️ Вызвать на дуэль (${duelStake === 0 ? "$0" : `$${duelStake}`})`}
                          </button>
                        </>
                      )}
                    </div>
                  )}

                  {/* Medic Heal / Resurrect */}
                  {card.health < 100 && (
                    <div className="rounded-2xl bg-[#7ecba1]/10 border border-[#7ecba1]/30 p-3.5 flex items-center justify-between gap-3">
                      <div className="min-w-0">
                        <div className="text-xs font-extrabold text-[#7ecba1] flex items-center gap-1.5">
                          <HeartPulse className="w-4 h-4" />
                          <span>
                            {card.is_dead
                              ? "Игрок при смерти! Воскресить таблеткой"
                              : "Ранен — можно вылечить"}
                          </span>
                        </div>
                        <div className="text-[11px] text-[#9aa0b4]">
                          {pillCount > 0
                            ? `У вас ${pillCount} 💊 · открывает ачивки врача`
                            : "Нужна 💊 Таблетка (больница или клановая аптека)"}
                        </div>
                      </div>
                      <button
                        disabled={busy || pillCount < 1}
                        onClick={() => void run(() => onHealPlayer(card.telegram_id))}
                        className="tactile-btn shrink-0 rounded-xl bg-[#7ecba1] disabled:opacity-35 text-[#0e1017] font-extrabold px-3 py-2 text-xs"
                      >
                        {card.is_dead ? "Воскресить" : "Вылечить"}
                      </button>
                    </div>
                  )}

                  {/* Money Transfer */}
                  <div className="rounded-2xl comic-inset p-3.5 space-y-2.5">
                    <div className="text-xs font-bold text-[#f4efe6] flex items-center gap-1.5">
                      <Send className="w-3.5 h-3.5 text-[#efb15c]" />
                      <span>Передать деньги</span>
                    </div>
                    <div className="flex gap-2">
                      <input
                        type="number"
                        min={1}
                        max={1000000}
                        value={sendAmountText}
                        onChange={(e) => setSendAmountText(e.target.value)}
                        className="w-24 rounded-xl bg-black/40 border border-[#07060b] px-3 py-2 text-xs font-mono-num text-[#f4efe6]"
                      />
                      <button
                        disabled={busy || viewer.balance < parsedAmount}
                        onClick={() =>
                          void run(() => onTransferMoney(card.telegram_id, parsedAmount))
                        }
                        className="tactile-btn flex-1 rounded-xl bg-[#efb15c] disabled:opacity-35 text-[#0e1017] font-extrabold py-2 text-xs"
                      >
                        Перевести ${parsedAmount}
                      </button>
                    </div>
                  </div>

                  {/* Gift Item */}
                  {giftable.length > 0 && (
                    <div className="rounded-2xl comic-inset p-3.5 space-y-2.5">
                      <div className="text-xs font-bold text-[#f4efe6] flex items-center gap-1.5">
                        <Gift className="w-3.5 h-3.5 text-amber-300" />
                        <span>Подарить предмет из рюкзака</span>
                      </div>
                      <div className="flex gap-2">
                        <select
                          value={activeGiftKey}
                          onChange={(e) => {
                            setGiftKey(e.target.value);
                            setGiftQtyText("1");
                          }}
                          className="flex-1 min-w-0 rounded-xl bg-[#10131b] border border-[#07060b] px-2.5 py-2 text-xs text-[#f4efe6]"
                        >
                          {giftable.map((g) => (
                            <option key={g.item_key} value={g.item_key}>
                              {g.emoji} {g.ru_name} (×{g.quantity})
                            </option>
                          ))}
                        </select>
                        <input
                          type="number"
                          min={1}
                          max={maxGiftQty}
                          value={giftQtyText}
                          onChange={(e) => setGiftQtyText(e.target.value)}
                          className="w-16 rounded-xl bg-black/40 border border-[#07060b] px-2 py-2 text-xs font-mono-num text-[#f4efe6] text-center"
                        />
                        <button
                          disabled={busy || !activeGiftKey}
                          onClick={() =>
                            void run(() => onGiftItem(card.telegram_id, activeGiftKey, parsedGiftQty))
                          }
                          className="tactile-btn shrink-0 rounded-xl bg-[#262038] hover:bg-[#312b47] disabled:opacity-35 px-3 py-2 text-xs font-bold text-[#f4efe6]"
                        >
                          Подарить ×{parsedGiftQty}
                        </button>
                      </div>
                    </div>
                  )}

                  {/* PvP Crime Interactions */}
                  {card.profile_type === "public" && !card.is_dead && (gunCount > 0 || poisonCount > 0) && (
                    <div className="rounded-2xl bg-rose-500/10 border border-rose-400/25 p-3.5 space-y-2">
                      <div className="text-xs font-bold text-rose-200 flex items-center gap-1.5">
                        <Swords className="w-3.5 h-3.5" />
                        <span>Разборки в Живополисе</span>
                      </div>
                      <p className="text-[11px] text-rose-200/75">
                        {pvpBlockedReason
                          ? pvpBlockedReason
                          : "Бронежилет 🦺 снижает урон. За выстрел можно уехать в тюрьму (или открыть ачивку «Криминальный район»!)."}
                      </p>
                      <div className="flex gap-2">
                        {gunCount > 0 && (
                          <button
                            disabled={busy || Boolean(pvpBlockedReason)}
                            onClick={() => void run(() => onAttackPlayer(card.telegram_id, "gun"))}
                            className="tactile-btn flex-1 rounded-xl bg-rose-400/20 disabled:opacity-35 border border-rose-400/40 py-2 text-xs font-bold text-rose-200"
                          >
                            🔫 Выстрелить ({gunCount})
                          </button>
                        )}
                        {poisonCount > 0 && (
                          <button
                            disabled={busy || Boolean(pvpBlockedReason)}
                            onClick={() => void run(() => onAttackPlayer(card.telegram_id, "poison"))}
                            className="tactile-btn flex-1 rounded-xl bg-amber-500/20 disabled:opacity-35 border border-amber-400/40 py-2 text-xs font-bold text-amber-200"
                          >
                            🧪 Подсыпать яд ({poisonCount})
                          </button>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
