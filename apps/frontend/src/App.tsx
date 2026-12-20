import { FormEvent, useCallback, useEffect, useState } from "react";
import { api, ApiError, jsonBody } from "./api";
import { formatAge, formatBytes } from "./lib/format";

type User = { username: string };
type NodeStatus = {
  status: string; last_seen_seconds_ago: number | null; active_model: string | null; agent_version?: string;
  ip_addresses?: Array<{ interface: string; address: string }>;
  snapshot?: { hardware?: { hostname?: string; ip_addresses?: Array<{ interface: string; address: string }>; cpu_percent?: number; memory?: { total: number; used: number; percent: number };
    gpus?: Array<{ name: string; gpu_utilization: number; memory_total: number; memory_used: number; temperature_c: number }>;
  }; ollama?: { version?: string }; ollama_available?: boolean };
};
type Model = { name: string; size?: number; details?: Record<string, unknown>; modified_at?: string };
type Token = { id: number; name: string; prefix: string; created_at: string; expires_at?: string; last_used_at?: string; revoked_at?: string; disabled_at?: string };
const nav = [["overview", "Overview"], ["models", "Models"], ["playground", "Playground"], ["tokens", "API tokens"], ["settings", "Settings"], ["logs", "Logs"]] as const;
type Page = typeof nav[number][0];

function ErrorNotice({ message }: { message: string }) { return <div className="notice error">{message}</div>; }

function Login({ onLogin }: { onLogin: (user: User) => void }) {
  const [username, setUsername] = useState("admin"), [password, setPassword] = useState("");
  const [error, setError] = useState(""), [busy, setBusy] = useState(false);
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError("");
    try { onLogin(await api<User>("/api/auth/login", { method: "POST", body: jsonBody({ username, password }) })); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Login failed"); }
    finally { setBusy(false); }
  }
  return <main className="login-shell"><form className="login-card" onSubmit={submit}>
    <div className="brand-mark">LC</div><p className="eyebrow">LOCAL INFERENCE CONTROL PLANE</p><h1>LLM Control</h1>
    <p className="muted">Sign in to manage your Ollama compute node.</p>{error && <ErrorNotice message={error} />}
    <label>Username<input autoComplete="username" value={username} onChange={e => setUsername(e.target.value)} required /></label>
    <label>Password<input type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required /></label>
    <button className="primary full" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
  </form></main>;
}

