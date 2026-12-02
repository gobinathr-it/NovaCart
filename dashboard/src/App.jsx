import { useEffect, useState } from "react";

const RAG_URL = import.meta.env.VITE_RAG_API_URL || "http://localhost:8001";

const cardStyle = {
  background: "#1e293b",
  border: "1px solid #334155",
  borderRadius: "10px",
  padding: "16px",
};

export default function App() {
  const [health, setHealth] = useState(null);
  const [docs, setDocs] = useState([]);
  const [audit, setAudit] = useState([]);
  const [filename, setFilename] = useState("hr_policy.txt");
  const [docText, setDocText] = useState(
    "Employees receive 16 weeks paid parental leave. Contact hr@company.com or Dr. Priya Sharma."
  );
  const [ingestStatus, setIngestStatus] = useState(null);
  const [query, setQuery] = useState("How many weeks of parental leave do employees get?");
  const [queryResult, setQueryResult] = useState(null);

  async function refresh() {
    try {
      const [h, d, a] = await Promise.all([
        fetch(`${RAG_URL}/health`).then((r) => r.json()),
        fetch(`${RAG_URL}/v1/documents?limit=20`).then((r) => r.json()),
        fetch(`${RAG_URL}/v1/audit?limit=15`).then((r) => r.json()),
      ]);
      setHealth(h);
      setDocs(d.items || []);
      setAudit(a.items || []);
    } catch (err) {
      console.error("Failed to fetch AegisRAG status", err);
    }
  }

  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 4000);
    return () => clearInterval(timer);
  }, []);

  async function handleIngest(e) {
    e.preventDefault();
    const res = await fetch(`${RAG_URL}/v1/ingest`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ filename, content: docText, uploaded_by: "dashboard" }),
    });
    const data = await res.json();
    setIngestStatus(data);
    setTimeout(refresh, 800);
  }

  async function handleQuery(e) {
    e.preventDefault();
    const res = await fetch(`${RAG_URL}/v1/query`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, top_k: 4 }),
    });
    const data = await res.json();
    setQueryResult(data);
  }

  return (
    <div style={{ maxWidth: 1120, margin: "0 auto", padding: 24 }}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 20 }}>
        <div>
          <h1 style={{ margin: 0, fontSize: 24 }}>AegisRAG</h1>
          <p style={{ margin: "4px 0 0", color: "#94a3b8" }}>
            PII-Redacted, Injection-Filtered RAG with Persistent FAISS & Cited Answers
          </p>
        </div>
        <a href="http://localhost:8002/admin/" target="_blank" rel="noreferrer" style={{ color: "#38bdf8" }}>
          Open Django Admin
        </a>
      </header>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 16, marginBottom: 20 }}>
        <div style={cardStyle}>
          <div style={{ color: "#94a3b8", fontSize: 12 }}>SERVICE HEALTH</div>
          <div style={{ fontSize: 22, fontWeight: 700, marginTop: 6 }}>
            {health?.status?.toUpperCase() || "LOADING"}
          </div>
          <div style={{ fontSize: 12, color: "#94a3b8", marginTop: 6 }}>
            Postgres: {String(health?.dependencies?.postgres ?? "-")} | Redis: {String(health?.dependencies?.redis ?? "-")}
          </div>
        </div>
        <div style={cardStyle}>
          <div style={{ color: "#94a3b8", fontSize: 12 }}>PERSISTENT FAISS VECTORS</div>
          <div style={{ fontSize: 22, fontWeight: 700, marginTop: 6 }}>{health?.faiss_vectors ?? 0}</div>
          <div style={{ fontSize: 12, color: "#94a3b8", marginTop: 6 }}>Quarantined chunks excluded</div>
        </div>
        <div style={cardStyle}>
          <div style={{ color: "#94a3b8", fontSize: 12 }}>INGESTED DOCUMENTS</div>
          <div style={{ fontSize: 22, fontWeight: 700, marginTop: 6 }}>{docs.length}</div>
          <div style={{ fontSize: 12, color: "#94a3b8", marginTop: 6 }}>Tracked with full audit trail</div>
        </div>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16, marginBottom: 20 }}>
        <section style={cardStyle}>
          <h2 style={{ marginTop: 0, fontSize: 16 }}>Ask AegisRAG (Cited Answer)</h2>
          <form onSubmit={handleQuery} style={{ display: "grid", gap: 10 }}>
            <input value={query} onChange={(e) => setQuery(e.target.value)} style={{ padding: 8, borderRadius: 6 }} />
            <button type="submit" style={{ width: 140, padding: "8px 12px", borderRadius: 6, cursor: "pointer" }}>
              Query Index
            </button>
          </form>
          {queryResult && (
            <div style={{ marginTop: 12 }}>
              <div style={{ background: "#0f172a", padding: 12, borderRadius: 8 }}>{queryResult.answer}</div>
              <h3 style={{ fontSize: 13, color: "#94a3b8", marginBottom: 6 }}>
                Citations ({queryResult.citations?.length || 0}) {queryResult.cached ? "(Redis Cache Hit)" : ""}
              </h3>
              {(queryResult.citations || []).map((c) => (
                <div key={c.chunk_id} style={{ background: "#0f172a", padding: 8, borderRadius: 6, marginBottom: 6, fontSize: 12 }}>
                  <strong>[chunk:{c.chunk_id}] {c.filename}</strong> (score {c.score})
                  <div style={{ color: "#cbd5e1", marginTop: 4 }}>{c.snippet}</div>
                </div>
              ))}
            </div>
          )}
        </section>

        <section style={cardStyle}>
          <h2 style={{ marginTop: 0, fontSize: 16 }}>Async Document Ingestion</h2>
          <form onSubmit={handleIngest} style={{ display: "grid", gap: 10 }}>
            <input value={filename} onChange={(e) => setFilename(e.target.value)} style={{ padding: 8, borderRadius: 6 }} />
            <textarea rows={4} value={docText} onChange={(e) => setDocText(e.target.value)} style={{ padding: 8, borderRadius: 6 }} />
            <button type="submit" style={{ width: 160, padding: "8px 12px", borderRadius: 6, cursor: "pointer" }}>
              Queue Ingestion
            </button>
          </form>
          {ingestStatus && (
            <pre style={{ marginTop: 10, background: "#0f172a", padding: 10, borderRadius: 6, fontSize: 12 }}>
              {JSON.stringify(ingestStatus, null, 2)}
            </pre>
          )}
        </section>
      </div>

      <section style={{ ...cardStyle, marginBottom: 20 }}>
        <h2 style={{ marginTop: 0, fontSize: 16 }}>Documents & Quarantine Summary</h2>
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
          <thead>
            <tr style={{ textAlign: "left", color: "#94a3b8" }}>
              <th>File</th>
              <th>Status</th>
              <th>PII Redacted</th>
              <th>Quarantined Chunks</th>
            </tr>
          </thead>
          <tbody>
            {docs.map((d) => (
              <tr key={d.id} style={{ borderTop: "1px solid #334155" }}>
                <td style={{ padding: "6px 0" }}>{d.filename}</td>
                <td>{d.latest_status}</td>
                <td>{d.pii_redactions}</td>
                <td style={{ color: d.quarantined_chunks > 0 ? "#f87171" : "#4ade80" }}>{d.quarantined_chunks}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section style={cardStyle}>
        <h2 style={{ marginTop: 0, fontSize: 16 }}>Recent Audit Trail</h2>
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12 }}>
          <thead>
            <tr style={{ textAlign: "left", color: "#94a3b8" }}>
              <th>Event</th>
              <th>Actor</th>
              <th>Doc ID</th>
              <th>Details</th>
            </tr>
          </thead>
          <tbody>
            {audit.map((ev) => (
              <tr key={ev.id} style={{ borderTop: "1px solid #334155" }}>
                <td style={{ padding: "6px 0" }}>{ev.event_type}</td>
                <td>{ev.actor}</td>
                <td>{ev.document_id ?? "-"}</td>
                <td>{JSON.stringify(ev.details)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
