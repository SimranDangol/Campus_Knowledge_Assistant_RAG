"use client";

import { AskResponse } from "@/lib/api";

interface Props {
  result: AskResponse | null;
  elapsed: number | null;
}

export default function ResultCard({ result, elapsed }: Props) {
  if (!result) return null;

  return (
    <div className="card result-box">
      <div className="result-header">
        <div style={{ fontWeight: 600, fontSize: "0.95rem" }}>
          Assistant Response
        </div>
        <div
          className={`status-pill ${result.found ? "status-found" : "status-refused"}`}
        >
          {result.found ? "Answer Verified" : "Access Restricted / No Info"}
        </div>
      </div>

      <div className="answer-text">{result.answer}</div>

      {result.citations.length > 0 && (
        <div>
          <div className="citations-header">Sources &amp; Page Citations</div>
          <div className="citations-list">
            {result.citations.map((c, i) => (
              <div className="citation-tag" key={i}>
                <span>{c.document}</span> · p.{c.page}
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="meta-bar">
        <div>Authenticated: {result.role.toUpperCase()}</div>
        <div>Engine: {(result.pipeline || "chain").toUpperCase()}</div>
        <div>Fused Search: {result.chunks_retrieved} documents</div>
        <div>Latency: {elapsed !== null ? `${elapsed.toFixed(2)}s` : "—"}</div>
      </div>
    </div>
  );
}