export default function App() {
  const [user, setUser] = useState<User | null>(null), [page, setPage] = useState<Page>("overview");
  const [loading, setLoading] = useState(true), [error, setError] = useState("");
  const [status, setStatus] = useState<NodeStatus | null>(null), [models, setModels] = useState<Model[]>([]);
  const [tokens, setTokens] = useState<Token[]>([]), [logs, setLogs] = useState<Array<Record<string, string>>>([]);
  const [settings, setSettings] = useState<Record<string, any>>({}), [refreshKey, setRefreshKey] = useState(0);
  const refresh = useCallback(async () => {
    if (!user) return;
    try {
      const [node, modelResult, tokenResult, logResult, settingsResult] = await Promise.all([
        api<NodeStatus>("/api/system/status"), api<{ models: Model[] }>("/api/models"), api<Token[]>("/api/tokens"),
        api<Array<Record<string, string>>>("/api/logs"), api<Record<string, any>>("/api/settings")
      ]);
      setStatus(node); setModels(modelResult.models || []); setTokens(tokenResult); setLogs(logResult); setSettings(settingsResult); setError("");
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 401) setUser(null);
      else setError(reason instanceof Error ? reason.message : "Unable to refresh data");
    }
  }, [user]);
  useEffect(() => { api<User>("/api/auth/me").then(setUser).catch(() => setUser(null)).finally(() => setLoading(false)); }, []);
  useEffect(() => {
    if (!user) return;
    void refresh(); const timer = window.setInterval(() => void refresh(), 15000);
    return () => window.clearInterval(timer);
  }, [user, refresh, refreshKey]);
  const doLogout = async () => { try { await api("/api/auth/logout", { method: "POST" }); } finally { setUser(null); } };
  if (loading) return <div className="loading-screen">Loading LLM Control…</div>;
  if (!user) return <Login onLogin={setUser} />;
  const nodeOnline = status?.status === "ONLINE";
  const nodeReachable = !!status && status.status !== "OFFLINE";
  const title = nav.find(item => item[0] === page)?.[1] || "Overview";
  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-mark small">LC</div><div><strong>LLM Control</strong><span>Control plane</span></div></div>
      <div className="node-pill"><span className={"dot " + (nodeReachable ? "online" : "offline")} /><div><strong>{nodeOnline ? "Compute online" : nodeReachable ? "Agent online · Ollama unavailable" : "Compute offline"}</strong><small>{status?.snapshot?.hardware?.hostname || "main-pc"}</small></div></div>
      <nav>{nav.map(([key, label]) => <button key={key} className={page === key ? "nav-item active" : "nav-item"} onClick={() => setPage(key)}><span className="nav-indicator" />{label}</button>)}</nav>
      <div className="sidebar-bottom"><div className="user-chip"><span className="avatar">{user.username.slice(0, 1).toUpperCase()}</span><div><strong>{user.username}</strong><small>Administrator</small></div></div><button className="quiet-button" onClick={doLogout}>Sign out</button></div>
    </aside>
    <main className="main-area">
      <header className="topbar"><div><p className="eyebrow">LLM CONTROL / {title.toUpperCase()}</p><h1>{title}</h1></div><div className="top-actions"><span className={"status-label " + (nodeOnline ? "success" : "warning")}><i className={"dot " + (nodeReachable ? "online" : "offline")} />{nodeOnline ? "ONLINE" : nodeReachable ? "OLLAMA UNAVAILABLE" : "OFFLINE"}</span><button className="secondary" onClick={() => setRefreshKey(value => value + 1)}>Refresh</button></div></header>
      {error && <ErrorNotice message={error} />}
      {page === "overview" && <Dashboard status={status} models={models} nodeReachable={nodeReachable} onWake={() => api<{ confirmed: boolean; message: string }>("/api/system/wake", { method: "POST" }).then(result => { window.alert(result.message); setRefreshKey(v => v + 1); }).catch(e => setError(e.message))} />}
      {page === "models" && <Models models={models} status={status} onChanged={() => setRefreshKey(v => v + 1)} onError={setError} />}
      {page === "playground" && <Playground activeModel={status?.active_model || ""} online={nodeOnline} onError={setError} />}
      {page === "tokens" && <Tokens tokens={tokens} onChanged={() => setRefreshKey(v => v + 1)} />}
      {page === "settings" && <Settings value={settings} />}
      {page === "logs" && <Logs logs={logs} />}
    </main>
  </div>;
}

