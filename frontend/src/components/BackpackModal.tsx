import { useEffect, useState } from "react";
import { Package, X } from "lucide-react";
import { api } from "../lib/api";
import { formatFoodEffect, getGameIcon } from "../lib/art";
import { getMaskAssetPath } from "../lib/masks";
import { GearOverview, InventoryEntry, Player } from "../types/game";
import { PlayerAvatar } from "./PlayerAvatar";
import { playSfx } from "../lib/sounds";
import { haptic } from "../lib/telegram";

interface Props {
  player: Player;
  items: InventoryEntry[];
  onClose: () => void;
  onEquipMask: (itemKey: string | null) => Promise<void>;
  onEatItem: (itemKey: string) => Promise<void>;
  onOpenLootbox: () => Promise<void>;
  onSellState: (itemKey: string, qty: number) => Promise<void>;
  onListOnMarket: (itemKey: string, qty: number, price: number) => Promise<void>;
  onOpenTransit?: () => void;
  onOpenRadio?: () => void;
  onOpenPhone?: () => void;
  onLightPlayerSync?: (player: Player, events?: string[]) => void;
}

const FILTERS = [
  { id: "all", label: "Всё" },
  { id: "food", label: "Еда" },
  { id: "mask", label: "Маски" },
  { id: "resource", label: "Ресурсы" },
  { id: "other", label: "Прочее" },
];

