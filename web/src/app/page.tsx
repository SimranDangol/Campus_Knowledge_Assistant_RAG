"use client";

import { useCallback, useState } from "react";
import { AskResponse, ApiError, Session, fetchMe } from "@/lib/api";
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
    <div className="container">
      <header>
        <h1>Campus Knowledge Assistant</h1>
        <p style={{ fontSize: "0.9rem", letterSpacing: "0.02em" }}>
          Role-based access · Hybrid retrieval · Cited answers
        </p>
      </header>

      {signedIn ? (
        <div className="card">
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              fontSize: "0.9rem",
            }}
          >
            <div style={{ color: "var(--text-muted)" }}>
              Signed in as{" "}
              <strong style={{ color: "var(--text)" }}>{session.username}</strong>{" "}
              ({session.role})
            </div>
            <a
              href="#"
              onClick={(e) => {
                e.preventDefault();
                logout();
              }}
              style={{ color: "var(--primary)", fontSize: "0.85rem" }}
            >
              Sign out
            </a>
          </div>
        </div>
      ) : (
        <>
          <LoginForm onLogin={handleLogin} />
          {loginError && (
            <div style={{ fontSize: "0.85rem", color: "var(--accent-rose)", textAlign: "center" }}>
              {loginError}
            </div>
          )}
        </>
      )}

      {signedIn && session.token && (
        <>
          {session.role === "admin" && (
            <AdminPanel token={session.token} username={session.username} />
          )}
          <QueryPanel
            token={session.token}
            onResult={handleResult}
            onSessionExpired={handleSessionExpired}
          />
          <ResultCard result={result} elapsed={elapsed} />
        </>
      )}
    </div>
  );
}
