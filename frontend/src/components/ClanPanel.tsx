import { useEffect, useState } from "react";
import { Building2, Crown, PlusCircle, ShieldAlert, Users } from "lucide-react";
import { api } from "../lib/api";
import { ClanDetail, ClanSummary, Player } from "../types/game";
import { PlayerAvatar } from "./PlayerAvatar";
import { haptic } from "../lib/telegram";

interface Props {
  player: Player;
  initialClanId?: number;
  onSyncAction: (res: { player: Player; events: string[] }) => Promise<void>;
  onError: (msg: string) => void;
  onInspectPlayer: (id: number) => void;
}

export function ClanPanel({
  player,
  initialClanId,
  onSyncAction,
  onError,
  onInspectPlayer,
}: Props) {
  const [clans, setClans] = useState<ClanSummary[]>([]);
  const [selectedClan, setSelectedClan] = useState<ClanDetail | null>(null);
  const [viewMode, setViewMode] = useState<"mine" | "browse">(
    player.clan_id || initialClanId ? "mine" : "browse"
  );
  const [nameDraft, setNameDraft] = useState("");
  const [descDraft, setDescDraft] = useState("");
  const [searchAddr, setSearchAddr] = useState("");
  const [donateAmt, setDonateAmt] = useState("100");
  const [busy, setBusy] = useState(false);

  const loadData = async (clanIdToOpen?: number) => {
    try {
      const addrNum = searchAddr.trim() ? Number(searchAddr.trim()) : undefined;
      const list = await api.listClans(undefined, Number.isFinite(addrNum) ? addrNum : undefined);
      setClans(list);
      const targetId = clanIdToOpen ?? initialClanId ?? player.clan_id;
      if (targetId) {
        const detail = await api.getClan(targetId);
        setSelectedClan(detail);
      } else {
        setSelectedClan(null);
      }
    } catch (err) {
      onError(err instanceof Error ? err.message : "Ошибка загрузки кланов");
    }
  };

  useEffect(() => {
    void loadData(initialClanId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialClanId, player.clan_id]);

  const run = async (
    fn: () => Promise<{ player: Player; clan?: ClanDetail; events: string[] }>
  ) => {
    setBusy(true);
    haptic("medium");
    try {
      const res = await fn();
      if (res.clan) setSelectedClan(res.clan);
      await onSyncAction({ player: res.player, events: res.events });
      await loadData(res.clan?.clan_id ?? res.player.clan_id ?? undefined);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Ошибка клана");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <button
          onClick={() => setViewMode("mine")}
          className={`tactile-btn flex-1 rounded-xl py-2 text-xs font-bold border ${
            viewMode === "mine"
              ? "bg-[#efb15c] text-[#0e1017] border-[#efb15c]"
              : "bg-white/5 text-[#d6d0c4] border-white/10"
          }`}
        >
          {selectedClan ? `Штаб · ${selectedClan.name}` : "Мой клан"}
        </button>
        <button
          onClick={() => setViewMode("browse")}
          className={`tactile-btn flex-1 rounded-xl py-2 text-xs font-bold border ${
            viewMode === "browse"
              ? "bg-[#7ecba1] text-[#0e1017] border-[#7ecba1]"
              : "bg-white/5 text-[#d6d0c4] border-white/10"
          }`}
        >
          Кланы города ({clans.length})
        </button>
      </div>

      {viewMode === "mine" && selectedClan && (
        <div className="space-y-3">
          <div className="rounded-2xl lantern-inset p-4 space-y-2">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="text-base font-extrabold text-[#f4efe6] flex items-center gap-1.5">
                  <Crown className="w-4 h-4 text-[#efb15c]" />
                  <span>{selectedClan.name}</span>
                </div>
                <div className="text-[11px] text-[#7ecba1]">
                  Штаб: {selectedClan.hq_place ?? "Не выбран"}, д. {selectedClan.address ?? 1}
                </div>
                {selectedClan.description && (
                  <p className="text-xs text-[#9aa0b4] mt-1">{selectedClan.description}</p>
                )}
              </div>
              <div className="text-right font-mono-num shrink-0">
                <div className="text-xs text-[#9aa0b4]">Казна</div>
                <div className="text-sm font-black text-[#efb15c]">
                  ${selectedClan.balance.toLocaleString("ru-RU")}
                </div>
              </div>
            </div>

            <div className="flex flex-wrap gap-2 pt-2">
              {!selectedClan.is_member && !player.clan_id && (
                <button
                  disabled={busy}
                  onClick={() => void run(() => api.joinClan(selectedClan.clan_id))}
                  className="tactile-btn rounded-xl bg-[#7ecba1] text-[#0e1017] font-extrabold px-3.5 py-2 text-xs"
                >
                  Вступить в клан
                </button>
              )}
              {selectedClan.is_member && (
                <button
                  disabled={busy}
                  onClick={() => void run(() => api.leaveClan())}
                  className="tactile-btn rounded-xl bg-white/10 px-3 py-2 text-xs font-bold text-[#d6d0c4]"
                >
                  Покинуть клан
                </button>
              )}
              {!selectedClan.is_member && (
                <button
                  disabled={busy}
                  onClick={() => void run(() => api.robClan(selectedClan.clan_id))}
                  className="tactile-btn rounded-xl bg-rose-500/20 border border-rose-400/35 px-3 py-2 text-xs font-bold text-rose-200 flex items-center gap-1"
                >
                  <ShieldAlert className="w-3.5 h-3.5" />
                  <span>🖥 Взломать казну</span>
                </button>
              )}
            </div>
          </div>

          {selectedClan.is_member && (
            <>
              <div className="rounded-2xl lantern-inset p-3.5 space-y-2">
                <div className="text-xs font-bold text-[#f4efe6]">Пополнить казну клана</div>
                <div className="flex gap-2">
                  <input
                    type="number"
                    min={1}
                    value={donateAmt}
                    onChange={(e) => setDonateAmt(e.target.value)}
                    className="w-24 rounded-xl bg-black/40 border border-white/10 px-3 py-2 text-xs font-mono-num text-[#f4efe6]"
                  />
                  <button
                    disabled={busy || player.balance < (Number(donateAmt) || 0) || (Number(donateAmt) || 0) < 1}
                    onClick={() => void run(() => api.donateClan(Math.floor(Number(donateAmt) || 1)))}
                    className="tactile-btn flex-1 rounded-xl bg-[#efb15c] disabled:opacity-35 text-[#0e1017] font-extrabold py-2 text-xs"
                  >
                    Внести в казну
                  </button>
                </div>
                <button
                  disabled={busy}
                  onClick={() => void run(() => api.clanPatrol())}
                  className="tactile-btn w-full rounded-xl bg-[#7ecba1]/20 border border-[#7ecba1]/35 py-2 text-xs font-bold text-[#7ecba1] disabled:opacity-35"
                >
                  🛡 Клановый патруль района (раз в 2 ч · +казна, +$ и шанс 📦)
                </button>
              </div>

              {selectedClan.is_owner && (
                <div className="rounded-2xl lantern-inset p-3.5 space-y-2">
                  <div className="text-xs font-bold text-[#efb15c]">Управление главой</div>
                  <div className="flex flex-wrap gap-2">
                    <button
                      disabled={busy}
                      onClick={() => void run(() => api.relocateClan())}
                      className="tactile-btn rounded-xl bg-white/10 px-3 py-1.5 text-[11px] font-bold text-[#f4efe6]"
                    >
                      📍 Перенести штаб сюда
                    </button>
                    {!selectedClan.addon_location && (
                      <button
                        disabled={busy || selectedClan.balance < 1200}
                        onClick={() => void run(() => api.buyClanAddon("addon_location"))}
                        className="tactile-btn rounded-xl bg-[#7ecba1]/20 border border-[#7ecba1]/35 px-3 py-1.5 text-[11px] font-bold text-[#7ecba1] disabled:opacity-35"
                      >
                        🏙 На карте района ($1200)
                      </button>
                    )}
                    {!selectedClan.addon_gameclub && (
                      <button
                        disabled={busy || selectedClan.balance < 700}
                        onClick={() => void run(() => api.buyClanAddon("addon_gameclub"))}
                        className="tactile-btn rounded-xl bg-[#efb15c]/20 border border-[#efb15c]/35 px-3 py-1.5 text-[11px] font-bold text-[#efb15c] disabled:opacity-35"
                      >
                        🎰 Игровой клуб ($700)
                      </button>
                    )}
                  </div>
                </div>
              )}

              {/* Clan Buildings */}
              <div className="space-y-2">
                <div className="text-xs font-bold text-[#9aa0b4] uppercase tracking-wider">
                  Постройки клана
                </div>
                {selectedClan.buildings.map((b) => (
                  <div
                    key={b.key}
                    className="rounded-2xl lantern-inset p-3.5 space-y-2"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="text-xs font-bold text-[#f4efe6]">{b.name}</div>
                        <div className="text-[11px] text-[#9aa0b4]">{b.description}</div>
                      </div>
                      {!b.built && selectedClan.is_owner && (
                        <button
                          disabled={busy || selectedClan.balance < b.cost}
                          onClick={() => void run(() => api.buildClanBuilding(b.key))}
                          className="tactile-btn shrink-0 rounded-xl bg-[#efb15c] disabled:opacity-35 text-[#0e1017] font-extrabold px-2.5 py-1.5 text-[11px]"
                        >
                          ${b.cost}
                        </button>
                      )}
                    </div>
                    {b.built && b.key === "mail" && selectedClan.is_owner && (
                      <button
                        disabled={busy}
                        onClick={() => void run(() => api.distributeClanMail())}
                        className="tactile-btn rounded-lg bg-[#7ecba1]/20 border border-[#7ecba1]/35 px-3 py-1.5 text-[11px] font-bold text-[#7ecba1]"
                      >
                        📦 Раздать лутбоксы участникам
                      </button>
                    )}
                    {b.built && b.key === "canteen" && (
                      <div className="flex gap-2">
                        {(["juice", "fondue"] as const).map((ik) => (
                          <button
                            key={ik}
                            disabled={busy || player.balance < 20}
                            onClick={() => void run(() => api.buyClanStore(ik))}
                            className="tactile-btn rounded-lg bg-[#efb15c]/20 px-3 py-1.5 text-[11px] font-bold text-[#efb15c] disabled:opacity-35"
                          >
                            {ik === "juice" ? "🧃 Сок $20" : "🧀 Фондю $20"}
                          </button>
                        ))}
                      </div>
                    )}
                    {b.built && b.key === "pharmacy" && (
                      <button
                        disabled={busy || player.balance < 400}
                        onClick={() => void run(() => api.buyClanStore("pill"))}
                        className="tactile-btn rounded-lg bg-[#7ecba1]/20 px-3 py-1.5 text-[11px] font-bold text-[#7ecba1] disabled:opacity-35"
                      >
                        💊 Таблетка по скидке ($400)
                      </button>
                    )}
                    {b.built && b.key === "farm" && (
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-[11px] text-[#9aa0b4]">Коров: {selectedClan.cows}</span>
                        <button
                          disabled={busy}
                          onClick={() => void run(() => api.clanFarmAction("donate_cow"))}
                          className="tactile-btn rounded-lg bg-white/10 px-2.5 py-1 text-[11px] font-bold text-[#f4efe6]"
                        >
                          🐄 Подарить корову
                        </button>
                        <button
                          disabled={busy || selectedClan.cows < 1}
                          onClick={() => void run(() => api.clanFarmAction("milk"))}
                          className="tactile-btn rounded-lg bg-[#7ecba1]/20 px-2.5 py-1 text-[11px] font-bold text-[#7ecba1] disabled:opacity-35"
                        >
                          🥛 Подоить
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </>
          )}

          {/* Members */}
          <div className="space-y-1.5">
            <div className="text-xs font-bold text-[#9aa0b4]">
              Участники ({selectedClan.members.length})
            </div>
            {selectedClan.members.map((m) => (
              <button
                key={m.telegram_id}
                onClick={() => onInspectPlayer(m.telegram_id)}
                className="tactile-btn w-full rounded-xl lantern-inset px-3 py-2 flex items-center justify-between text-xs hover:bg-white/[0.04]"
              >
                <span className="font-bold text-[#f4efe6] flex items-center gap-2">
                  <PlayerAvatar race={m.race} sizeClass="h-6 w-6" borderClass="border border-white/15" />
                  <span>{m.nickname} · Ур.{m.level}</span>
                </span>
                {m.balance !== null && (
                  <span className="font-mono-num text-[#efb15c]">
                    ${m.balance.toLocaleString("ru-RU")}
                  </span>
                )}
              </button>
            ))}
          </div>
        </div>
      )}

      {viewMode === "mine" && !selectedClan && (
        <div className="rounded-2xl lantern-inset p-4 space-y-3">
          <div className="text-sm font-bold text-[#f4efe6] flex items-center gap-1.5">
            <PlusCircle className="w-4 h-4 text-[#efb15c]" />
            <span>Создать свой клан</span>
          </div>
          <p className="text-xs text-[#9aa0b4]">
            Штаб-квартира разместится в районе «{player.current_place}». Для публичного клана нужен 5+ уровень (у вас Ур.{player.level}).
          </p>
          <input
            type="text"
            maxLength={120}
            value={nameDraft}
            onChange={(e) => setNameDraft(e.target.value)}
            placeholder="Название клана"
            className="w-full rounded-xl bg-black/40 border border-white/10 px-3 py-2 text-xs text-[#f4efe6]"
          />
          <input
            type="text"
            maxLength={200}
            value={descDraft}
            onChange={(e) => setDescDraft(e.target.value)}
            placeholder="Девиз или описание"
            className="w-full rounded-xl bg-black/40 border border-white/10 px-3 py-2 text-xs text-[#f4efe6]"
          />
          <button
            disabled={busy || nameDraft.trim().length < 2 || player.level < 5}
            onClick={() =>
              void run(() =>
                api.createClan({
                  name: nameDraft.trim(),
                  description: descDraft.trim(),
                  is_public: true,
                })
              )
            }
            className="tactile-btn w-full rounded-xl bg-[#efb15c] disabled:opacity-35 text-[#0e1017] font-extrabold py-2.5 text-xs"
          >
            {player.level < 5 ? "Откроется с 5 уровня" : "Основать клан здесь"}
          </button>
        </div>
      )}

      {viewMode === "browse" && (
        <div className="space-y-2.5">
          <div className="flex gap-2">
            <input
              type="number"
              min={1}
              value={searchAddr}
              onChange={(e) => setSearchAddr(e.target.value)}
              placeholder="Найти по номеру дома…"
              className="flex-1 rounded-xl lantern-inset px-3 py-2 text-xs text-[#f4efe6]"
            />
            <button
              onClick={() => void loadData()}
              className="tactile-btn rounded-xl bg-white/10 px-3 py-2 text-xs font-bold text-[#f4efe6]"
            >
              Найти
            </button>
          </div>
          {clans.length === 0 ? (
            <div className="py-8 text-center text-xs text-[#9aa0b4]">
              Публичных кланов пока нет — станьте первым основателем!
            </div>
          ) : (
            clans.map((c) => (
              <button
                key={c.clan_id}
                onClick={() => {
                  void loadData(c.clan_id);
                  setViewMode("mine");
                }}
                className="tactile-btn w-full rounded-2xl lantern-inset p-3.5 flex items-center justify-between gap-2 text-left hover:bg-white/[0.04]"
              >
                <div className="min-w-0">
                  <div className="text-sm font-bold text-[#f4efe6] flex items-center gap-1.5">
                    <Building2 className="w-3.5 h-3.5 text-[#efb15c]" />
                    <span className="truncate">{c.name}</span>
                  </div>
                  <div className="text-[11px] text-[#9aa0b4] truncate">
                    {c.hq_place ? `${c.hq_place}, д. ${c.address ?? 1}` : "Без штаба"} ·{" "}
                    <Users className="inline w-3 h-3" /> {c.member_count}
                  </div>
                </div>
                <span className="font-mono-num text-xs font-bold text-[#efb15c] shrink-0">
                  ${c.balance.toLocaleString("ru-RU")}
                </span>
              </button>
            ))
          )}
        </div>
      )}
    </div>
  );
}
