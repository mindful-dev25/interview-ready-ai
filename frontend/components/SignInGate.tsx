'use client';

import { createContext, FormEvent, ReactNode, useContext, useEffect, useRef, useState } from "react";
import { LockKeyhole, LogOut } from "lucide-react";
import { authStatus, onLocked, signIn, signOut } from "@/lib/api";

type GateState = "checking" | "open" | "locked";

const SignOutContext = createContext<(() => void) | null>(null);

/**
 * Asks for the app password when the backend sets APP_PASSWORD; otherwise shows the app straight away.
 * The backend checks the password and keeps the sign-in in a cookie. If that sign-in ends later (it expired,
 * or the password changed), the sign-in screen comes back over the page, and the work on the page stays as it was.
 */
export default function SignInGate({ children }: { children: ReactNode }) {
  const [state, setState] = useState<GateState>("checking");
  const [wasOpen, setWasOpen] = useState(false);
  const [signedIn, setSignedIn] = useState(false);
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const status = await authStatus();
        if (cancelled) return;
        if (status.sign_in_required && !status.signed_in) setState("locked");
        else open(status.signed_in);
      } catch {
        // The server could not be reached. Show the app, whose own calls then explain the failure.
        open(false);
      }
    })();

    function open(isSignedIn: boolean) {
      if (cancelled) return;
      setSignedIn(isSignedIn);
      setState("open");
      setWasOpen(true);
    }

    const stopListening = onLocked(() => {
      setSignedIn(false);
      setError("Your sign-in has ended. Please enter the password again.");
      setState("locked");
    });
    return () => {
      cancelled = true;
      stopListening();
    };
  }, []);

  useEffect(() => {
    if (state === "locked") inputRef.current?.focus();
  }, [state]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!password || submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      await signIn(password);
      setPassword("");
      setSignedIn(true);
      setState("open");
      setWasOpen(true);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not sign in.");
      inputRef.current?.select();
    } finally {
      setSubmitting(false);
    }
  }

  async function handleSignOut() {
    try {
      await signOut();
    } catch {
      // Reload anyway: if the cookie could not be cleared, the page shows you still signed in.
    }
    // A fresh page, so nothing from this session stays on screen.
    window.location.reload();
  }

  if (state === "checking") return null;

  return (
    <SignOutContext.Provider value={signedIn ? handleSignOut : null}>
      {wasOpen ? children : null}
      {state === "locked" ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 px-4">
          <form
            role="dialog"
            aria-modal="true"
            aria-labelledby="sign-in-title"
            onSubmit={handleSubmit}
            className="flex w-full max-w-sm flex-col gap-4 rounded-lg border border-border bg-white p-6 shadow-lg"
          >
            <div className="flex items-center gap-2">
              <LockKeyhole className="h-5 w-5 text-muted-foreground" aria-hidden />
              <h1 id="sign-in-title" className="text-lg font-semibold text-foreground">
                Interview Ready AI
              </h1>
            </div>
            <label htmlFor="app-password" className="text-sm text-muted-foreground">
              Enter the app password to continue.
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
      ) : null}
    </SignOutContext.Provider>
  );
}

/** A sign-out button while signed in. Shows nothing when the app needs no password. */
export function AccountStatus() {
  const signOutAndReload = useContext(SignOutContext);
  if (!signOutAndReload) return null;
  return (
    <button
      type="button"
      onClick={signOutAndReload}
      className="inline-flex min-h-9 shrink-0 items-center gap-1.5 rounded-md border border-border bg-white px-3 text-sm font-medium text-foreground transition hover:bg-slate-50"
    >
      <LogOut className="h-4 w-4" aria-hidden />
      Sign out
    </button>
  );
}
