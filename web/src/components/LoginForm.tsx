"use client";

import { useState } from "react";
import { login } from "@/lib/api";

interface Props {
  onLogin: (token: string) => void;
}

export default function LoginForm({ onLogin }: Props) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function handleLogin() {
    if (!username || !password) {
      setError("Enter both username and password.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const token = await login(username, password);
      setPassword("");
      onLogin(token);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Login failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form
      className="card login-card"
      onSubmit={(e) => {
        e.preventDefault();
        void handleLogin();
      }}
    >
      <div className="login-eyebrow">Welcome back</div>
      <h2 className="login-title">Sign in</h2>
      <p className="login-description">Use your campus account to continue to the knowledge assistant.</p>
      <p className="account-help">
        No public sign-up is available. Ask your campus administrator to create your account;
        professor access is assigned by an administrator.
      </p>

      <div className="login-fields">
        <label className="field" htmlFor="login-username">
          Username
          <input
            id="login-username"
            name="username"
            type="text"
            placeholder="Enter your username"
            autoComplete="username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
          />
        </label>
        <label className="field" htmlFor="login-password">
          Password
          <input
            id="login-password"
            name="password"
            type="password"
            placeholder="Enter your password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
      </div>

      <button className="ask-btn login-submit" type="submit" disabled={busy}>
        <span>{busy ? "Signing in..." : "Sign in to your account"}</span>
        {busy && <span className="spinner" />}
      </button>

      {error && (
        <div className="notice-error" role="alert">
          {error}
        </div>
      )}

      <div className="demo-section">
        <div className="demo-title">Or try a demo account</div>
        <div className="demo-list">
        {[
          ["admin", "mVjV-w1GQyA3CD3-", "Admin access · all documents"],
          ["student", "AA2m5bCgm3MT5fxo", "Student access · public documents"],
        ].map(([u, p, label]) => (
          <button
            key={u}
            type="button"
            className="demo-account"
            onClick={() => {
              setUsername(u);
              setPassword(p);
              setError("");
            }}
          >
            <span className="demo-role">{u === "admin" ? "Administrator" : "Student"}</span>
            <span className="demo-description">{label}</span>
          </button>
        ))}
        </div>
      </div>
    </form>
  );
}
