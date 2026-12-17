import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowUpRight,
  ArrowRight,
  KeyRound,
  Cpu,
  Activity,
  SlidersHorizontal,
  Blocks,
  SendHorizontal,
  Radio,
  Check,
  X,
  BookOpen,
  ChevronDown,
  CircleDot,
  Waypoints,
} from "lucide-react";
import "@fontsource-variable/manrope";
import "@fontsource/ibm-plex-mono/latin-500.css";
import "./style.css";

type Route = { name: string; backend: string };
type Plan = {
  route: string;
  quality_prior: number;
  task: string;
  estimated_usd: number;
  expected_ms: number;
  calls: number;
  cache: string;
  estimated_input: number;
};
type Event = Plan & {
  verification: string;
  id: string;
  created: number;
  cost_usd: number;
  total_tokens: number;
  elapsed_ms: number;
};
type ActivityData = { routes: Route[]; events: Event[] };
type Result = { choices: [{ message: { content: string } }]; nexus: Event };
const samples = [
  ["Arithmetic", "27 * 14"],
  ["Code", "Write a Python function to reverse a list."],
  ["Lookup", "What is the capital of Italy?"],
];
const dollars = (n: number) => "$" + n.toFixed(6);
const repo = "https://github.com/antofallea/nexus-ai";

