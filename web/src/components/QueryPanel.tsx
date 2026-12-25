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
      <section>
        <div className="suggestions-heading">
          <div className="section-eyebrow">Suggested questions</div>
          <p>Choose one to get started</p>
        </div>
        <div className="chips-container">
          {SAMPLE_QUERIES.map((q) => (
            <button key={q} type="button" className="chip" onClick={() => setQuestion(q)}>
              {q}
            </button>
          ))}
        </div>
      </section>

      <div className="query-options">
        <label className="graph-toggle">
          <input
            type="checkbox"
            checked={useGraph}
            onChange={(e) => setUseGraph(e.target.checked)}
          />
          <span className="graph-copy">
            <strong>Use agentic mode</strong>
            <small>Route and evaluate the question before answering</small>
          </span>
        </label>
        <span className="graph-badge">Optional · LangGraph</span>
      </div>

      <div className="query-form">
        <input
          type="text"
          placeholder="Ask a question about campus policies, fees, or rules..."
          aria-label="Ask a question about campus policies, fees, or rules"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && submit()}
        />
        <button className="ask-btn" onClick={submit} disabled={busy || !question.trim()}>
          <span>{busy ? "Searching..." : "Ask Assistant"}</span>
          {busy && <span className="spinner" />}
        </button>
      </div>

      {error && (
        <div className="notice-error" role="alert">{error}</div>
      )}
    </div>
  );
}
