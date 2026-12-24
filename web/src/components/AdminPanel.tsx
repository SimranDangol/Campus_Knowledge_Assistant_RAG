"use client";

import { useCallback, useEffect, useState } from "react";
import { AdminUser, ApiError, createUser, listUsers, updateUser } from "@/lib/api";

const ROLES = ["student", "professor", "admin"];

interface Props {
  token: string;
  username: string;
}

export default function AdminPanel({ token, username }: Props) {
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [loadError, setLoadError] = useState("");
  const [msg, setMsg] = useState("");
  const [msgError, setMsgError] = useState(false);

  const [newUsername, setNewUsername] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newRole, setNewRole] = useState("student");

  const notify = useCallback((text: string, isError = false) => {
    setMsg(text);
    setMsgError(isError);
  }, []);

  const load = useCallback(async () => {
    try {
      setUsers(await listUsers(token));
      setLoadError("");
    } catch (e) {
      setLoadError(e instanceof Error ? e.message : "Failed to load users.");
    }
  }, [token]);

  useEffect(() => {
    load();
  }, [load]);

  async function handleCreate() {
    if (!newUsername.trim() || !newPassword) {
      notify("Username and password required.", true);
      return;
    }
    try {
      await createUser(token, newUsername.trim(), newPassword, newRole);
      setNewUsername("");
      setNewPassword("");
      notify(`User '${newUsername.trim()}' created.`);
      load();
    } catch (e) {
      notify(e instanceof Error ? e.message : "Create failed.", true);
    }
  }

  async function handleRoleChange(target: string, role: string) {
    try {
      await updateUser(token, target, { role });
      notify(`Role for '${target}' set to ${role}.`);
      load();
    } catch (e) {
      notify(e instanceof Error ? e.message : "Update failed.", true);
      load();
    }
  }

  async function handleDisabled(target: string, disabled: boolean) {
    try {
      await updateUser(token, target, { disabled });
      notify(`'${target}' ${disabled ? "disabled" : "enabled"}.`);
      load();
    } catch (e) {
      notify(e instanceof Error ? e.message : "Update failed.", true);
    }
  }

  async function handleResetPassword(target: string) {
    const pw = window.prompt(`New password for '${target}' (min 8 chars):`);
    if (pw === null) return;
    try {
      await updateUser(token, target, { password: pw });
      notify(`Password reset for '${target}'.`);
    } catch (e) {
      notify(e instanceof Error ? e.message : "Reset failed.", true);
    }
  }

  return (
    <div className="card">
      <div className="card-title">
        <svg width="16" height="16" fill="currentColor" viewBox="0 0 24 24">
          <path d="M12 12c2.21 0 4-1.79 4-4s-1.79-4-4-4-4 1.79-4 4 1.79 4 4 4zm0 2c-2.67 0-8 1.34-8 4v2h16v-2c0-2.66-5.33-4-8-4z" />
        </svg>
        User Management
      </div>

      <div className="admin-table-wrap">
      <table className="admin-table">
        <thead>
          <tr>
            <th>Username</th>
            <th>Role</th>
            <th>Status</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {loadError && (
            <tr>
              <td colSpan={4} style={{ color: "var(--accent-rose)" }}>
                {loadError}
              </td>
            </tr>
          )}
          {!loadError &&
            users.map((u) => {
              const isSelf = u.username === username;
              return (
                <tr key={u.username}>
                  <td>
                    <strong>{u.username}</strong>
                    {isSelf ? " (you)" : ""}
                  </td>
                  <td>
                    <select
                      value={u.role}
                      onChange={(e) => handleRoleChange(u.username, e.target.value)}
                    >
                      {ROLES.map((r) => (
                        <option key={r} value={r}>
                          {r}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td>
                    {u.disabled ? (
                      <span className="disabled-tag">disabled</span>
                    ) : (
                      <span style={{ color: "var(--accent-green)" }}>active</span>
                    )}
                  </td>
                  <td>
                    <button onClick={() => handleResetPassword(u.username)}>
                      Reset PW
                    </button>
                    {u.disabled ? (
                      <button onClick={() => handleDisabled(u.username, false)}>
                        Enable
                      </button>
                    ) : (
                      <button
                        className="danger"
                        disabled={isSelf}
                        title={isSelf ? "Cannot disable yourself" : undefined}
                        onClick={() => handleDisabled(u.username, true)}
                      >
                        Disable
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
        </tbody>
      </table>
      </div>

      <div style={{ borderTop: "1px solid var(--card-border)", paddingTop: "1rem" }}>
        <div style={{ fontSize: "0.8rem", color: "var(--text-muted)", marginBottom: "0.6rem" }}>
          Create User
        </div>
        <div className="input-group" style={{ marginBottom: "0.6rem" }}>
          <input
            type="text"
            placeholder="Username"
            value={newUsername}
            onChange={(e) => setNewUsername(e.target.value)}
          />
          <input
            type="password"
            placeholder="Password (min 8 chars)"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
          />
          <select
            value={newRole}
            onChange={(e) => setNewRole(e.target.value)}
            style={{
              background: "var(--input-bg)",
              border: "1px solid var(--card-border)",
              borderRadius: "8px",
              color: "var(--text)",
              padding: "0 0.75rem",
              fontSize: "0.9rem",
            }}
          >
            {ROLES.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
        </div>
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
          }}
        >
          <div
            style={{
              fontSize: "0.8rem",
              color: msgError ? "var(--accent-rose)" : "var(--accent-green)",
            }}
          >
            {msg}
          </div>
          <button className="ask-btn" onClick={handleCreate} style={{ padding: "0 1.25rem" }}>
            Create User
          </button>
        </div>
      </div>
    </div>
  );
}
