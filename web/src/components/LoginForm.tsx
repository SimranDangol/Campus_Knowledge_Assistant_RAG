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
    <div className="card">
      <div className="card-title">Sign In</div>
      <div
        style={{
          fontSize: "0.85rem",
          color: "var(--text-muted)",
          marginBottom: "1rem",
        }}
      >
        Access campus policy documents with your account.
      </div>
      <div className="input-group" style={{ marginBottom: "0.75rem" }}>
        <input
          type="text"
          placeholder="Username"
          autoComplete="username"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && handleLogin()}
        />
        <input
          type="password"
          placeholder="Password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && handleLogin()}
        />
      </div>
      <div
        style={{
          display: "flex",
          justifyContent: "flex-end",
          alignItems: "center",
          gap: "1rem",
        }}
      >
        <button
          className="ask-btn"
          onClick={handleLogin}
          disabled={busy}
          style={{ padding: "0 1.5rem" }}
        >
          <span>{busy ? "Signing in..." : "Sign In"}</span>
          {busy && <span className="spinner" />}
        </button>
      </div>
      {error && (
        <div style={{ marginTop: "0.75rem", fontSize: "0.85rem", color: "#fda4af" }}>
          {error}
        </div>
      )}
    </div>
  );
}
