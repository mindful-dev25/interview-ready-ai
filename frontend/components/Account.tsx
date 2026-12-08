'use client';

import { createContext, FormEvent, ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";
import { Infinity as InfinityIcon, LockKeyhole, LogIn, LogOut, X } from "lucide-react";
import { authStatus, signIn, signOut } from "@/lib/api";
import type { AuthStatus, UsageAllowance } from "@/lib/types";
import { cn } from "@/lib/utils";

type AccountContextValue = {
  /** Null until the backend has answered, or when it could not be reached. */
  status: AuthStatus | null;
  /** Ask the backend again, e.g. after an analysis has used part of a guest's allowance. */
  refresh: () => Promise<void>;
  openSignIn: () => void;
};

const AccountContext = createContext<AccountContextValue>({
  status: null,
  refresh: async () => {},
  openSignIn: () => {},
});

export function useAccount(): AccountContextValue {
  return useContext(AccountContext);
}

/**
 * Signing in is optional. With the app password (APP_PASSWORD on the backend) use is unlimited;
 * anyone else uses the app as a guest, with a daily limit. This loads whether signing in is possible
 * and what this browser has left today, and holds the sign-in dialog.
 */
export default function AccountProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus | null>(null);
  const [dialogOpen, setDialogOpen] = useState(false);

  const refresh = useCallback(async () => {
    try {
      setStatus(await authStatus());
    } catch {
      // The server could not be reached. The app's own calls then explain the failure.
      setStatus(null);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const openSignIn = useCallback(() => setDialogOpen(true), []);

  return (
    <AccountContext.Provider value={{ status, refresh, openSignIn }}>
      {children}
      {dialogOpen ? (
        <SignInDialog
          onClose={() => setDialogOpen(false)}
          onSignedIn={(next) => {
            setStatus(next);
            setDialogOpen(false);
          }}
        />
      ) : null}
    </AccountContext.Provider>
  );
}

function SignInDialog({ onClose, onSignedIn }: { onClose: () => void; onSignedIn: (status: AuthStatus) => void }) {
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    inputRef.current?.focus();
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [onClose]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!password || submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      onSignedIn(await signIn(password));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not sign in.");
      inputRef.current?.select();
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 px-4"
      onMouseDown={(event) => {
        // A click on the backdrop, outside the form, closes the dialog.
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <form
        role="dialog"
        aria-modal="true"
        aria-labelledby="sign-in-title"
        onSubmit={handleSubmit}
        className="flex w-full max-w-sm flex-col gap-4 rounded-lg border border-border bg-white p-6 shadow-lg"
      >
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <LockKeyhole className="h-5 w-5 text-muted-foreground" aria-hidden />
            <h2 id="sign-in-title" className="text-lg font-semibold text-foreground">
              Sign in
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="rounded-md p-1 text-muted-foreground transition hover:bg-slate-100"
          >
            <X className="h-4 w-4" aria-hidden />
          </button>
        </div>
        <label htmlFor="app-password" className="text-sm text-muted-foreground">
          Enter the app password for unlimited use. Without it you can keep using the app as a guest, with a daily
          limit.
        </label>
        <input
          ref={inputRef}
          id="app-password"
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? "sign-in-error" : undefined}
          className="min-h-11 w-full rounded-md border border-border bg-white px-3 text-sm outline-none ring-primary/25 transition focus:ring-4"
        />
        <button
          type="submit"
          disabled={!password || submitting}
          className="inline-flex min-h-11 w-full items-center justify-center rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {submitting ? "Signing in..." : "Sign in"}
        </button>
        {error ? (
          <p id="sign-in-error" role="alert" className="text-sm text-red-700">
            {error}
          </p>
        ) : null}
      </form>
    </div>
  );
}

/** Top right of the page: a Guest badge and Sign in, or Sign out. Nothing when the server has no app password. */
export function AccountStatus() {
  const { status, openSignIn } = useAccount();
  const [signingOut, setSigningOut] = useState(false);
  if (!status?.sign_in_available) return null;

  if (!status.signed_in) {
    return (
      <div className="flex items-center gap-2">
        <span className="rounded-md border border-border bg-muted px-2.5 py-1 text-xs font-medium text-muted-foreground">
          Guest
        </span>
        <button type="button" onClick={openSignIn} className={headerButton}>
          <LogIn className="h-4 w-4" aria-hidden />
          Sign in
        </button>
      </div>
    );
  }

  async function handleSignOut() {
    setSigningOut(true);
    try {
      await signOut();
    } catch {
      // Reload anyway: if the cookie could not be cleared, the page shows you still signed in.
    }
    // A fresh page, so nothing from this session stays on screen.
    window.location.reload();
  }

  return (
    <button type="button" onClick={handleSignOut} disabled={signingOut} className={headerButton}>
      <LogOut className="h-4 w-4" aria-hidden />
      {signingOut ? "Signing out..." : "Sign out"}
    </button>
  );
}

const headerButton =
  "inline-flex min-h-9 shrink-0 items-center gap-1.5 rounded-md border border-border bg-white px-3 text-sm font-medium text-foreground transition hover:bg-slate-50 disabled:opacity-60";

/** True when a guest has no analyses left today, so Analyze cannot start one. */
export function analysesUsedUp(status: AuthStatus | null): boolean {
  const usage = status?.usage;
  return Boolean(usage && !usage.unlimited && usage.analyses?.remaining === 0);
}

/**
 * When the next use frees up, in local time: "at 3:42 PM", "tomorrow at 3:42 PM" or
 * "on Sat, Dec 6 at 3:42 PM". With a rolling 24-hour window it is usually tomorrow.
 */
export function formatNextAvailable(iso: string, now = new Date()): string {
  const date = new Date(iso);
  const time = date.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
  const tomorrow = new Date(now);
  tomorrow.setDate(now.getDate() + 1);
  if (date.toDateString() === now.toDateString()) return `at ${time}`;
  if (date.toDateString() === tomorrow.toDateString()) return `tomorrow at ${time}`;
  const day = date.toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" });
  return `on ${day} at ${time}`;
}

/** Next to Analyze: how many analyses a guest has left today, or "Unlimited analyses" when signed in. */
export function UsageNote({ className }: { className?: string }) {
  const { status, openSignIn } = useAccount();
  // An older backend sends no usage; then there is nothing to show.
  if (!status?.usage) return null;

  if (status.usage.unlimited) {
    return (
      <p className={cn("inline-flex items-center gap-1.5 text-sm text-muted-foreground", className)}>
        <InfinityIcon className="h-4 w-4 text-primary" aria-hidden />
        Unlimited analyses
      </p>
    );
  }

  const analyses = status.usage.analyses;
  if (!analyses) return null;
  const signInLink = status.sign_in_available ? (
    <button type="button" onClick={openSignIn} className="font-medium text-primary underline underline-offset-2">
      Sign in for unlimited use
    </button>
  ) : null;

  if (analyses.limit === 0) {
    return (
      <p className={cn("text-sm text-muted-foreground", className)}>
        Guests cannot start analyses on this server. {signInLink}
      </p>
    );
  }

  return (
    <div className={cn("flex flex-col gap-0.5 text-sm text-muted-foreground", className)}>
      <p className="inline-flex flex-wrap items-center gap-x-2 gap-y-1">
        <AllowanceDots allowance={analyses} />
        <span className={analyses.remaining === 0 ? "font-medium text-red-700" : undefined}>
          {analyses.remaining} of {analyses.limit} {analyses.limit === 1 ? "analysis" : "analyses"} left today
        </span>
        {signInLink ? <span aria-hidden>·</span> : null}
        {signInLink}
      </p>
      {analyses.remaining === 0 && analyses.next_available_at ? (
        <p>Next analysis available {formatNextAvailable(analyses.next_available_at)}.</p>
      ) : null}
    </div>
  );
}

function AllowanceDots({ allowance }: { allowance: UsageAllowance }) {
  const dots = Math.min(allowance.limit, 10);
  const filled = Math.round((allowance.remaining / Math.max(allowance.limit, 1)) * dots);
  return (
    <span aria-hidden className="inline-flex gap-1">
      {Array.from({ length: dots }, (_, index) => (
        <span
          key={index}
          className={cn("size-2 rounded-full transition-colors", index < filled ? "bg-primary" : "bg-primary/15")}
        />
      ))}
    </span>
  );
}
