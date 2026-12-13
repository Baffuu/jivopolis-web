interface TelegramWebApp {
  initData: string;
  initDataUnsafe?: {
    start_param?: string;
  };
  ready: () => void;
  expand: () => void;
  colorScheme?: "light" | "dark";
  HapticFeedback?: {
    impactOccurred: (style: "light" | "medium" | "heavy") => void;
    notificationOccurred: (type: "error" | "success" | "warning") => void;
  };
  openInvoice?: (url: string, callback?: (status: string) => void) => void;
}

declare global {
  interface Window {
    Telegram?: {
      WebApp?: TelegramWebApp;
    };
  }
}

export function getTelegramWebApp(): TelegramWebApp | undefined {
  return window.Telegram?.WebApp;
}

export function initTelegramApp(): void {
  const tg = getTelegramWebApp();
  if (tg) {
    tg.ready();
    tg.expand();
  }
}

export function getInitData(): string {
  return getTelegramWebApp()?.initData ?? "";
}

export function getInviterFromStartParam(): number | undefined {
  const sp =
    getTelegramWebApp()?.initDataUnsafe?.start_param ||
    new URLSearchParams(window.location.search).get("startapp") ||
    "";
  const match = /^ref_(\d+)$/.exec(sp.trim());
  if (!match) return undefined;
  const n = Number(match[1]);
  return Number.isSafeInteger(n) && n > 0 ? n : undefined;
}

export function haptic(style: "light" | "medium" | "heavy" = "light"): void {
  getTelegramWebApp()?.HapticFeedback?.impactOccurred(style);
}

export function openTelegramInvoice(
  url: string,
  onPaid?: () => void
): boolean {
  const tg = getTelegramWebApp();
  if (tg?.openInvoice) {
    tg.openInvoice(url, (status) => {
      if (status === "paid") {
        onPaid?.();
      }
    });
    return true;
  }
  return false;
}
