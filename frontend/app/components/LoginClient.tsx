"use client";

import { API_BASE } from "../apiBase";
import Link from "next/link";
import Script from "next/script";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

type GoogleIdentity = {
  initialize: (options: { client_id: string; nonce: string; callback: (result: { credential: string }) => void }) => void;
  renderButton: (element: HTMLElement, options: { theme: string; size: string; text: string }) => void;
};

declare global {
  interface Window { google?: { accounts: { id: GoogleIdentity } } }
}

function safeNext(value: string | null) {
  try {
    const url = new URL(value || "/", "https://app.local");
    return url.origin === "https://app.local" && !url.pathname.startsWith("//") && url.pathname !== "/login"
      ? `${url.pathname}${url.search}${url.hash}` : "/";
  } catch { return "/"; }
}

function authError(payload: unknown): string {
  const detail = (payload as { detail?: { message?: string } } | null)?.detail;
  return detail?.message ?? "We could not sign you in. Please try again.";
}

async function authResponse(response: Response) {
  if (!response.headers.get("content-type")?.includes("application/json")) {
    throw new Error("The sign-in service is unavailable. Please try again later.");
  }
  const payload = await response.json();
  if (!response.ok) throw new Error(authError(payload));
  return payload;
}

const emailEnabled = process.env.NEXT_PUBLIC_MYSPACE_EMAIL_AUTH === "1";