function Dashboard({ status, models, nodeReachable, onWake }: { status: NodeStatus | null; models: Model[]; nodeReachable: boolean; onWake: () => void }) {
  const online = status?.status === "ONLINE", hardware = status?.snapshot?.hardware, gpu = hardware?.gpus?.[0];
  return <div className="page-content">
    {!nodeReachable && <section className="offline-banner"><div><span className="status-icon">!</span><div><strong>Compute node is unavailable</strong><p>The control plane is running. Generation and model operations will resume when the Windows PC reconnects.</p><small>Last heartbeat: {formatAge(status?.last_seen_seconds_ago)}</small></div></div><button className="primary" onClick={onWake}>Wake PC</button></section>}
    {nodeReachable && !online && <div className="notice error">The Agent is connected, but Ollama is unavailable. Check that the Ollama service is running on the compute PC.</div>}
    <div className="stats-grid">
      <Stat label="Compute node" value={online ? "Online" : "Offline"} detail={(hardware?.ip_addresses || []).map(item => item.address).join(", ") || hardware?.hostname || "main-pc"} tone={online ? "green" : "amber"} />
      <Stat label="Installed models" value={String(models.length)} detail="Last synchronized inventory" />
      <Stat label="Active model" value={status?.active_model || "Not selected"} detail={status?.snapshot?.ollama?.version || "Ollama"} />
      <Stat label="GPU utilization" value={gpu ? String(gpu.gpu_utilization) + "%" : "—"} detail={gpu?.name || "GPU telemetry unavailable"} />
    </div>
    <div className="content-grid">
      <section className="panel"><div className="panel-heading"><div><p className="eyebrow">COMPUTE</p><h2>Hardware status</h2></div><span className={"badge " + (online ? "green" : "gray")}>{online ? "Live telemetry" : "Last known"}</span></div>
        <div className="metric-list"><Metric label="CPU" value={hardware?.cpu_percent != null ? hardware.cpu_percent.toFixed(1) + "%" : "—"} percent={hardware?.cpu_percent || 0} />
          <Metric label="Memory" value={hardware?.memory ? hardware.memory.percent.toFixed(1) + "%" : "—"} percent={hardware?.memory?.percent || 0} />
          <Metric label="GPU memory" value={gpu ? formatBytes(gpu.memory_used) + " / " + formatBytes(gpu.memory_total) : "—"} percent={gpu ? gpu.memory_used / gpu.memory_total * 100 : 0} />
          <Metric label="GPU temperature" value={gpu?.temperature_c != null ? gpu.temperature_c + "°C" : "—"} percent={gpu?.temperature_c || 0} /></div>
      </section>
      <section className="panel"><div className="panel-heading"><div><p className="eyebrow">MODEL INVENTORY</p><h2>Installed models</h2></div><span className="count">{models.length}</span></div>
        {models.length ? <div className="model-list">{models.slice(0, 5).map(model => <div className="model-row" key={model.name}><div className="model-icon">M</div><div className="model-info"><strong>{model.name}</strong><small>{formatBytes(model.size)}</small></div>{model.name === status?.active_model && <span className="badge green">Active</span>}</div>)}</div> : <EmptyState title="No cached models" text={online ? "Open Models to synchronize the Ollama inventory." : "Model inventory will be refreshed when the node reconnects."} />}
      </section>
    </div>
  </div>;
}
function Stat({ label, value, detail, tone }: { label: string; value: string; detail: string; tone?: string }) {
  return <section className="stat-card"><p>{label}</p><strong className={tone || ""}>{value}</strong><small>{detail}</small></section>;
}
function Metric({ label, value, percent }: { label: string; value: string; percent: number }) {
  return <div className="metric"><div><span>{label}</span><strong>{value}</strong></div><div className="progress"><i style={{ width: Math.min(100, Math.max(0, percent)) + "%" }} /></div></div>;
}
function EmptyState({ title, text }: { title: string; text: string }) {
  return <div className="empty-state"><div className="empty-glyph">—</div><strong>{title}</strong><p>{text}</p></div>;
}

function Models({ models, status, onChanged, onError }: { models: Model[]; status: NodeStatus | null; onChanged: () => void; onError: (message: string) => void }) {
  const [modal, setModal] = useState(false), [busy, setBusy] = useState(""), [configureModel, setConfigureModel] = useState("");
  const active = status?.active_model;
  async function activate(model: string) {
    setBusy(model);
    try { await api("/api/models/activate", { method: "POST", body: jsonBody({ model }) }); onChanged(); }
    catch (e) { onError((e as Error).message); } finally { setBusy(""); }
  }
  async function deactivate() {
    setBusy("deactivate");
    try { await api("/api/models/deactivate", { method: "POST" }); onChanged(); }
    catch (e) { onError((e as Error).message); } finally { setBusy(""); }
  }
  async function remove(model: string) {
    if (!window.confirm("Delete " + model + " from Ollama?")) return;
    try { await api("/api/models/" + encodeURIComponent(model), { method: "DELETE" }); onChanged(); }
    catch (e) { onError((e as Error).message); }
  }
  return <div className="page-content">
    <div className="section-toolbar"><div><h2>Model library</h2><p className="muted">Installed models on the Windows compute node.</p></div><div className="row-actions">{active && <button className="secondary" disabled={!!busy} onClick={deactivate}>Deactivate active model</button>}<button className="primary" onClick={() => setModal(true)}>＋ Add model</button></div></div>
    {status?.status !== "ONLINE" && <ErrorNotice message="The compute node is offline. The list below is the last known inventory and may be stale." />}
    <section className="panel table-panel"><div className="table-head"><span>Model</span><span>Size</span><span>Modified</span><span>Status</span><span>Actions</span></div>
      {models.length === 0 ? <EmptyState title="No models found" text="Connect the compute PC or import a GGUF model." /> : models.map(model => <div className="table-row" key={model.name}>
        <div className="model-info"><strong>{model.name}</strong><small>{String((model.details as any)?.details?.family || "Ollama model")}</small></div><span>{formatBytes(model.size)}</span><span>{model.modified_at ? new Date(model.modified_at).toLocaleDateString() : "—"}</span><span>{model.name === active ? <span className="badge green">Active</span> : <span className="badge gray">Installed</span>}</span>
        <div className="row-actions"><button className="secondary small-button" onClick={() => setConfigureModel(model.name)}>Configure</button>{model.name !== active && <button className="secondary small-button" disabled={!!busy} onClick={() => activate(model.name)}>{busy === model.name ? "Loading…" : "Activate"}</button>}<button className="danger-link" onClick={() => remove(model.name)} disabled={model.name === active}>Delete</button></div>
      </div>)}
    </section>
    {modal && <ImportModal onClose={() => setModal(false)} onDone={() => { setModal(false); onChanged(); }} onError={onError} />}
    {configureModel && <ModelConfigModal model={configureModel} onClose={() => setConfigureModel("")} onSaved={() => { setConfigureModel(""); onChanged(); }} />}
  </div>;
}

