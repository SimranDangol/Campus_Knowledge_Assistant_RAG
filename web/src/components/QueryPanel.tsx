"use client";

import { useState } from "react";
import { ask } from "@/lib/api";
import { AskResponse, ApiError } from "@/lib/api";

const SAMPLE_QUERIES = [
  "What is the minimum attendance to sit in exams?",
  "What is Form F-12 used for?",
  "What are the prerequisites for CS-301?",
  "How are faculty grades moderated?",
  "What are the penalties for academic plagiarism?",
  "What is the fee for B.Tech Computer Science Semester 1?",
];

interface Props {
  token: string;
  onResult: (result: AskResponse, elapsed: number) => void;
  onSessionExpired: () => void;
}

export default function QueryPanel({ token, onResult, onSessionExpired }: Props) {
  const [question, setQuestion] = useState("");
  const [useGraph, setUseGraph] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit() {
    const q = question.trim();
    if (!q) return;
    setBusy(true);
    setError("");
    const start = performance.now();
    try {
      const result = await ask(token, q, useGraph);
      onResult(result, (performance.now() - start) / 1000);
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) {
        onSessionExpired();
      } else if (e instanceof ApiError && e.status === 429) {
        setError("Rate limit reached. Please wait a minute and try again.");
      } else {
        setError(e instanceof Error ? e.message : "Query failed.");
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card query-box">
      <div>
        <div className="chips-label" style={{ marginBottom: "0.5rem" }}>
          Sample Queries (Click to test RBAC &amp; Versioning):
        </div>
        <div className="chips-container">
          {SAMPLE_QUERIES.map((q) => (
            <div key={q} className="chip" onClick={() => setQuestion(q)}>
              {q}
            </div>
          ))}
        </div>
      </div>

      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          marginBottom: "0.5rem",
          fontSize: "0.82rem",
          color: "var(--text-muted)",
        }}
      >
        <label
          style={{
            display: "flex",
            alignItems: "center",
            gap: "0.5rem",
            cursor: "pointer",
            userSelect: "none",
          }}
        >
          <input
            type="checkbox"
            checked={useGraph}
            onChange={(e) => setUseGraph(e.target.checked)}
            style={{ cursor: "pointer", accentColor: "var(--primary)" }}
          />
          <span>
            Enable <strong>LangGraph Agentic State Machine</strong>
          </span>
        </label>
        <span
          style={{
            fontSize: "0.75rem",
            background: "rgba(37,99,235,0.08)",
            color: "var(--primary)",
            padding: "2px 8px",
            borderRadius: "4px",
            border: "1px solid rgba(37,99,235,0.25)",
          }}
        >
          Retrieve ➔ Grade/Route ➔ Answer
        </span>
      </div>

      <div className="input-group">
        <input
          type="text"
          placeholder="Ask a question about campus policies, fees, or rules..."
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && submit()}
        />
        <button className="ask-btn" onClick={submit} disabled={busy}>
          <span>{busy ? "Searching..." : "Ask Assistant"}</span>
          {busy && <span className="spinner" />}
        </button>
      </div>

      {error && (
        <div style={{ fontSize: "0.85rem", color: "var(--accent-rose)" }}>{error}</div>
      )}
    </div>
  );
}