export function LoginClient() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const next = safeNext(searchParams.get("next"));
  const button = useRef<HTMLDivElement>(null);
  const [scriptReady, setScriptReady] = useState(false);
  const [loading, setLoading] = useState(false);
  const [terms, setTerms] = useState(false);
  const [privacy, setPrivacy] = useState(false);
  const agreed = terms && privacy;
  const [checkingSession, setCheckingSession] = useState(true);
  const [error, setError] = useState("");
  const [mode, setMode] = useState<"login" | "signup" | "verify">("login");
  const [email, setEmail] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [sent, setSent] = useState(0);
  const [elapsed, setElapsed] = useState(0);
  const [code, setCode] = useState("");
  const verifying = mode === "verify";
  const signingUp = mode === "signup";
  useEffect(() => {
    if (!verifying) return;
    const timer = window.setInterval(() => setElapsed(Math.floor((Date.now() - sent) / 1000)), 1000);
    return () => window.clearInterval(timer);
  }, [sent, verifying]);

  async function sendEmail(action: "signup" | "login" | "verify" | "resend", fields?: FormData) {
    if (loading) return;
    const agreements = { terms_accepted: terms, privacy_accepted: privacy };
    const password = fields?.get("password");
    if (action === "signup" && password !== fields?.get("confirm")) {
      setError("Passwords do not match.");
      return;
    }
    const data = action === "signup" ? { name: fields?.get("name"), password, ...agreements }
      : action === "verify" ? { code, ...agreements } : action === "login" ? { password } : {};
    const path = action === "verify" || action === "resend" ? "email/" + action : action;
    setLoading(true);
    setError("");
    try {
      const result = await authResponse(await fetch(API_BASE + "/api/auth/" + path, {
        method: "POST", credentials: "include", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email.trim(), ...data }),
      }));
      if (result.user) router.replace(next);
      else if (result.status === "pending") {
        setMode("verify"); setCode(""); setSent(Date.now()); setElapsed(0); setShowPassword(false);
      } else setError("Please try again.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Please try again.");
    } finally { setLoading(false); }
  }

  useEffect(() => {
    let active = true;
    fetch(API_BASE + "/api/auth/me", { credentials: "include" })
      .then((response) => { if (active && response.ok) router.replace(next); })
      .catch(() => { if (active) setError("Unable to reach the sign-in service. Please try again."); })
      .finally(() => { if (active) setCheckingSession(false); });
    return () => { active = false; };
  }, [next, router]);

  useEffect(() => {
    if (!scriptReady || checkingSession || !agreed || verifying) return;
    let active = true;
    const container = button.current;
    async function setup() {
      try {
        // POST supplies the browser Origin even when Next forwards to another host.
        const response = await fetch(API_BASE + "/api/auth/google/config", { method: "POST", credentials: "include", cache: "no-store" });
        const config = await authResponse(response);
        if (!active || !container || !window.google) return;
        window.google.accounts.id.initialize({
          client_id: config.client_id,
          nonce: config.nonce,
          callback: async ({ credential }) => {
            if (!active) return;
            setLoading(true);
            setError("");
            try {
              const result = await fetch(API_BASE + "/api/auth/google", {
                method: "POST", credentials: "include",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ credential, terms_accepted: terms, privacy_accepted: privacy }),
              });
              await authResponse(result);
              router.replace(next);
            } catch (caught) {
              if (active) setError(caught instanceof Error ? caught.message : "Sign-in failed. Please try again.");
            } finally { if (active) setLoading(false); }
          },
        });
        container.replaceChildren();
        window.google.accounts.id.renderButton(container, { theme: "outline", size: "large", text: "continue_with" });
      } catch (caught) {
        if (active) setError(caught instanceof Error ? caught.message : "Unable to load Google sign-in.");
      }
    }
    void setup();
    return () => { active = false; container?.replaceChildren(); };
  }, [scriptReady, checkingSession, agreed, terms, privacy, next, router, verifying]);

  return (
    <>
      <Script src="https://accounts.google.com/gsi/client" strategy="afterInteractive"
        onReady={() => setScriptReady(true)} onError={() => setError("Google sign-in could not load. Check your connection and reload.")} />
    <main className="auth-page">
      <Link className="auth-brand" href="/" aria-label="MySpace home">
        <img src="/myspace-logo.png" alt="" />
        <strong>MySpace</strong>
      </Link>

      <section className="auth-shell">
        <div className="auth-copy">
          <span className="eyebrow">Your private design studio</span>
          <h1>Every room, revision, and recommendation stays with your account.</h1>
          <p>Sign in once to return to previous projects, continue each project chat, and keep furniture decisions separate for every room.</p>
          <div className="auth-proof-list" aria-label="Account benefits">
            <div><span>01</span><p><strong>One project per room</strong>Your photos, brief, generated images, and product plan stay together.</p></div>
            <div><span>02</span><p><strong>Saved design history</strong>Reopen a project and revise it without starting again.</p></div>
            <div><span>03</span><p><strong>Private account session</strong>Your identity is held by the server, not editable browser storage.</p></div>
          </div>
        </div>

        <div className="auth-card">
          {emailEnabled && !verifying && <div className="auth-mode-switch">
            {(["login", "signup"] as const).map(option => <button key={option} type="button"
              className={mode === option ? "active" : ""} aria-pressed={mode === option} disabled={loading}
              onClick={() => { setMode(option); setError(""); setShowPassword(false); }}>
              {option === "login" ? "Log in" : "Sign up"}
            </button>)}
          </div>}
          {emailEnabled ? <div className="auth-card-heading">
            <h2>{verifying ? "Verify your email" : signingUp ? "Create your account" : "Welcome back"}</h2>
            {verifying && <p>Enter the six-digit code sent to {email}. It expires in 10 minutes.</p>}
          </div> : <div className="auth-card-heading">
            <h2>Your home starts here</h2>
            <p>To sign up or sign in with Google, review and accept both documents.</p>
          </div>}
          {emailEnabled && <form key={mode} id="email-auth" onSubmit={event => {
            event.preventDefault(); void sendEmail(mode, new FormData(event.currentTarget));
          }}>
            {verifying ? <>
              <label>Verification code<input autoFocus required inputMode="numeric" autoComplete="one-time-code"
                pattern="[0-9]{6}" value={code} onChange={e => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))} /></label>
              <span>{elapsed >= 600 ? "Code expired. Request a new one." :
                "Time remaining " + Math.floor((600-elapsed)/60) + ":" + String((600-elapsed)%60).padStart(2,"0")}</span>
              <button className="primary-button" disabled={loading || elapsed >= 600 || code.length !== 6}>Verify email</button>
              <button className="secondary-button" type="button" disabled={loading || elapsed < 60}
                onClick={() => void sendEmail("resend")}>{elapsed < 60 ? "Resend in " + (60-elapsed) + "s" : "Resend code"}</button>
              <button className="secondary-button" type="button" disabled={loading}
                onClick={() => { setMode("signup"); setError(""); setCode(""); }}>Change email</button>
            </> : <>
              {signingUp && <label>Full name<input name="name" autoComplete="name" required minLength={2} maxLength={80}/></label>}
              <label>Email address<input type="email" autoComplete="email" name="email" required maxLength={160}
                disabled={loading} value={email} onChange={e => setEmail(e.target.value)}/></label>
              <label>Password{signingUp && " (at least 15 characters)"}
                <span className="auth-password-field">
                  <input type={showPassword ? "text" : "password"} required name="password"
                    autoComplete={signingUp ? "new-password" : "current-password"} minLength={signingUp ? 15 : 8} maxLength={128}/>
                  <button type="button" onClick={() => setShowPassword(!showPassword)}>{showPassword ? "Hide" : "Show"}</button>
                </span>
              </label>
              {signingUp && <label>Confirm password<input type="password" required name="confirm" autoComplete="new-password"/></label>}
              {!signingUp && <button className="primary-button" disabled={loading || checkingSession}>Log in with email</button>}
            </>}
            {loading && <p role="status">Please wait…</p>}
          </form>}
          {!verifying && <>
          {emailEnabled && !signingUp && <p className="auth-privacy">To continue with Google, accept both agreements below.</p>}
          <div className="ys-agreements">
            <label><input type="checkbox" required disabled={loading} checked={terms} onChange={(e) => setTerms(e.target.checked)} />
              <span>I agree to the <Link href="/terms-and-conditions" target="_blank" rel="noopener">Terms and Conditions</Link>.</span>
            </label>
            <label><input type="checkbox" required disabled={loading} checked={privacy} onChange={(e) => setPrivacy(e.target.checked)} />
              <span>I have read and agree to the <Link href="/privacy-policy" target="_blank" rel="noopener">Privacy Policy</Link>.</span>
            </label>
          </div>
          {signingUp && <button type="submit" form="email-auth" className="primary-button" disabled={!agreed || loading || checkingSession}>Create account</button>}
          {!agreed && <button className="ys-google-wait" type="button" disabled>Continue with Google</button>}
          <div ref={button} aria-label="Continue with Google" hidden={loading || !agreed} />
          {agreed && (checkingSession || !scriptReady || loading) ? <p role="status">{loading ? "Signing you in..." : "Loading sign-in..."}</p> : null}
          </>}
          {error ? <p className="auth-error" role="alert">{error}</p> : null}
          {!emailEnabled &&
          <p className="auth-privacy">Google verifies your identity. MySpace never receives your Google password. Your session stays in an HttpOnly cookie.</p>
          }
        </div>
      </section>
    </main>
    </>
  );
}