function ImportModal({ onClose, onDone, onError }: { onClose: () => void; onDone: () => void; onError: (message: string) => void }) {
  const [mode, setMode] = useState<"url" | "hf" | "local" | "upload">("hf");
  const [url, setUrl] = useState(""), [name, setName] = useState(""), [hfToken, setHfToken] = useState("");
  const [files, setFiles] = useState<Array<{ path: string; size?: number }>>([]), [selected, setSelected] = useState("");
  const [browsePath, setBrowsePath] = useState(""), [browse, setBrowse] = useState<any>(null), [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false), [error, setError] = useState(""), [progress, setProgress] = useState("");
  const [jobId, setJobId] = useState("");
  const [parameters, setParameters] = useState({
    num_ctx: 8192, temperature: 0.7, top_p: 0.9, top_k: 40, repeat_penalty: 1.1
  });
  const [systemPrompt, setSystemPrompt] = useState("");
  const importOptions = {
    parameters,
    ...(systemPrompt.trim() ? { system: systemPrompt.trim() } : {})
  };
  async function waitForImport(jobId: string) {
    for (let attempt = 0; attempt < 1800; attempt++) {
      const job = await api<any>("/api/models/import/jobs/" + jobId);
      const detail = job.progress || {};
      setProgress(job.status === "running"
        ? (detail.status || "Importing") + (detail.bytes ? " · " + formatBytes(detail.bytes) + (detail.total ? " / " + formatBytes(detail.total) : "") : "")
        : job.status);
      if (job.status === "completed") return job;
      if (job.status === "failed") throw new Error(job.error || "Model import failed");
      if (job.status === "cancelled") throw new Error("Import cancelled");
      await new Promise(resolve => window.setTimeout(resolve, 2000));
    }
    throw new Error("Import job timed out while waiting for completion");
  }
  async function loadFiles() {
    setBusy(true); setError("");
    try { const result = await api<{ files: Array<{ path: string; size?: number }> }>("/api/models/import/huggingface/files", { method: "POST", body: jsonBody({ repo_url: url, hf_token: hfToken || null }) }); setFiles(result.files || []); if (result.files?.length) setSelected(result.files[0].path); }
    catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  async function browseDirectory(path = browsePath) {
    setBusy(true); setError("");
    try { const query = path ? "?path=" + encodeURIComponent(path) : ""; const result = await api<any>("/api/node/files" + query); setBrowse(result); setBrowsePath(result.path); }
    catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      let job: { job_id: string };
      if (mode === "url") job = await api<{ job_id: string }>("/api/models/import/url", { method: "POST", body: jsonBody({ url, name, hf_token: hfToken || null, options: importOptions }) });
      else if (mode === "hf") {
        const parts = url.replace(/\/$/, "").split("/"), owner = parts[parts.length - 2], repo = parts[parts.length - 1];
        const encoded = selected.split("/").map(encodeURIComponent).join("/");
        const direct = "https://huggingface.co/" + owner + "/" + repo + "/resolve/main/" + encoded;
        job = await api<{ job_id: string }>("/api/models/import/url", { method: "POST", body: jsonBody({ url: direct, name, hf_token: hfToken || null, options: importOptions }) });
      } else if (mode === "local") job = await api<{ job_id: string }>("/api/models/import/local", { method: "POST", body: jsonBody({ path: selected, name, options: importOptions }) });
      else {
        if (!file) throw new Error("Choose a GGUF file");
        const form = new FormData(); form.append("file", file); form.append("name", name); form.append("options", JSON.stringify(importOptions));
        job = await api<{ job_id: string }>("/api/models/import/upload", { method: "POST", body: form });
      }
      setJobId(job.job_id);
      setProgress("Queued on compute node…");
      await waitForImport(job.job_id);
      onDone();
    } catch (e) {
      const message = (e as Error).message;
      setError(message);
      onError(message);
      if (message !== "Import job timed out while waiting for completion") setJobId("");
    } finally { setBusy(false); }
  }
  async function cancelImport() {
    if (jobId) {
      try { await api("/api/models/import/jobs/" + jobId, { method: "DELETE" }); }
      catch (reason) {
        if (reason instanceof ApiError && reason.status === 409) { onClose(); return; }
        setError((reason as Error).message);
        return;
      }
    }
    onClose();
  }
  return <div className="modal-backdrop" onMouseDown={e => { if (e.target === e.currentTarget) void cancelImport(); }}><form className="modal-card" onSubmit={submit}>
    <div className="modal-heading"><div><p className="eyebrow">MODEL IMPORT</p><h2>Add a model</h2></div><button type="button" className="icon-button" onClick={() => void cancelImport()}>×</button></div>
    <div className="tabs">{(["hf", "url", "local", "upload"] as const).map(item => <button type="button" key={item} className={mode === item ? "tab active" : "tab"} onClick={() => { setMode(item); setError(""); }}>{({ hf: "Hugging Face", url: "Direct URL", local: "This PC", upload: "Upload file" } as any)[item]}</button>)}</div>
    {mode === "hf" && <><label>Repository URL<input value={url} onChange={e => setUrl(e.target.value)} placeholder="https://huggingface.co/owner/model-GGUF" required /></label><label>Hugging Face token <span className="muted">(optional)</span><input type="password" value={hfToken} onChange={e => setHfToken(e.target.value)} /></label><button type="button" className="secondary" onClick={loadFiles} disabled={busy || !url}>Find GGUF files</button>{files.length > 0 && <label>GGUF file<select value={selected} onChange={e => setSelected(e.target.value)}>{files.map(item => <option value={item.path} key={item.path}>{item.path} {item.size ? "(" + formatBytes(item.size) + ")" : ""}</option>)}</select></label>}</>}
    {mode === "url" && <label>Direct GGUF URL<input value={url} onChange={e => setUrl(e.target.value)} placeholder="https://host/path/model.gguf" required /></label>}
    {mode === "local" && <><div className="browser-toolbar"><span className="muted">Windows PC file browser</span><button type="button" className="secondary small-button" onClick={() => browseDirectory("")}>Browse</button>{browse?.parent && <button type="button" className="secondary small-button" onClick={() => browseDirectory(browse.parent)}>Up</button>}</div>{browse && <div className="file-browser"><div className="muted path-label">{browse.path}</div>{browse.entries.map((entry: any) => <button type="button" key={entry.path} className={"file-entry " + (selected === entry.path ? "selected" : "")} onClick={() => entry.is_directory ? browseDirectory(entry.path) : setSelected(entry.path)}><span>{entry.is_directory ? "▸" : "GGUF"}</span><span>{entry.name}</span><small>{entry.size ? formatBytes(entry.size) : ""}</small></button>)}</div>}<p className="muted">The Agent can browse only configured import directories.</p></>}
    {mode === "upload" && <label>GGUF file<input type="file" accept=".gguf" onChange={e => setFile(e.target.files?.[0] || null)} required /><small className="muted">The browser uploads the file to the control server, then the Agent transfers it to the compute PC.</small></label>}
    <label>Model name<input value={name} onChange={e => setName(e.target.value)} placeholder="qwen-local:latest" required pattern="[A-Za-z0-9._:-]+" /></label>
    <details className="import-options">
      <summary>Modelfile parameters</summary>
      <div className="settings-grid">
        {Object.entries(parameters).map(([key, value]) => <label key={key}>{key}
          <input type="number" min="0" step={key === "num_ctx" || key === "top_k" ? "1" : "0.05"}
            value={value}
            onChange={event => setParameters(current => ({ ...current, [key]: Number(event.target.value) }))} />
        </label>)}
      </div>
      <label>System prompt<textarea rows={3} value={systemPrompt} onChange={event => setSystemPrompt(event.target.value)} placeholder="Optional instructions applied when creating the model" /></label>
      <p className="muted">Values are embedded in the generated Modelfile. The Agent validates supported parameters and numeric ranges before model creation.</p>
    </details>
    {error && <ErrorNotice message={error} />}
    {progress && <p className="muted">{progress}</p>}
    <div className="modal-actions"><button type="button" className="secondary" onClick={cancelImport}>{jobId ? "Cancel import" : "Close"}</button><button className="primary" disabled={busy || !name || (mode === "hf" && !selected) || (mode === "local" && !selected)}>{busy ? "Importing…" : "Import model"}</button></div>
  </form></div>;
}