function Mark() {
  return (
    <svg width="33" height="33" viewBox="0 0 36 36" aria-hidden="true">
      <rect width="36" height="36" rx="10" fill="#192822" />
      <path
        d="M8 26V9L26 27V10M8 18L17 27M19 9L28 18"
        fill="none"
        stroke="#baff89"
        strokeWidth="3"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function Diagram({ routes, plan }: { routes: Route[]; plan?: Plan }) {
  const visible =
    routes.length <= 3
      ? routes
      : routes
          .filter((r) => r.name === plan?.route)
          .concat(routes.filter((r) => r.name !== plan?.route).slice(0, 2));
  const y = (i: number) => 90 + (i - (visible.length - 1) / 2) * 54;
  return (
    <div className="diagram">
      <svg
        viewBox="0 0 490 180"
        role="img"
        aria-label={plan ? "Selected route " + plan.route : "No route selected"}
      >
        <path d="M64 90H182" stroke="#77d888" strokeWidth="2" />
        <path
          d="M85 90H177"
          stroke="#d3ffac"
          strokeDasharray="8 8"
          strokeWidth="2"
          className="flow"
        />
        <rect
          x="20"
          y="68"
          width="44"
          height="44"
          rx="12"
          stroke="#54655e"
          fill="#283f36"
        />
        <SendHorizontal x="32" y="80" size={20} stroke="#e1efe5" />
        <text x="42" y="132" textAnchor="middle">
          INPUT
        </text>
        {visible.map((r, i) => {
          const active = r.name === plan?.route;
          const d = "M230 90 C285 90 269 " + y(i) + " 324 " + y(i);
          return (
            <g key={r.name}>
              <path
                d={d}
                stroke={active ? "#94e888" : "#4d6459"}
                strokeWidth={active ? 2 : 1.5}
                fill="none"
              />
              {active && (
                <path
                  d={d}
                  fill="none"
                  stroke="#ecffda"
                  strokeDasharray="8 10"
                  className="flow"
                  strokeWidth={2}
                />
              )}
              <rect
                x="324"
                y={y(i) - 19}
                width="146"
                height="38"
                rx="9"
                stroke={active ? "#baff95" : "#486056"}
                fill={active ? "#baff95" : "#253930"}
              />
              <Cpu
                x={336}
                y={y(i) - 8}
                size={16}
                stroke={active ? "#163424" : "#91a89b"}
              />
              <text
                x={361}
                y={y(i) + 4}
                style={{ fontSize: 13, fill: active ? "#193524" : "#bacbc2" }}
              >
                {r.name.length > 12 ? r.name.slice(0, 11) + "…" : r.name}
              </text>
              {active && (
                <Check size={14} x={448} y={y(i) - 7} stroke="#193524" />
              )}
            </g>
          );
        })}
        <circle cx="204" cy="90" r="44" fill="#aaff7e" opacity=".06" />
        <circle
          cx="204"
          cy="90"
          r="37"
          stroke="#75b475"
          strokeDasharray="2 5"
          fill="#234932"
        />
        <circle cx="204" cy="90" r="27" stroke="#8fd989" fill="#335b3c" />
        <Waypoints x="190" y="76" size={28} stroke="#c6ff9e" />
        <text x="204" y="153" textAnchor="middle">
          ROUTER
        </text>
      </svg>
      {routes.length > 3 && <small>Showing 3 of {routes.length} routes</small>}
    </div>
  );
}

function App() {
  const [prompt, setPrompt] = useState(samples[0][1]),
    [quality, setQuality] = useState(75);
  const [cache, setCache] = useState("exact"),
    [swarm, setSwarm] = useState(false),
    [integer, setInteger] = useState(false),
    [memory, setMemory] = useState(false),
    [local, setLocal] = useState(true);
  const [key, setKey] = useState(""),
    [draftKey, setDraftKey] = useState(""),
    [keyOpen, showKey] = useState(false);
  const [budget, setBudget] = useState(""),
    [limit, setLimit] = useState("");
  const [data, setData] = useState<ActivityData>({ routes: [], events: [] });
  const [plan, setPlan] = useState<Plan>(),
    [response, setResponse] = useState<Result>(),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("Connecting"),
    [refresh, reload] = useState(0);
  const supportsInteger = data.routes.some((r) => r.backend === "forge");
  const body = JSON.stringify({
    messages: [{ role: "user", content: prompt }],
    nexus: {
      quality: quality / 100,
      cache,
      swarm,
      memory,
      local_only: local,
      output_format: supportsInteger && integer && !swarm ? "integer" : "text",
      budget_usd: budget ? Number(budget) : null,
      latency_ms: limit ? Number(limit) : null,
    },
  });
  async function api(path: string, body?: string, signal?: AbortSignal) {
    const res = await fetch("/v1/" + path, {
      method: body ? "POST" : "GET",
      body,
      headers: {
        "Content-Type": "application/json",
        ...(key ? { Authorization: "Bearer " + key } : {}),
      },
      signal,
    });
    if (res.status === 401) throw new Error("Key required");
    const json = await res.json();
    if (!res.ok) throw new Error(json.error?.message || "Request rejected");
    return json;
  }
  useEffect(() => {
    const ctrl = new AbortController();
    function sync() {
      api("activity", undefined, ctrl.signal)
        .then((result) => {
          setData(result);
          setStatus("Connected");
        })
        .catch((e) => {
          if (!ctrl.signal.aborted) {
            setStatus(e.message === "Key required" ? e.message : "Offline");
            setData({ routes: [], events: [] });
          }
        });
    }
    sync();
    const timer = setInterval(sync, 6000);
    return () => {
      clearInterval(timer);
      ctrl.abort();
    };
  }, [key, refresh]);
  useEffect(() => {
    const ctrl = new AbortController();
    setError("");
    setPlan(undefined);
    setResponse(undefined);
    if (!prompt.trim() || status !== "Connected") return;
    const timeout = setTimeout(
      () =>
        api("plan", body, ctrl.signal)
          .then(setPlan)
          .catch((e) => {
            if (!ctrl.signal.aborted) setError(e.message);
          }),
      280,
    );
    return () => {
      clearTimeout(timeout);
      ctrl.abort();
    };
  }, [body, key, status]);
  async function send() {
    setBusy(true);
    setError("");
    setResponse(undefined);
    try {
      const result = await api("chat/completions", body);
      setResponse(result);
      setPlan(result.nexus);
      reload((n) => n + 1);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const demo = data.routes[0]?.backend === "demo";
  return (
    <>
      <header>
        <nav>
          <div className="brand">
            <Mark />
            NEXUS <b>AI</b>
          </div>
          <span className="sep" />
          <span className="navLabel">Console</span>
          <div className="spacer" />
          <a href="/docs" target="_blank" rel="noreferrer">
            <BookOpen size={16} />
            API docs
          </a>
          <a href={repo} target="_blank" rel="noreferrer">
            GitHub
            <ArrowUpRight size={16} />
          </a>
          <button
            className="outline"
            disabled={busy}
            onClick={() => {
              setDraftKey("");
              showKey(true);
            }}
          >
            <KeyRound size={15} />
            {key ? "Change key" : "API key"}
          </button>
        </nav>
      </header>
      <main>
        <div className="title">
          <div>
            <h1>Inference console</h1>
            <p>
              {demo
                ? "Offline demo · Rule-based answers and simulated prices."
                : "Preview the route and run a request through your gateway."}
            </p>
          </div>
          <span
            className={"status " + (status === "Connected" ? "online" : "")}
          >
            <i />
            {status}
          </span>
        </div>
        {status === "Key required" && (
          <button className="primary" onClick={() => showKey(true)}>
            Connect with API key <ArrowRight size={16} />
          </button>
        )}
        <section className="layout">
          <article className="composer">
            <h2>
              <SlidersHorizontal />
              Request <span className="spacer" />
              <span className="tag">POST /v1/chat/completions</span>
            </h2>
            <fieldset disabled={busy}>
              <label htmlFor="prompt">Prompt</label>
              <textarea
                id="prompt"
                maxLength={64000}
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                placeholder="Enter your question…"
              />
              <div className="chips">
                {samples.map(([label, value]) => (
                  <button
                    key={label}
                    onClick={() => setPrompt(value)}
                    aria-pressed={prompt === value}
                  >
                    {label}
                  </button>
                ))}
              </div>
              <div className="row">
                <label htmlFor="floor">Minimum quality score</label>
                <output>{(quality / 100).toFixed(2)}</output>
              </div>
              <input
                id="floor"
                type="range"
                min="0"
                max="100"
                value={quality}
                onChange={(e) => setQuality(Number(e.target.value))}
                style={{
                  background:
                    "linear-gradient(90deg,#258054 " +
                    quality +
                    "%,#e0e9e1 " +
                    quality +
                    "%)",
                }}
              />
              <details>
                <summary>
                  Routing controls <ChevronDown size={16} />
                </summary>
                <div className="options">
                  <label>
                    Budget (USD)
                    <input
                      type="number"
                      step="any"
                      min="0"
                      placeholder="Unlimited"
                      value={budget}
                      onChange={(e) => setBudget(e.target.value)}
                    />
                  </label>
                  <label>
                    Latency (ms)
                    <input
                      type="number"
                      min="1"
                      placeholder="Unlimited"
                      value={limit}
                      onChange={(e) => setLimit(e.target.value)}
                    />
                  </label>
                  <label>
                    Cache
                    <select
                      disabled={swarm}
                      value={swarm ? "off" : cache}
                      onChange={(e) => setCache(e.target.value)}
                    >
                      <option value="exact">Exact</option>
                      <option value="semantic">Semantic</option>
                      <option value="off">Off</option>
                    </select>
                  </label>
                  <label>
                    <input
                      type="checkbox"
                      checked={local}
                      onChange={(e) => setLocal(e.target.checked)}
                    />
                    Local only
                  </label>
                  <label>
                    <input
                      type="checkbox"
                      checked={memory}
                      onChange={(e) => setMemory(e.target.checked)}
                    />
                    Use memory
                  </label>
                  <label>
                    <input
                      type="checkbox"
                      checked={swarm}
                      onChange={(e) => setSwarm(e.target.checked)}
                    />
                    Swarm review
                  </label>
                  {supportsInteger && (
                    <label>
                      <input
                        type="checkbox"
                        checked={!swarm && integer}
                        disabled={swarm}
                        onChange={(e) => setInteger(e.target.checked)}
                      />
                      Integer only
                    </label>
                  )}
                </div>
                {!local && (
                  <p>
                    Configured cloud providers may receive the prompt and
                    selected memory.
                  </p>
                )}
              </details>
              <button
                className="primary"
                disabled={!plan || busy}
                onClick={send}
              >
                {busy ? "Running…" : "Run request"}
                <ArrowRight size={18} />
              </button>
            </fieldset>
          </article>
          <article className="routing">
            <h2>
              <Blocks />
              {response ? "Executed route" : "Route preview"}
              <span className="spacer" />
              <span className="tag">{plan?.task || "Waiting"}</span>
            </h2>
            <Diagram routes={data.routes} plan={plan} />
            <div className="stats">
              {[
                [
                  response ? "Cost" : "Est. cost",
                  response
                    ? dollars(response.nexus.cost_usd)
                    : plan
                      ? dollars(plan.estimated_usd)
                      : "—",
                ],
                [
                  response ? "Latency" : "Est. latency",
                  response
                    ? response.nexus.elapsed_ms + " ms"
                    : plan
                      ? plan.expected_ms + " ms"
                      : "—",
                ],
                ["Model calls", plan?.calls ?? "—"],
              ].map(([label, v]) => (
                <div key={label}>
                  <span>{label}</span>
                  <strong>{v}</strong>
                </div>
              ))}
            </div>
            <div className="result" aria-live="polite">
              <div className="row">
                <label>
                  <Radio size={16} />
                  Response
                </label>
                <small>{plan && "Cache · " + plan.cache}</small>
              </div>
              {response?.nexus.verification === "calculator_override" && (
                <p>Corrected by the integer calculator after review.</p>
              )}
              {response?.nexus.verification === "arithmetic_match" && (
                <p>Checked by the integer calculator.</p>
              )}
              {response?.nexus.verification ===
                "insufficient_output_budget" && (
                <p>Output limit too small for a verified answer.</p>
              )}
              {error ? (
                <p className="error">{error}</p>
              ) : response ? (
                <pre>
                  {response.choices[0].message.content || "Empty response"}
                </pre>
              ) : (
                <p>
                  {busy
                    ? "Waiting for inference…"
                    : "Run a request to see the answer here."}
                </p>
              )}
            </div>
          </article>
        </section>
        <article className="activity">
          <h2>
            <Activity />
            Recent requests
            <span className="spacer" />
            <small>Last {data.events.length} of 100</small>
          </h2>
          {data.events.length ? (
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    {[
                      "Time",
                      "Route",
                      "Task",
                      "Tokens",
                      "Cache",
                      "Cost",
                      "Latency",
                    ].map((v) => (
                      <th key={v}>{v}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {data.events.map((e) => (
                    <tr key={e.id}>
                      <td>{new Date(1000 * e.created).toLocaleTimeString()}</td>
                      <td>
                        <strong>{e.route}</strong>
                      </td>
                      <td>{e.task}</td>
                      <td>{e.total_tokens}</td>
                      <td>{e.cache}</td>
                      <td>{dollars(e.cost_usd)}</td>
                      <td>{e.elapsed_ms} ms</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="empty">
              <CircleDot size={16} />
              Completed requests will appear here. Prompts stay out of this log.
            </div>
          )}
        </article>
        <footer>
          NEXUS AI / 1.0.0-rc.2
          <span>Quality scores and cost limits are estimates.</span>
        </footer>
      </main>
      {keyOpen && (
        <div className="shade">
          <form
            role="dialog"
            aria-label="Connect"
            onSubmit={(e) => {
              e.preventDefault();
              setKey(draftKey.trim());
              setDraftKey("");
              showKey(false);
            }}
          >
            <h2>
              Gateway API key
              <span className="spacer" />
              <button
                type="button"
                aria-label="Close"
                onClick={() => {
                  showKey(false);
                  setDraftKey("");
                }}
              >
                <X size={20} />
              </button>
            </h2>
            <p>
              Held in this tab until reload. Use your NEXUS key, never a
              provider key.
            </p>
            <input
              autoFocus
              aria-label="Gateway key"
              autoComplete="off"
              type="password"
              value={draftKey}
              onChange={(e) => setDraftKey(e.target.value)}
            />
            <button className="primary" type="submit">
              {draftKey ? "Connect" : "Clear key"}
            </button>
          </form>
        </div>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
