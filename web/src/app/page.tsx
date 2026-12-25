"use client";

import { useCallback, useState } from "react";
import { AskResponse, Session, fetchMe } from "@/lib/api";
import LoginForm from "@/components/LoginForm";
import QueryPanel from "@/components/QueryPanel";
import ResultCard from "@/components/ResultCard";
import AdminPanel from "@/components/AdminPanel";

export default function Home() {
  const [session, setSession] = useState<Session>({
    username: "",
    role: null,
    token: null,
  });
  const [result, setResult] = useState<AskResponse | null>(null);
  const [elapsed, setElapsed] = useState<number | null>(null);
  const [loginError, setLoginError] = useState("");

  const handleLogin = useCallback(async (token: string) => {
    // We need the username for display; the login() call knows it, so the
    // LoginForm passes only the token — recover the profile via /me.
    try {
      const me = await fetchMe(token);
      setSession({ username: me.username, role: me.role, token });
      setResult(null);
      setLoginError("");
    } catch {
      setLoginError("Signed in but failed to load profile.");
    }
  }, []);

  const logout = useCallback(() => {
    setSession({ username: "", role: null, token: null });
    setResult(null);
    setElapsed(null);
  }, []);

  const handleResult = useCallback((res: AskResponse, secs: number) => {
    setResult(res);
    setElapsed(secs);
  }, []);

  const handleSessionExpired = useCallback(() => {
    logout();
    setLoginError("Session expired. Please sign in again.");
  }, [logout]);

  const signedIn = !!session.token;

  return (
    <div className={`app-container ${signedIn ? "app-shell" : "auth-shell"}`}>
      <header className="site-header">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">CK</span>
          <span>
            <span className="brand-name">Campus Knowledge</span>
            <span className="brand-caption">Policy assistant</span>
          </span>
        </div>

        {signedIn ? (
          <div className="session-summary">
            <div className="session-identity">
              <span className="session-name">{session.username}</span>
              <span className="session-role">{session.role} account</span>
            </div>
            <button className="sign-out" onClick={logout}>Sign out</button>
          </div>
        ) : (
          <div className="header-note">Role-aware answers · Verified sources</div>
        )}
      </header>

      {signedIn && session.token ? (
        <main className="workspace">
          <section className="workspace-heading">
            <div className="section-eyebrow">Campus policy assistant</div>
            <h1>What do you need to know?</h1>
            <p>Ask about campus rules, fees, exams, and more. Answers include the source pages they came from.</p>
          </section>
          <div className="workspace-stack">
            <QueryPanel
              token={session.token}
              onResult={handleResult}
              onSessionExpired={handleSessionExpired}
            />
            <ResultCard result={result} elapsed={elapsed} />
            {session.role === "admin" && (
              <AdminPanel token={session.token} username={session.username} />
            )}
          </div>
        </main>
      ) : (
        <main className="auth-layout">
          <section className="auth-intro">
            <div className="auth-kicker"><span className="status-dot" />Your campus knowledge desk</div>
            <h1>Find the right campus policy, with confidence.</h1>
            <p>Explore the rules and resources that guide campus life, with answers grounded in official documents.</p>
            <div className="auth-features">
              <div className="auth-feature">
                <span className="feature-mark">01</span>
                <div>
                  <h2>Answers from campus documents</h2>
                  <p>Search policies, handbooks, fees, and academic guidance in one place.</p>
                </div>
              </div>
              <div className="auth-feature">
                <span className="feature-mark">02</span>
                <div>
                  <h2>Access that matches your role</h2>
                  <p>Document access is tailored to your student, professor, or admin account.</p>
                </div>
              </div>
              <div className="auth-feature">
                <span className="feature-mark">03</span>
                <div>
                  <h2>Sources you can follow up on</h2>
                  <p>Answers include document names and page citations for context.</p>
                </div>
              </div>
            </div>
          </section>

          <section className="auth-panel" aria-label="Sign in">
            <LoginForm onLogin={handleLogin} />
            {loginError && <div className="notice-error" role="alert">{loginError}</div>}
          </section>
        </main>
      )}
    </div>
  );
}