function Playground({ activeModel, online, onError }: { activeModel: string; online: boolean; onError: (message: string) => void }) {
  const [messages, setMessages] = useState<Array<{ role: string; content: string }>>([]);
  const [input, setInput] = useState(""), [busy, setBusy] = useState(false), [temperature, setTemperature] = useState(0.7);
  const [conversationId, setConversationId] = useState("");
  async function clearHistory() {
    if (!conversationId) { setMessages([]); return; }
    if (!window.confirm("Clear the saved conversation for this model?")) return;
    try {
      await api("/api/conversations/" + conversationId, { method: "DELETE" });
      setConversationId("");
      setMessages([]);
    } catch (reason) { onError((reason as Error).message); }
  }
  useEffect(() => {
    let cancelled = false;
    setMessages([]);
    setConversationId("");
    if (!activeModel) return;
    api<Array<{ id: string; model_name: string }>>("/api/conversations?model=" + encodeURIComponent(activeModel))
      .then(async items => {
        if (cancelled || items.length === 0) return;
        const conversation = items[0];
        const history = await api<Array<{ role: string; content: string }>>("/api/conversations/" + conversation.id + "/messages");
        if (!cancelled) {
          setConversationId(conversation.id);
          setMessages(history.map(item => ({ role: item.role, content: item.content })));
        }
      })
      .catch(() => undefined);
    return () => { cancelled = true; };
  }, [activeModel]);
  async function send(event: FormEvent) {
    event.preventDefault();
    if (!input.trim() || !activeModel || busy) return;
    const prompt = input.trim(), history = [...messages, { role: "user", content: prompt }];
    setMessages([...history, { role: "assistant", content: "" }]); setInput(""); setBusy(true);
    try {
      const response = await fetch("/api/playground/chat", {
        method: "POST", credentials: "include", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ model: activeModel, messages: history, temperature, conversation_id: conversationId || null })
      });
      if (!response.ok || !response.body) { const body = await response.json().catch(() => ({})); throw new Error(body.detail || body.error?.message || "Generation failed"); }
      const reader = response.body.getReader(), decoder = new TextDecoder();
      let buffer = "", content = "";
      while (true) {
        const { value, done } = await reader.read(); if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const events = buffer.split("\n\n"); buffer = events.pop() || "";
        for (const eventText of events) {
          const line = eventText.split("\n").find(item => item.startsWith("data: "));
          if (!line) continue;
          const data = line.slice(6); if (data === "[DONE]") continue;
          const parsed = JSON.parse(data); if (parsed.conversation_id) setConversationId(parsed.conversation_id);
          content += parsed.choices?.[0]?.delta?.content || "";
          setMessages([...history, { role: "assistant", content }]);
        }
      }
    } catch (e) { onError((e as Error).message); setMessages(history); }
    finally { setBusy(false); }
  }
  return <div className="page-content playground-page"><div className="section-toolbar"><div><h2>Model playground</h2><p className="muted">A persistent text conversation for the active model.</p></div><div className="row-actions"><span className="badge">{activeModel || "No model selected"}</span><button className="secondary small-button" onClick={clearHistory} disabled={!messages.length}>Clear history</button></div></div>
    {!online && <ErrorNotice message="Compute node is offline. The conversation remains available, but generation is disabled." />}
    <section className="panel chat-panel"><div className="chat-messages">{messages.length === 0 ? <EmptyState title="Start a conversation" text="Send a prompt to test the currently active model." /> : messages.map((message, index) => <div className={"chat-message " + message.role} key={index}><span className="message-role">{message.role === "user" ? "YOU" : "MODEL"}</span><p>{message.content || (busy && index === messages.length - 1 ? "…" : "")}</p></div>)}</div>
      <form className="chat-form" onSubmit={send}><div className="chat-options"><label>Temperature <input type="number" min="0" max="2" step="0.1" value={temperature} onChange={e => setTemperature(Number(e.target.value))} /></label><span className="muted">Text only · streaming enabled</span></div><div className="chat-input"><textarea value={input} onChange={e => setInput(e.target.value)} placeholder="Message the active model…" rows={2} onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); e.currentTarget.form?.requestSubmit(); } }} /><button className="primary" disabled={!online || !activeModel || busy || !input.trim()}>{busy ? "…" : "Send"}</button></div></form>
    </section>
  </div>;
}

