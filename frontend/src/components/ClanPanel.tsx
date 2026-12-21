import { useEffect, useState } from "react";
import {
  Building2,
  Coins,
  Crown,
  Dices,
  Filter,
  Megaphone,
  PlusCircle,
  Settings,
  ShieldAlert,
  Trash2,
  Users,
} from "lucide-react";
import { api } from "../lib/api";
import { ClanBattleStandings, ClanDetail, ClanSummary, Player } from "../types/game";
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
  const [battle, setBattle] = useState<ClanBattleStandings | null>(null);
  const [viewMode, setViewMode] = useState<"mine" | "browse" | "battle">(
    player.clan_id || initialClanId ? "mine" : "browse"
  );
  const [nameDraft, setNameDraft] = useState("");
  const [descDraft, setDescDraft] = useState("");
  const [isPublicCreate, setIsPublicCreate] = useState(player.level >= 5);
  const [searchAddr, setSearchAddr] = useState("");
  const [donateAmt, setDonateAmt] = useState("100");
  const [withdrawAmt, setWithdrawAmt] = useState("50");
  const [showEdit, setShowEdit] = useState(false);
  const [showFilters, setShowFilters] = useState(false);
  const [confirmDisband, setConfirmDisband] = useState(false);
  const [editName, setEditName] = useState("");
  const [editDesc, setEditDesc] = useState("");
  const [editLink, setEditLink] = useState("");
  const [editType, setEditType] = useState<"public" | "private">("public");
  const [editTimeout, setEditTimeout] = useState(10);
  const [editPhoto, setEditPhoto] = useState("");
  const [lastSpinInfo, setLastSpinInfo] = useState<string | null>(null);
  const [clanPhotoFailed, setClanPhotoFailed] = useState(false);
  const [busy, setBusy] = useState(false);

  const loadData = async (clanIdToOpen?: number) => {
    try {
      const addrNum = searchAddr.trim() ? Number(searchAddr.trim()) : undefined;
      const [list, battleData] = await Promise.all([
        api.listClans(undefined, Number.isFinite(addrNum) ? addrNum : undefined),
        api.getClanBattle().catch(() => null),
      ]);
      setClans(list);
      if (battleData) setBattle(battleData);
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

  useEffect(() => {
    setClanPhotoFailed(false);
    if (!selectedClan) return;
    setEditName(selectedClan.name);
    setEditDesc(selectedClan.description ?? "");
    setEditLink(selectedClan.invite_link ?? "");
    setEditType(selectedClan.clan_type === "private" ? "private" : "public");
    setEditTimeout(selectedClan.game_timeout ?? 10);
    setEditPhoto(selectedClan.photo_file_id ?? "");
    setConfirmDisband(false);
  }, [selectedClan?.clan_id, selectedClan?.name]);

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
      <div className="grid grid-cols-3 gap-1.5">
        <button
          onClick={() => setViewMode("mine")}
          className={`tactile-btn rounded-xl py-2 text-[11px] font-bold border truncate px-1 ${
            viewMode === "mine"
              ? "bg-[#efb15c] text-[#0e1017] border-[#efb15c]"
              : "bg-[#1c182a] text-[#d6d0c4] border-[#07060b]"
          }`}
        >
          {selectedClan ? "Штаб" : "Мой клан"}
        </button>
        <button
          onClick={() => setViewMode("battle")}
          className={`tactile-btn rounded-xl py-2 text-[11px] font-bold border truncate px-1 ${
            viewMode === "battle"
              ? "bg-[#ef4459] text-[#fff8f0] border-[#07060b]"
              : "bg-[#1c182a] text-[#d6d0c4] border-[#07060b]"
          }`}
        >
          Битва районов
        </button>
        <button
          onClick={() => setViewMode("browse")}
          className={`tactile-btn rounded-xl py-2 text-[11px] font-bold border truncate px-1 ${
            viewMode === "browse"
              ? "bg-[#7ecba1] text-[#0e1017] border-[#7ecba1]"
              : "bg-[#1c182a] text-[#d6d0c4] border-[#07060b]"
          }`}
        >
          Кланы ({clans.length})
        </button>
      </div>

      {viewMode === "battle" && (
        <div className="space-y-2.5">
          <div className="rounded-2xl comic-paper p-3 space-y-1">
            <div className="font-display text-xs text-[#07060b] uppercase">
              Битва кланов · Неделя {battle?.week_key ?? ""}
            </div>
            <div className="text-[11px] font-semibold text-[#3f374f]">
              {battle?.prizes_note ?? "Очки копятся за патрули, этажи Башни и смены участников!"}
            </div>
          </div>
          {!battle || battle.standings.length === 0 ? (
            <div className="rounded-2xl comic-inset p-5 text-center text-xs text-[#9aa0b4]">
              Пока никто не набрал очков на этой неделе — выйдите на клановый патруль!
            </div>
          ) : (
            battle.standings.map((row) => (
              <div
                key={row.clan_id}
                className="rounded-2xl comic-inset p-3 flex items-center justify-between gap-2.5"
              >
                <div className="min-w-0">
                  <div className="text-xs font-extrabold text-[#f4efe6] truncate">
                    #{row.place} · {row.name}
                  </div>
                  <div className="text-[10px] text-[#a9a2b8] truncate">
                    {row.hq_place ?? "Без штаба"} · Бойцов: {row.member_count} · Патр: {row.patrols} · Башня: {row.tower_wins}
                  </div>
                </div>
                <span className="shrink-0 rounded-lg bg-[#ffbe3b]/20 border border-[#ffbe3b]/50 px-2.5 py-1 text-xs font-mono-num font-black text-[#ffbe3b]">
                  {row.points} очк.
                </span>
              </div>
            ))
          )}
          {(battle?.history?.length ?? 0) > 0 && (
            <div className="rounded-2xl comic-inset p-3 space-y-1.5 border border-[#ffbe3b]/30">
              <div className="text-[11px] font-display uppercase text-[#ffbe3b]">
                Архив побед
              </div>
              {(battle?.history ?? []).map((h) => (
                <div key={h.week_key} className="rounded-lg bg-black/25 p-2 text-[10px] space-y-0.5">
                  <div className="font-bold text-[#f5ebd4]">{h.week_key}</div>
                  {h.winners.map((w) => (
                    <div key={`${h.week_key}-${w.clan_id}`} className="text-[#d6d0c4] flex justify-between">
                      <span>{w.place === 1 ? "🥇" : w.place === 2 ? "🥈" : "🥉"} {w.name}</span>
                      <span className="font-mono-num text-[#54e3a7]">{w.points} очк.</span>
                    </div>
                  ))}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {viewMode === "mine" && selectedClan && (
        <div className="space-y-3">
          <div className="rounded-2xl comic-inset p-4 space-y-2">
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-start gap-3 min-w-0">
                {selectedClan.photo_file_id && !clanPhotoFailed && (
                  <img
                    src={
                      selectedClan.photo_file_id.startsWith("http://") ||
                      selectedClan.photo_file_id.startsWith("https://")
                        ? selectedClan.photo_file_id
                        : `/api/clans/photo/${selectedClan.clan_id}`
                    }
                    alt={selectedClan.name}
                    onError={() => setClanPhotoFailed(true)}
                    className="h-12 w-12 rounded-xl object-cover border border-[#efb15c]/40 shrink-0"
                  />
                )}
                <div className="min-w-0">
                  <div className="text-base font-extrabold text-[#f4efe6] flex items-center gap-1.5">
                    <Crown className="w-4 h-4 text-[#efb15c] shrink-0" />
                    <span className="truncate">{selectedClan.name}</span>
                  </div>
                <div className="text-[11px] text-[#7ecba1]">
                  Штаб: {selectedClan.hq_place ?? "Не выбран"}
                  {selectedClan.hq_place ? `, д. ${selectedClan.address ?? 1}` : ""}
                  {" · "}
                  {selectedClan.clan_type === "private" ? "🔒 Приватный" : "🌐 Публичный"}
                </div>
                {selectedClan.invite_link && (
                  <a
                    href={selectedClan.invite_link}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-block text-[11px] text-sky-300 underline mt-0.5"
                  >
                    💬 Чат клана
                  </a>
                )}
                {selectedClan.description && (
                  <p className="text-xs text-[#9aa0b4] mt-1">{selectedClan.description}</p>
                )}
                </div>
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
                  className="tactile-btn rounded-xl bg-[#262038] px-3 py-2 text-xs font-bold text-[#d6d0c4]"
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
              <div className="rounded-2xl comic-inset p-3.5 space-y-2">
                <div className="text-xs font-bold text-[#f4efe6]">Пополнить казну клана</div>
                <div className="flex gap-2">
                  <input
                    type="number"
                    min={1}
                    value={donateAmt}
                    onChange={(e) => setDonateAmt(e.target.value)}
                    className="w-24 rounded-xl bg-black/40 border border-[#07060b] px-3 py-2 text-xs font-mono-num text-[#f4efe6]"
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

              {selectedClan.weekly && (
                <div className="rounded-2xl comic-inset p-3.5 space-y-2 border border-[#54e3a7]/25">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-bold text-[#54e3a7]">
                      Недельные цели клана ({selectedClan.weekly.week_key})
                    </span>
                    <span className="font-mono-num font-bold text-[#ffbe3b]">
                      {selectedClan.weekly.points} очк.
                    </span>
                  </div>
                  <div className="space-y-2">
                    {selectedClan.weekly.goals.map((g) => (
                      <div
                        key={g.key}
                        className="rounded-xl bg-black/30 px-2.5 py-2 flex items-center justify-between gap-2"
                      >
                        <div className="min-w-0 flex-1 space-y-0.5">
                          <div className="text-[11px] font-bold text-[#f4efe6] truncate">
                            {g.title} ({g.progress}/{g.target})
                          </div>
                          <div className="text-[10px] text-[#a9a2b8] truncate">
                            {g.desc} · +${g.member_cash}
                          </div>
                        </div>
                        {g.claimed_by_me ? (
                          <span className="text-[10px] font-bold text-[#54e3a7] shrink-0">✓</span>
                        ) : (
                          <button
                            disabled={busy || !g.completed}
                            onClick={() => void run(() => api.claimClanGoal(g.key))}
                            className="comic-btn-gold shrink-0 rounded-lg px-2.5 py-1 text-[10px] font-display disabled:opacity-30"
                          >
                            {g.completed ? "ЗАБРАТЬ" : `${g.progress}/${g.target}`}
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {selectedClan.addon_gameclub && (
                <div className="rounded-2xl comic-inset p-3.5 space-y-2 border border-[#efb15c]/25">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-bold text-[#efb15c] flex items-center gap-1.5">
                      <Dices className="w-4 h-4" />
                      <span>Игровой клуб ($10: +$5 клану и +$5 городу)</span>
                    </span>
                    <span className="text-[10px] text-[#9aa0b4]">
                      КД {selectedClan.game_timeout ?? 10}с
                    </span>
                  </div>
                  {lastSpinInfo && (
                    <div className="rounded-xl bg-black/35 px-3 py-1.5 text-[11px] text-[#d6d0c4]">
                      {lastSpinInfo}
                    </div>
                  )}
                  <button
                    disabled={busy || player.is_dead || player.is_imprisoned || player.balance < 10}
                    onClick={() =>
                      void run(async () => {
                        const res = await api.spinClanCasino();
                        setLastSpinInfo(res.events[0] ?? null);
                        return res;
                      })
                    }
                    className="tactile-btn w-full rounded-xl bg-[#efb15c] disabled:opacity-35 text-[#0e1017] font-extrabold py-2 text-xs"
                  >
                    🎰 Крутить автомат клуба ($10)
                  </button>
                </div>
              )}

              {selectedClan.is_owner && (
                <div className="rounded-2xl comic-inset p-3.5 space-y-2.5">
                  <div className="text-xs font-bold text-[#efb15c]">Управление главой</div>

                  {/* Withdraw Treasury */}
                  <div className="flex gap-2">
                    <input
                      type="number"
                      min={1}
                      max={Math.max(1, Math.floor(selectedClan.balance / 2))}
                      value={withdrawAmt}
                      onChange={(e) => setWithdrawAmt(e.target.value)}
                      className="w-24 rounded-xl bg-black/40 border border-[#07060b] px-3 py-1.5 text-xs font-mono-num text-[#f4efe6]"
                    />
                    <button
                      disabled={
                        busy ||
                        (selectedClan.withdraw_ready_in ?? 0) > 0 ||
                        selectedClan.balance < 2 ||
                        (Number(withdrawAmt) || 0) < 1 ||
                        (Number(withdrawAmt) || 0) > Math.floor(selectedClan.balance / 2)
                      }
                      onClick={() =>
                        void run(() => api.withdrawClanMoney(Math.floor(Number(withdrawAmt) || 1)))
                      }
                      className="tactile-btn flex-1 rounded-xl bg-[#262038] disabled:opacity-35 py-1.5 px-2.5 text-[11px] font-bold text-[#f4efe6] flex items-center justify-center gap-1"
                    >
                      <Coins className="w-3.5 h-3.5 text-[#efb15c]" />
                      <span>
                        {(selectedClan.withdraw_ready_in ?? 0) > 0
                          ? `Вывод через ${Math.ceil((selectedClan.withdraw_ready_in ?? 0) / 60)}м`
                          : `Снять до 50% ($${Math.floor(selectedClan.balance / 2)})`}
                      </span>
                    </button>
                  </div>

                  <div className="flex flex-wrap gap-1.5">
                    <button
                      disabled={busy}
                      onClick={() => void run(() => api.relocateClan())}
                      className="tactile-btn rounded-xl bg-[#262038] px-2.5 py-1.5 text-[11px] font-bold text-[#f4efe6]"
                    >
                      📍 Перенести штаб сюда
                    </button>
                    {selectedClan.hq_place && (
                      <button
                        disabled={busy}
                        onClick={() => void run(() => api.demolishClanHq())}
                        className="tactile-btn rounded-xl bg-[#262038] px-2.5 py-1.5 text-[11px] font-bold text-[#d6d0c4]"
                      >
                        🏚 Снести штаб
                      </button>
                    )}
                    <button
                      disabled={busy}
                      onClick={() => void run(() => api.callClanMembers())}
                      className="tactile-btn rounded-xl bg-sky-500/15 border border-sky-400/30 px-2.5 py-1.5 text-[11px] font-bold text-sky-200 flex items-center gap-1"
                    >
                      <Megaphone className="w-3 h-3" />
                      <span>Созвать участников</span>
                    </button>
                    <button
                      onClick={() => {
                        setShowEdit((v) => !v);
                        setShowFilters(false);
                      }}
                      className="tactile-btn rounded-xl bg-[#262038] px-2.5 py-1.5 text-[11px] font-bold text-[#efb15c] flex items-center gap-1"
                    >
                      <Settings className="w-3 h-3" />
                      <span>Настройки</span>
                    </button>
                    <button
                      onClick={() => {
                        setShowFilters((v) => !v);
                        setShowEdit(false);
                      }}
                      className="tactile-btn rounded-xl bg-[#262038] px-2.5 py-1.5 text-[11px] font-bold text-[#7ecba1] flex items-center gap-1"
                    >
                      <Filter className="w-3 h-3" />
                      <span>Фильтры чата</span>
                    </button>
                  </div>

                  <div className="flex flex-wrap gap-1.5">
                    {!selectedClan.addon_location ? (
                      <button
                        disabled={busy || selectedClan.balance < 1200}
                        onClick={() => void run(() => api.buyClanAddon("addon_location"))}
                        className="tactile-btn rounded-xl bg-[#7ecba1]/20 border border-[#7ecba1]/35 px-2.5 py-1.5 text-[11px] font-bold text-[#7ecba1] disabled:opacity-35"
                      >
                        🏙 На карте района ($1200)
                      </button>
                    ) : (
                      <button
                        disabled={busy}
                        onClick={() => void run(() => api.sellClanAddon("addon_location"))}
                        className="tactile-btn rounded-xl bg-[#1c182a] border border-[#07060b] px-2.5 py-1.5 text-[11px] font-semibold text-[#9aa0b4]"
                      >
                        💸 Продать локацию (+$600)
                      </button>
                    )}

                    {!selectedClan.addon_gameclub ? (
                      <button
                        disabled={busy || selectedClan.balance < 700}
                        onClick={() => void run(() => api.buyClanAddon("addon_gameclub"))}
                        className="tactile-btn rounded-xl bg-[#efb15c]/20 border border-[#efb15c]/35 px-2.5 py-1.5 text-[11px] font-bold text-[#efb15c] disabled:opacity-35"
                      >
                        🎰 Игровой клуб ($700)
                      </button>
                    ) : (
                      <button
                        disabled={busy}
                        onClick={() => void run(() => api.sellClanAddon("addon_gameclub"))}
                        className="tactile-btn rounded-xl bg-[#1c182a] border border-[#07060b] px-2.5 py-1.5 text-[11px] font-semibold text-[#9aa0b4]"
                      >
                        💸 Продать клуб (+$350)
                      </button>
                    )}
                  </div>

                  {/* Edit Clan Profile */}
                  {showEdit && (
                    <div className="rounded-xl bg-black/35 border border-[#07060b] p-3 space-y-2">
                      <input
                        value={editName}
                        onChange={(e) => setEditName(e.target.value)}
                        placeholder="Название клана"
                        className="w-full rounded-lg bg-black/40 border border-[#07060b] px-2.5 py-1.5 text-xs text-[#f4efe6]"
                      />
                      <input
                        value={editDesc}
                        onChange={(e) => setEditDesc(e.target.value)}
                        placeholder="Описание клана"
                        className="w-full rounded-lg bg-black/40 border border-[#07060b] px-2.5 py-1.5 text-xs text-[#f4efe6]"
                      />
                      <input
                        value={editLink}
                        onChange={(e) => setEditLink(e.target.value)}
                        placeholder="Ссылка на чат (https://t.me/...)"
                        className="w-full rounded-lg bg-black/40 border border-[#07060b] px-2.5 py-1.5 text-xs text-[#f4efe6]"
                      />
                      <input
                        value={editPhoto}
                        onChange={(e) => setEditPhoto(e.target.value)}
                        placeholder="URL фото или file_id (пусто или /clan_photo)"
                        className="w-full rounded-lg bg-black/40 border border-[#07060b] px-2.5 py-1.5 text-xs text-[#f4efe6]"
                      />
                      <div className="flex flex-wrap items-center gap-2 text-[11px]">
                        <button
                          onClick={() =>
                            setEditType((t) => (t === "public" ? "private" : "public"))
                          }
                          className="rounded-lg bg-[#262038] px-2.5 py-1 font-bold text-[#f4efe6]"
                        >
                          Тип: {editType === "public" ? "Публичный" : "Приватный"}
                        </button>
                        <select
                          value={editTimeout}
                          onChange={(e) => setEditTimeout(Number(e.target.value))}
                          className="rounded-lg bg-black/60 border border-[#07060b] px-2 py-1 text-[#f4efe6]"
                        >
                          {[5, 10, 15, 20, 30, 45, 60, 90, 300].map((s) => (
                            <option key={s} value={s}>
                              КД клуба: {s} сек.
                            </option>
                          ))}
                        </select>
                      </div>
                      <button
                        disabled={busy}
                        onClick={() =>
                          void run(async () => {
                            const res = await api.editClanProfile({
                              name: editName.trim() || undefined,
                              description: editDesc,
                              invite_link: editLink,
                              clan_type: editType,
                              game_timeout: editTimeout,
                              photo_file_id: editPhoto.trim() || undefined,
                              clear_photo: !editPhoto.trim(),
                            });
                            setShowEdit(false);
                            return res;
                          })
                        }
                        className="tactile-btn w-full rounded-lg bg-[#efb15c] text-[#0e1017] font-extrabold py-1.5 text-xs"
                      >
                        Сохранить настройки клана
                      </button>
                    </div>
                  )}

                  {/* 11 Telegram Group Filters */}
                  {showFilters && selectedClan.filter_labels && (
                    <div className="rounded-xl bg-black/35 border border-[#07060b] p-3 space-y-1.5">
                      <div className="text-[11px] font-bold text-[#7ecba1] mb-1">
                        Автомодерация привязанного Telegram-чата (11 фильтров):
                      </div>
                      <div className="grid grid-cols-1 gap-1.5">
                        {Object.entries(selectedClan.filter_labels).map(([fk, label]) => {
                          const enabled = Boolean(selectedClan.filters?.[fk]);
                          return (
                            <button
                              key={fk}
                              disabled={busy}
                              onClick={() =>
                                void run(() => api.toggleClanFilter(fk, !enabled))
                              }
                              className={`flex items-center justify-between rounded-lg px-2.5 py-1.5 text-[11px] border ${
                                enabled
                                  ? "bg-rose-500/15 border-rose-400/35 text-rose-100"
                                  : "bg-[#1c182a] border-[#07060b] text-[#9aa0b4]"
                              }`}
                            >
                              <span>{label}</span>
                              <span className="font-bold">
                                {enabled ? "ЗАПРЕЩЕНО" : "Разрешено"}
                              </span>
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  {/* Disband Clan */}
                  <div className="pt-1 border-t-2 border-[#07060b] flex justify-end">
                    {!confirmDisband ? (
                      <button
                        onClick={() => setConfirmDisband(true)}
                        className="text-[11px] text-rose-300/80 hover:text-rose-200 flex items-center gap-1"
                      >
                        <Trash2 className="w-3 h-3" />
                        <span>Распустить клан</span>
                      </button>
                    ) : (
                      <div className="flex items-center gap-2">
                        <span className="text-[11px] text-rose-200">Точно распустить?</span>
                        <button
                          disabled={busy}
                          onClick={() => void run(() => api.disbandClan())}
                          className="rounded-lg bg-rose-500 text-white px-2.5 py-1 text-[11px] font-bold"
                        >
                          Да, удалить
                        </button>
                        <button
                          onClick={() => setConfirmDisband(false)}
                          className="text-[11px] text-[#9aa0b4]"
                        >
                          Отмена
                        </button>
                      </div>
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
                    className="rounded-2xl comic-inset p-3.5 space-y-2"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="text-xs font-bold text-[#f4efe6] flex items-center gap-1.5">
                          <span>{b.name}</span>
                          {b.built && (
                            <span className="rounded bg-[#7ecba1]/15 border border-[#7ecba1]/30 px-1.5 py-0.5 text-[10px] font-mono-num text-[#7ecba1]">
                              Ур.{b.level}
                              {b.max_level ? `/${b.max_level}` : ""}
                            </span>
                          )}
                        </div>
                        <div className="text-[11px] text-[#9aa0b4]">{b.description}</div>
                      </div>
                      {!b.built && selectedClan.is_owner ? (
                        <button
                          disabled={busy || selectedClan.balance < b.cost}
                          onClick={() => void run(() => api.buildClanBuilding(b.key))}
                          className="tactile-btn shrink-0 rounded-xl bg-[#efb15c] disabled:opacity-35 text-[#0e1017] font-extrabold px-2.5 py-1.5 text-[11px]"
                        >
                          ${b.cost}
                        </button>
                      ) : b.built && selectedClan.is_owner ? (
                        <button
                          disabled={busy}
                          onClick={() => void run(() => api.sellClanBuilding(b.key))}
                          className="tactile-btn shrink-0 rounded-lg bg-[#1c182a] border border-[#07060b] px-2 py-1 text-[10px] text-[#9aa0b4] hover:text-rose-200"
                        >
                          Продать +${b.sell_refund ?? Math.floor(b.cost / 2)}
                        </button>
                      ) : null}
                    </div>
                    {b.built && b.key === "mail" && selectedClan.is_owner && (
                      <div className="flex flex-wrap gap-2">
                        <button
                          disabled={busy || (selectedClan.lootbox_ready_in ?? 0) > 0}
                          onClick={() => void run(() => api.distributeClanMail())}
                          className="tactile-btn rounded-lg bg-[#7ecba1]/20 border border-[#7ecba1]/35 disabled:opacity-35 px-3 py-1.5 text-[11px] font-bold text-[#7ecba1]"
                        >
                          {(selectedClan.lootbox_ready_in ?? 0) > 0
                            ? `📦 Почта через ${Math.ceil((selectedClan.lootbox_ready_in ?? 0) / 3600)} ч`
                            : `📦 Раздать по ${b.level} лутбокс(а)`}
                        </button>
                        {b.upgrade_cost && (
                          <button
                            disabled={busy || selectedClan.balance < b.upgrade_cost}
                            onClick={() => void run(() => api.upgradeClanBuilding("mail"))}
                            className="tactile-btn rounded-lg bg-[#efb15c]/20 border border-[#efb15c]/35 disabled:opacity-35 px-3 py-1.5 text-[11px] font-bold text-[#efb15c]"
                          >
                            ⬆️ Ур.{b.level + 1} (${b.upgrade_cost})
                          </button>
                        )}
                      </div>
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
                          className="tactile-btn rounded-lg bg-[#262038] px-2.5 py-1 text-[11px] font-bold text-[#f4efe6]"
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
                className="tactile-btn w-full rounded-xl comic-inset px-3 py-2 flex items-center justify-between text-xs hover:bg-[#2a243d]"
              >
                <span className="font-bold text-[#f4efe6] flex items-center gap-2">
                  <PlayerAvatar race={m.race} sizeClass="h-6 w-6" borderClass="border border-[#07060b]" />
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
        <div className="rounded-2xl comic-inset p-4 space-y-3">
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
            className="w-full rounded-xl bg-black/40 border border-[#07060b] px-3 py-2 text-xs text-[#f4efe6]"
          />
          <input
            type="text"
            maxLength={200}
            value={descDraft}
            onChange={(e) => setDescDraft(e.target.value)}
            placeholder="Девиз или описание"
            className="w-full rounded-xl bg-black/40 border border-[#07060b] px-3 py-2 text-xs text-[#f4efe6]"
          />
          <div className="flex gap-2 text-[11px]">
            <button
              onClick={() => setIsPublicCreate(false)}
              className={`flex-1 rounded-xl py-2 font-bold border ${
                !isPublicCreate
                  ? "bg-[#7ecba1]/20 border-[#7ecba1]/40 text-[#7ecba1]"
                  : "bg-[#1c182a] border-[#07060b] text-[#9aa0b4]"
              }`}
            >
              🔒 Приватный (с 0 ур.)
            </button>
            <button
              onClick={() => setIsPublicCreate(true)}
              disabled={player.level < 5}
              className={`flex-1 rounded-xl py-2 font-bold border disabled:opacity-35 ${
                isPublicCreate
                  ? "bg-[#efb15c]/20 border-[#efb15c]/40 text-[#efb15c]"
                  : "bg-[#1c182a] border-[#07060b] text-[#9aa0b4]"
              }`}
            >
              🌐 Публичный (5+ ур.)
            </button>
          </div>
          <button
            disabled={busy || nameDraft.trim().length < 2 || (isPublicCreate && player.level < 5)}
            onClick={() =>
              void run(() =>
                api.createClan({
                  name: nameDraft.trim(),
                  description: descDraft.trim(),
                  is_public: isPublicCreate,
                })
              )
            }
            className="tactile-btn w-full rounded-xl bg-[#efb15c] disabled:opacity-35 text-[#0e1017] font-extrabold py-2.5 text-xs"
          >
            {isPublicCreate && player.level < 5
              ? "Публичный с 5 ур. — выберите Приватный"
              : isPublicCreate
              ? "Основать публичный клан"
              : "Основать приватный клан"}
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
              className="flex-1 rounded-xl comic-inset px-3 py-2 text-xs text-[#f4efe6]"
            />
            <button
              onClick={() => void loadData()}
              className="tactile-btn rounded-xl bg-[#262038] px-3 py-2 text-xs font-bold text-[#f4efe6]"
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
                className="tactile-btn w-full rounded-2xl comic-inset p-3.5 flex items-center justify-between gap-2 text-left hover:bg-[#2a243d]"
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