export function BackpackModal({
  player,
  items,
  onClose,
  onEquipMask,
  onEatItem,
  onOpenLootbox,
  onSellState,
  onListOnMarket,
  onOpenTransit,
  onOpenRadio,
  onOpenPhone,
  onLightPlayerSync,
}: Props) {
  const [filter, setFilter] = useState("all");
  const [gear, setGear] = useState<GearOverview | null>(null);
  const [showGear, setShowGear] = useState(false);

  useEffect(() => {
    void api.getGear().then(setGear).catch(() => {});
  }, []);
  const [selectedKey, setSelectedKey] = useState<string | null>(
    items[0]?.item_key ?? null
  );
  const [listPriceText, setListPriceText] = useState("50");
  const [listQtyText, setListQtyText] = useState("1");
  const [showListForm, setShowListForm] = useState(false);
  const [busy, setBusy] = useState(false);

  const filtered = items.filter((item) => {
    if (filter === "all") return true;
    if (filter === "food") return item.type === "food" || item.type === "medicine";
    if (filter === "other")
      return !["food", "medicine", "mask", "resource"].includes(item.type ?? "");
    return item.type === filter;
  });

  const selected =
    filtered.find((i) => i.item_key === selectedKey) ?? filtered[0] ?? null;

  const canSellAtMarket = player.current_place === "Рынок";
  const canSellAtGlinyanka = player.current_place === "Глинянка";
  const parsedPrice = Math.min(
    10_000_000,
    Math.max(1, Math.floor(Number(listPriceText) || 0))
  );
  const maxListQty = Math.min(100, selected?.quantity ?? 1);
  const parsedQty = Math.min(
    maxListQty,
    Math.max(1, Math.floor(Number(listQtyText) || 1))
  );

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    haptic("light");
    try {
      await fn();
    } finally {
      setBusy(false);
    }
  };

  const foodHint = selected
    ? formatFoodEffect(selected.type, selected.type_param)
    : null;

  return (
    <div className="fixed inset-0 z-40 bg-black/75 backdrop-blur-sm flex items-end sm:items-center justify-center">
      <div className="w-full max-w-lg max-h-[88vh] bg-[#14111e] border border-white/10 shadow-2xl modal-pop rounded-t-3xl sm:rounded-3xl flex flex-col overflow-hidden">
        <div className="flex items-center justify-between px-4 py-3.5 bg-[#100e17] border-b border-white/[0.08]">
          <div className="flex items-center gap-2.5 min-w-0">
            <img
              src={getGameIcon("backpack")}
              alt=""
              className="h-10 w-10 object-contain comic-sticker shrink-0"
            />
            <div className="min-w-0">
              <h2 className="font-display text-lg text-[#fff7e6] uppercase tracking-wide leading-tight">
                Рюкзак
              </h2>
              <p className="text-[11px] font-bold text-[#a69eb8]">
                Предметов: {items.reduce((acc, i) => acc + i.quantity, 0)} ·{" "}
                <span className="font-mono-num font-extrabold text-[#ffbe3b]">
                  ${player.balance.toLocaleString("ru-RU")}
                </span>
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="tactile-btn h-9 w-9 rounded-xl bg-[#241f35] border-2 border-[#07060b] shadow-[2px_2px_0_#07060b] hover:bg-[#312b47] flex items-center justify-center text-[#fff7e6]"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Category Filter Strip */}
        <div className="flex gap-1.5 overflow-x-auto px-4 py-2 bg-[#100e17] no-scrollbar border-b border-white/[0.08]">
          {FILTERS.map((f) => (
            <button
              key={f.id}
              onClick={() => {
                setShowGear(false);
                setFilter(f.id);
              }}
              className={`shrink-0 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                !showGear && filter === f.id
                  ? "bg-[#ffbe3b] text-[#0c0a12]"
                  : "bg-white/[0.05] text-[#d6d0c4]"
              }`}
            >
              {f.label}
            </button>
          ))}
          <button
            type="button"
            onClick={() => setShowGear((v) => !v)}
            className={`shrink-0 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
              showGear ? "bg-[#36c98e] text-[#07120d]" : "bg-white/[0.05] text-[#54e3a7]"
            }`}
          >
            Снаряжение
          </button>
        </div>

        {showGear && gear && (
          <div className="p-4 border-b border-white/[0.08] bg-[#14111e] space-y-3 overflow-y-auto max-h-72">
            {(
              [
                { slot: "tool" as const, title: "Инструмент", list: gear.tools },
                { slot: "charm" as const, title: "Талисман", list: gear.charms },
              ] as const
            ).map(({ slot, title, list }) => (
              <div key={slot} className="space-y-1.5">
                <div className="text-[11px] font-semibold text-[#ffcf56]">{title}</div>
                <div className="grid grid-cols-2 gap-1.5">
                  {list.map((it) => (
                    <button
                      key={it.key}
                      type="button"
                      disabled={busy || (!it.owned && !it.equipped)}
                      onClick={() =>
                        void run(async () => {
                          try {
                            const res = await api.equipGear(slot, it.equipped ? null : it.key);
                            setGear(res.gear);
                            onLightPlayerSync?.(res.player, res.events);
                          } catch {
                            playSfx("error");
                          }
                        })
                      }
                      className={`rounded-xl border p-2 text-left transition disabled:opacity-35 ${
                        it.equipped
                          ? "bg-[#36c98e]/18 border-[#36c98e]/55 text-[#f5ebd4]"
                          : "bg-white/[0.03] border-white/[0.08] text-[#d6d0c4]"
                      }`}
                    >
                      <div className="text-xs font-medium truncate">
                        {it.emoji} {it.name}
                      </div>
                      <div className="text-[9.5px] text-[#a9a2b8] truncate">{it.perk}</div>
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}

        {/* RPG 4-Column Square Slot Grid */}
        <div className="flex-1 overflow-y-auto p-4">
          {filtered.length === 0 ? (
            <div className="py-12 text-center space-y-2">
              <Package className="w-9 h-9 text-[#9aa0b4]/50 mx-auto" />
              <div className="text-sm font-bold text-[#f4efe6]">Слоты пусты</div>
              <p className="text-xs text-[#9aa0b4]">
                Загляните в магазины, на прогулку по улице или в шахту
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-4 gap-2.5">
              {filtered.map((item) => {
                const isSelected = selected?.item_key === item.item_key;
                const isEquipped = player.mask_item_key === item.item_key;
                const maskThumb = getMaskAssetPath(item.item_key);
                return (
                  <button
                    key={item.item_key}
                    onClick={() => {
                      haptic("light");
                      setSelectedKey(item.item_key);
                      setShowListForm(false);
                    }}
                    className={`tactile-btn relative aspect-square rounded-2xl comic-inset flex flex-col items-center justify-center p-2 border-[2.5px] transition ${
                      isSelected
                        ? "!border-[#ffbe3b] bg-[#ffbe3b]/20 scale-[1.03] shadow-[3px_3px_0_#07060b]"
                        : isEquipped
                        ? "!border-[#4be39b] bg-[#4be39b]/15 shadow-[3px_3px_0_#07060b]"
                        : "border-[#07060b] hover:bg-[#2a243d]"
                    }`}
                  >
                    {maskThumb ? (
                      <img
                        src={maskThumb}
                        alt={item.ru_name}
                        className="h-10 w-10 object-contain drop-shadow-[0_2px_4px_rgba(0,0,0,0.65)]"
                      />
                    ) : (
                      <span className="text-3xl leading-none">{item.emoji}</span>
                    )}
                    <span className="mt-1 text-[10px] font-semibold text-[#d6d0c4] truncate w-full text-center">
                      {item.ru_name}
                    </span>
                    <span className="absolute top-1.5 right-1.5 rounded bg-black/70 px-1.5 py-0.5 text-[10px] font-bold font-mono-num text-[#efb15c]">
                      {item.quantity}
                    </span>
                    {isEquipped && (
                      <span className="absolute top-1.5 left-1.5 h-2 w-2 rounded-full bg-[#7ecba1]" />
                    )}
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {/* Selected Item Inspector */}
        {selected && (
          <div className="border-t-[2.5px] border-[#07060b] bg-[#120f1c] p-4 space-y-3">
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-start gap-3 min-w-0">
                {selected.type === "mask" && (
                  <PlayerAvatar
                    race={player.race}
                    maskItemKey={selected.item_key}
                    alt={`Примерка: ${selected.ru_name}`}
                    sizeClass="h-14 w-14"
                    roundedClass="rounded-2xl"
                    borderClass="border border-[#efb15c]/45"
                    showEffectRing
                  />
                )}
                <div className="min-w-0">
                  <div className="text-sm font-extrabold text-[#f4efe6]">
                    {selected.emoji} {selected.ru_name}{" "}
                    <span className="text-xs font-mono-num text-[#9aa0b4]">
                      ×{selected.quantity}
                    </span>
                  </div>
                  {selected.description && (
                    <p className="text-xs text-[#9aa0b4] mt-0.5">
                      {selected.description}
                    </p>
                  )}
                  {selected.type === "mask" && (
                    <div className="text-[11px] text-[#efb15c] mt-0.5">
                      👁 Живая примерка образа на вашем персонаже
                    </div>
                  )}
                  {foodHint && (
                    <div className="text-[11px] font-semibold text-[#7ecba1] mt-1">
                      {foodHint}
                    </div>
                  )}
                  {selected.item_key === "shrimp" && (
                    <div className="text-[11px] text-[#efb15c] mt-0.5">
                      🍳 Можно пожарить дома на плите!
                    </div>
                  )}
                  {selected.type === "building_material" && (
                    <div className="text-[11px] text-[#7ecba1] mt-0.5">
                      🏠 Материал для постройки и улучшения своего дома
                    </div>
                  )}
                  {selected.limited_stock_left !== null &&
                    selected.limited_stock_left !== undefined && (
                      <div className="text-[11px] text-amber-300 mt-0.5">
                        🏪 Остаток в 24/7: {selected.limited_stock_left} шт.
                      </div>
                    )}
                </div>
              </div>
              {selected.cost > 0 && (
                <span className="text-xs font-mono-num font-bold text-[#efb15c] shrink-0">
                  ~${selected.cost}
                </span>
              )}
            </div>

            {showListForm ? (
              <div className="space-y-2">
                <div className="flex items-center gap-2">
                  <input
                    type="number"
                    min={1}
                    max={maxListQty}
                    value={listQtyText}
                    onChange={(e) => setListQtyText(e.target.value)}
                    className="w-20 comic-inset rounded-xl px-2.5 py-2 text-xs font-mono-num text-[#f4efe6]"
                    placeholder="Кол-во"
                  />
                  <span className="text-xs text-[#9aa0b4]">шт. за</span>
                  <input
                    type="number"
                    min={1}
                    max={10000000}
                    value={listPriceText}
                    onChange={(e) => setListPriceText(e.target.value)}
                    className="flex-1 comic-inset rounded-xl px-3 py-2 text-xs font-mono-num text-[#f4efe6]"
                    placeholder="Цена $"
                  />
                </div>
                <div className="flex gap-2">
                  <button
                    disabled={busy || Number(listPriceText) < 1 || parsedQty < 1}
                    onClick={() =>
                      void run(async () => {
                        await onListOnMarket(selected.item_key, parsedQty, parsedPrice);
                        setShowListForm(false);
                      })
                    }
                    className="tactile-btn flex-1 rounded-xl bg-[#efb15c] disabled:opacity-40 text-[#0e1017] font-extrabold py-2 text-xs"
                  >
                    Выставить ×{parsedQty} за ${parsedPrice}
                  </button>
                  <button
                    onClick={() => setShowListForm(false)}
                    className="text-xs text-[#9aa0b4] px-3"
                  >
                    Отмена
                  </button>
                </div>
              </div>
            ) : (
              <div className="flex flex-wrap gap-2">
                {selected.item_key === "lootbox" && (
                  <button
                    disabled={busy || player.is_dead || player.is_imprisoned}
                    onClick={() => void run(onOpenLootbox)}
                    className="tactile-btn rounded-xl bg-[#efb15c] disabled:opacity-40 text-[#0e1017] px-3.5 py-2 text-xs font-extrabold"
                  >
                    Открыть лутбокс
                  </button>
                )}

                {selected.item_key === "radio" && onOpenRadio && (
                  <button
                    onClick={() => {
                      onClose();
                      onOpenRadio();
                    }}
                    className="tactile-btn rounded-xl bg-sky-400/20 border border-sky-300/35 px-3.5 py-2 text-xs font-extrabold text-sky-200"
                  >
                    📻 Включить 71.0 FM
                  </button>
                )}

                {selected.type === "car" && onOpenTransit && (
                  <button
                    onClick={() => {
                      onClose();
                      onOpenTransit();
                    }}
                    className="tactile-btn rounded-xl bg-[#7ecba1]/20 border border-[#7ecba1]/35 px-3.5 py-2 text-xs font-extrabold text-[#7ecba1]"
                  >
                    🚗 Выехать на авто
                  </button>
                )}

                {selected.item_key === "phone" && onOpenPhone && (
                  <button
                    onClick={() => {
                      onClose();
                      onOpenPhone();
                    }}
                    className="tactile-btn rounded-xl bg-[#efb15c]/20 border border-[#efb15c]/35 px-3.5 py-2 text-xs font-extrabold text-[#efb15c]"
                  >
                    📱 Открыть Живофон
                  </button>
                )}

                {selected.type === "mask" && (
                  <button
                    disabled={busy || player.is_dead || player.is_imprisoned}
                    onClick={() =>
                      void run(() =>
                        onEquipMask(
                          player.mask_item_key === selected.item_key
                            ? null
                            : selected.item_key
                        )
                      )
                    }
                    className="tactile-btn rounded-xl bg-[#7ecba1]/20 border border-[#7ecba1]/40 disabled:opacity-40 px-3.5 py-2 text-xs font-extrabold text-[#7ecba1]"
                  >
                    {player.mask_item_key === selected.item_key
                      ? "Снять маску"
                      : "Надеть маску"}
                  </button>
                )}

                {(selected.type === "food" || selected.type === "medicine") && (
                  <button
                    disabled={
                      busy ||
                      player.is_dead ||
                      player.is_imprisoned ||
                      player.health >= 100
                    }
                    onClick={() => void run(() => onEatItem(selected.item_key))}
                    className="tactile-btn rounded-xl bg-[#7ecba1] disabled:opacity-40 text-[#0e1017] px-3.5 py-2 text-xs font-extrabold"
                  >
                    {player.health >= 100 ? "Полное здоровье" : "Использовать"}
                  </button>
                )}

                {((canSellAtMarket &&
                  (selected.type === "food" || selected.type === "mask") &&
                  selected.cost > 0) ||
                  (canSellAtGlinyanka &&
                    selected.type === "resource" &&
                    selected.cost > 0)) && (
                  <>
                    <button
                      disabled={busy || player.is_dead || player.is_imprisoned}
                      onClick={() =>
                        void run(() => onSellState(selected.item_key, 1))
                      }
                      className="tactile-btn rounded-xl bg-[#efb15c] disabled:opacity-40 text-[#0e1017] px-3 py-2 text-xs font-extrabold"
                    >
                      Сдать 1 (+$
                      {selected.type === "resource"
                        ? selected.cost
                        : Math.floor(selected.cost / 1.5)}
                      )
                    </button>
                    {selected.quantity > 1 && (
                      <button
                        disabled={busy || player.is_dead || player.is_imprisoned}
                        onClick={() =>
                          void run(() =>
                            onSellState(selected.item_key, selected.quantity)
                          )
                        }
                        className="tactile-btn rounded-xl bg-[#efb15c]/20 border border-[#efb15c]/40 disabled:opacity-40 text-[#efb15c] px-3 py-2 text-xs font-extrabold"
                      >
                        Сдать все ({selected.quantity})
                      </button>
                    )}
                  </>
                )}

                <button
                  disabled={busy || player.is_dead || player.is_imprisoned}
                  onClick={() => {
                    setListQtyText("1");
                    setListPriceText(String(Math.max(10, selected.cost)));
                    setShowListForm(true);
                  }}
                  className="tactile-btn rounded-xl bg-[#262038] hover:bg-[#312b47] disabled:opacity-40 px-3.5 py-2 text-xs font-bold text-[#f4efe6]"
                >
                  На барахолку
                </button>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