function Tokens({ tokens, onChanged }: { tokens: Token[]; onChanged: () => void }) {
  const [name, setName] = useState(""), [secret, setSecret] = useState(""), [busy, setBusy] = useState(false);
  const [expiryDays, setExpiryDays] = useState("never");
  async function create(event: FormEvent) {
    event.preventDefault(); setBusy(true);
    const expires_at = expiryDays === "never"
      ? null
      : new Date(Date.now() + Number(expiryDays) * 24 * 60 * 60 * 1000).toISOString();
    try {
      const result = await api<{ token: string }>("/api/tokens", {
        method: "POST", body: jsonBody({ name, expires_at })
      });
      setSecret(result.token); setName(""); onChanged();
    } finally { setBusy(false); }
  }
  async function revoke(id: number) {
    if (window.confirm("Revoke this API token?")) { await api("/api/tokens/" + id, { method: "DELETE" }); onChanged(); }
  }
  async function setEnabled(token: Token, enabled: boolean) {
    await api("/api/tokens/" + token.id + "/status", { method: "PUT", body: jsonBody({ enabled }) });
    onChanged();
  }
  return <div className="page-content"><section className="panel"><div className="panel-heading"><div><p className="eyebrow">OPENAI-COMPATIBLE ACCESS</p><h2>Create API token</h2></div></div><form className="inline-form" onSubmit={create}><label>Token name<input value={name} onChange={e => setName(e.target.value)} placeholder="OpenCode workstation" required /></label><label>Token expiration<select aria-label="Token expiration" value={expiryDays} onChange={e => setExpiryDays(e.target.value)}><option value="never">Never expires</option><option value="7">7 days</option><option value="30">30 days</option><option value="90">90 days</option><option value="365">1 year</option></select></label><button className="primary" disabled={busy || !name}>Create token</button></form>{secret && <div className="secret-box"><strong>Copy this token now. It will not be shown again.</strong><code>{secret}</code><button className="secondary small-button" onClick={() => navigator.clipboard.writeText(secret)}>Copy</button></div>}</section>
    <section className="panel"><div className="panel-heading"><div><p className="eyebrow">ACCESS CREDENTIALS</p><h2>Existing tokens</h2></div></div><div className="token-list">{tokens.map(token => <div className="token-row" key={token.id}><div><strong>{token.name}</strong><code>{token.prefix}••••••••</code><small>Created {new Date(token.created_at).toLocaleString()} · Last used {token.last_used_at ? new Date(token.last_used_at).toLocaleString() : "Never"} · Expires {token.expires_at ? new Date(token.expires_at).toLocaleString() : "Never"}</small></div><div className="row-actions">{token.revoked_at ? <span className="badge gray">Revoked</span> : <><button className="secondary small-button" onClick={() => setEnabled(token, !!token.disabled_at)}>{token.disabled_at ? "Enable" : "Disable"}</button><button className="danger-link" onClick={() => revoke(token.id)}>Revoke</button></>}</div></div>)}</div></section>
  </div>;
}

function Settings({ value }: { value: Record<string, any> }) {
  const [defaults, setDefaults] = useState({ temperature: 0.7, top_p: 0.9, top_k: 40, num_ctx: 8192, num_predict: 2048 });
  const [keepAlive, setKeepAlive] = useState("5m");
  const [saved, setSaved] = useState(false);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [passwordMessage, setPasswordMessage] = useState("");
  useEffect(() => {
    if (value.generation_defaults) setDefaults(current => ({ ...current, ...value.generation_defaults }));
    if (value.ollama?.keep_alive !== undefined) setKeepAlive(String(value.ollama.keep_alive));
  }, [value]);
  async function save(event: FormEvent) {
    event.preventDefault();
    await api("/api/settings", { method: "PUT", body: jsonBody({ generation_defaults: defaults, ollama_keep_alive: keepAlive }) });
    setSaved(true);
  }
  async function changePassword(event: FormEvent) {
    event.preventDefault();
    setPasswordMessage("");
    try {
      await api("/api/auth/password", { method: "POST", body: jsonBody({ current_password: currentPassword, new_password: newPassword }) });
      setCurrentPassword(""); setNewPassword(""); setPasswordMessage("Password changed.");
    } catch (reason) { setPasswordMessage((reason as Error).message); }
  }
  return <div className="page-content">
    <section className="panel settings-panel"><div className="panel-heading"><div><p className="eyebrow">GENERATION DEFAULTS</p><h2>Default parameters</h2><p className="muted">Applied when a client does not override the value in its request.</p></div></div>
      <form onSubmit={save} className="settings-grid"><label>Ollama keep-alive<input value={keepAlive} onChange={e => setKeepAlive(e.target.value)} placeholder="5m, 1h or 0" /></label>{Object.entries(defaults).map(([key, val]) => <label key={key}>{key}<input type="number" min="0" step={key === "top_k" || key === "num_ctx" || key === "num_predict" ? "1" : "0.05"} value={val} onChange={e => setDefaults(current => ({ ...current, [key]: Number(e.target.value) }))} /></label>)}<div className="form-footer"><span className="muted">{saved ? "Settings saved." : "Changes are stored on the control server."} Max loaded models: 1 · API calls serialized.</span><button className="primary">Save settings</button></div></form>
    </section>
    <section className="panel settings-panel"><div className="panel-heading"><div><p className="eyebrow">ADMINISTRATOR</p><h2>Change password</h2><p className="muted">Use at least 14 characters.</p></div></div>
      <form onSubmit={changePassword} className="settings-grid"><label>Current password<input type="password" autoComplete="current-password" value={currentPassword} onChange={e => setCurrentPassword(e.target.value)} required /></label><label>New password<input type="password" autoComplete="new-password" minLength={14} value={newPassword} onChange={e => setNewPassword(e.target.value)} required /></label><div className="form-footer"><span className="muted">{passwordMessage}</span><button className="primary">Update password</button></div></form>
    </section>
  </div>;
}
function Logs({ logs }: { logs: Array<Record<string, string>> }) {
  return <div className="page-content"><section className="panel table-panel"><div className="panel-heading"><div><p className="eyebrow">AUDIT TRAIL</p><h2>Recent operations</h2></div></div>{logs.length ? logs.map((log, index) => <div className="log-row" key={log.id || index}><span className={"badge " + (log.level === "ERROR" ? "red" : "gray")}>{log.level}</span><strong>{log.action}</strong><span className="muted">{log.details}</span><time>{log.created_at ? new Date(log.created_at).toLocaleString() : ""}</time></div>) : <EmptyState title="No operations yet" text="Administrative actions will appear here." />}</section></div>;
}


function ModelConfigModal({ model, onClose, onSaved }: { model: string; onClose: () => void; onSaved: () => void }) {
  const [parameters, setParameters] = useState<Record<string, number>>({
    temperature: 0.7, top_p: 0.9, top_k: 40, num_ctx: 8192, num_predict: 2048, repeat_penalty: 1.1
  });
  const [busy, setBusy] = useState(true), [error, setError] = useState("");
  useEffect(() => {
    api<{ parameters: Record<string, number> }>("/api/models/" + encodeURIComponent(model) + "/config")
      .then(result => setParameters(current => ({ ...current, ...(result.parameters || {}) })))
      .catch(reason => setError((reason as Error).message))
      .finally(() => setBusy(false));
  }, [model]);
  async function save(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      await api("/api/models/" + encodeURIComponent(model) + "/config", {
        method: "PUT", body: jsonBody({ parameters })
      });
      onSaved();
    } catch (reason) { setError((reason as Error).message); }
    finally { setBusy(false); }
  }
  return <div className="modal-backdrop"><form className="modal-card" onSubmit={save}>
    <div className="modal-heading"><div><p className="eyebrow">MODEL SETTINGS</p><h2>{model}</h2></div><button type="button" className="icon-button" onClick={onClose}>×</button></div>
    <p className="muted">These values are stored on the control server and passed to Ollama for requests using this active model.</p>
    <div className="settings-grid">{Object.entries(parameters).map(([key, value]) => <label key={key}>{key}<input type="number" step={key === "top_k" || key === "num_ctx" || key === "num_predict" ? "1" : "0.05"} value={value} onChange={event => setParameters(current => ({ ...current, [key]: Number(event.target.value) }))} /></label>)}</div>
    {error && <ErrorNotice message={error} />}
    <div className="modal-actions"><button type="button" className="secondary" onClick={onClose}>Cancel</button><button className="primary" disabled={busy}>{busy ? "Saving…" : "Save parameters"}</button></div>
  </form></div>;
}
