import { useCallback, useEffect, useMemo, useState } from "react";
import { Rocket, Database, LayoutDashboard, Activity, Settings2, Search, Plus } from "lucide-react";
import { Button } from "./components/ui/button";

type HealthState = {
  status: "idle" | "checking" | "online" | "offline";
  endpoint?: string;
  detail?: string;
  responseMs?: number;
  checkedAt?: string;
};

type PlatformSetting = {
  id: number;
  key: string;
  value: unknown;
  modified_at: string;
};

type DeskView = "dashboard" | "platform-settings";

const REQUEST_TIMEOUT_MS = 3500;

async function fetchWithTimeout(url: string): Promise<Response> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  try {
    return await fetch(url, {
      method: "GET",
      headers: { Accept: "application/json" },
      signal: controller.signal
    });
  } finally {
    window.clearTimeout(timer);
  }
}

function prettyJson(value: unknown): string {
  if (typeof value === "string") {
    return value;
  }
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return "{}";
  }
}

export default function App() {
  const apiBase = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim();
  const healthCandidates = useMemo(() => {
    const candidates = [
      apiBase ? `${apiBase.replace(/\/$/, "")}/api/health` : "",
      "/api/health",
      "http://127.0.0.1:8000/api/health",
      "http://127.0.0.1:8010/api/health",
      "http://localhost:8000/api/health",
      "http://localhost:8010/api/health"
    ];
    return [...new Set(candidates.filter(Boolean))];
  }, [apiBase]);

  const [view, setView] = useState<DeskView>("dashboard");
  const [health, setHealth] = useState<HealthState>({ status: "idle" });

  const [records, setRecords] = useState<PlatformSetting[]>([]);
  const [search, setSearch] = useState("");
  const [loadingRecords, setLoadingRecords] = useState(false);
  const [recordsError, setRecordsError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [keyInput, setKeyInput] = useState("");
  const [valueInput, setValueInput] = useState("{}\n");
  const [saveBusy, setSaveBusy] = useState(false);

  const selected = useMemo(
    () => records.find((r) => r.id === selectedId) || null,
    [records, selectedId]
  );

  const checkHealth = useCallback(async () => {
    setHealth((prev) => ({ ...prev, status: "checking" }));
    const startedAt = performance.now();
    for (const endpoint of healthCandidates) {
      try {
        const res = await fetchWithTimeout(endpoint);
        if (!res.ok) {
          continue;
        }
        const body = (await res.json()) as Record<string, unknown>;
        const elapsed = Math.round(performance.now() - startedAt);
        setHealth({
          status: "online",
          endpoint,
          detail: JSON.stringify(body),
          responseMs: elapsed,
          checkedAt: new Date().toLocaleTimeString()
        });
        return;
      } catch {
        // Try next candidate endpoint.
      }
    }
    setHealth({
      status: "offline",
      detail: "No reachable /api/health endpoint",
      checkedAt: new Date().toLocaleTimeString()
    });
  }, [healthCandidates]);

  const loadRecords = useCallback(
    async (query?: string) => {
      setLoadingRecords(true);
      setRecordsError(null);
      try {
        const q = (query ?? search).trim();
        const suffix = q ? `?q=${encodeURIComponent(q)}` : "";
        const res = await fetch(`/api/core/platform-settings${suffix}`, {
          headers: { Accept: "application/json" }
        });
        const body = (await res.json()) as {
          ok?: boolean;
          error?: string;
          results?: PlatformSetting[];
        };
        if (!res.ok || !body.ok) {
          throw new Error(body.error || "Failed to load records");
        }
        const next = body.results || [];
        setRecords(next);
        if (next.length === 0) {
          setSelectedId(null);
          setKeyInput("");
          setValueInput("{}\n");
        } else if (!next.some((r) => r.id === selectedId)) {
          const first = next[0];
          setSelectedId(first.id);
          setKeyInput(first.key);
          setValueInput(`${prettyJson(first.value)}\n`);
        }
      } catch (err) {
        setRecordsError(err instanceof Error ? err.message : "Failed to load records");
      } finally {
        setLoadingRecords(false);
      }
    },
    [search, selectedId]
  );

  useEffect(() => {
    void checkHealth();
    const timer = window.setInterval(() => {
      void checkHealth();
    }, 15000);
    return () => window.clearInterval(timer);
  }, [checkHealth]);

  useEffect(() => {
    if (view === "platform-settings") {
      void loadRecords();
    }
  }, [view, loadRecords]);

  const statusClass =
    health.status === "online"
      ? "bg-emerald-100 text-emerald-800"
      : health.status === "checking"
        ? "bg-amber-100 text-amber-800"
        : "bg-rose-100 text-rose-800";

  const selectRecord = (record: PlatformSetting) => {
    setSelectedId(record.id);
    setKeyInput(record.key);
    setValueInput(`${prettyJson(record.value)}\n`);
  };

  const createNew = () => {
    setSelectedId(null);
    setKeyInput("");
    setValueInput("{}\n");
  };

  const saveRecord = async () => {
    setSaveBusy(true);
    setRecordsError(null);
    try {
      let parsedValue: unknown = {};
      try {
        parsedValue = valueInput.trim() ? JSON.parse(valueInput) : {};
      } catch {
        throw new Error("Value must be valid JSON");
      }

      const payload = {
        key: keyInput.trim(),
        value: parsedValue
      };

      if (!payload.key) {
        throw new Error("Key is required");
      }

      const editing = Boolean(selected);
      const endpoint = editing ? `/api/core/platform-settings/${selected?.id}` : "/api/core/platform-settings";
      const method = editing ? "PUT" : "POST";

      const res = await fetch(endpoint, {
        method,
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json"
        },
        body: JSON.stringify(payload)
      });
      const body = (await res.json()) as { ok?: boolean; error?: string; doc?: PlatformSetting };
      if (!res.ok || !body.ok) {
        throw new Error(body.error || "Save failed");
      }

      await loadRecords();
      if (body.doc) {
        setSelectedId(body.doc.id);
        setKeyInput(body.doc.key);
        setValueInput(`${prettyJson(body.doc.value)}\n`);
      }
    } catch (err) {
      setRecordsError(err instanceof Error ? err.message : "Save failed");
    } finally {
      setSaveBusy(false);
    }
  };

  const deleteRecord = async () => {
    if (!selected) {
      return;
    }
    setSaveBusy(true);
    setRecordsError(null);
    try {
      const res = await fetch(`/api/core/platform-settings/${selected.id}`, {
        method: "DELETE",
        headers: { Accept: "application/json" }
      });
      const body = (await res.json()) as { ok?: boolean; error?: string };
      if (!res.ok || !body.ok) {
        throw new Error(body.error || "Delete failed");
      }
      createNew();
      await loadRecords();
    } catch (err) {
      setRecordsError(err instanceof Error ? err.message : "Delete failed");
    } finally {
      setSaveBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-[radial-gradient(circle_at_0%_0%,#e7efff_0,#f8faff_45%,#fdf7ef_100%)] p-6 md:p-10">
      <div className="mx-auto max-w-6xl">
        <header className="mb-8 rounded-xl border border-border bg-white/80 p-4 backdrop-blur">
          <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
            <div>
              <h1 className="text-2xl font-semibold">Galaxy Core Desk</h1>
              <p className="text-sm text-slate-600">Django + Vite + Tailwind + shadcn/ui foundation</p>
            </div>
            <div className="flex gap-2">
              <Button onClick={() => setView("dashboard")}>Dashboard</Button>
              <Button onClick={() => setView("platform-settings")}>Platform Settings</Button>
            </div>
          </div>
        </header>

        {view === "dashboard" && (
          <main className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
            <section className="rounded-xl border border-border bg-white p-4">
              <div className="mb-3 flex items-center gap-2 text-slate-700">
                <Activity size={18} />
                <h2 className="font-medium">Backend Health</h2>
              </div>
              <div className="mb-2 flex items-center justify-between">
                <span className={`rounded-full px-2 py-1 text-xs font-medium ${statusClass}`}>
                  {health.status === "online"
                    ? "Online"
                    : health.status === "checking"
                      ? "Checking"
                      : "Offline"}
                </span>
                <Button onClick={() => void checkHealth()}>Refresh</Button>
              </div>
              <p className="text-xs text-slate-600">
                Endpoint: <span className="font-mono">{health.endpoint || "not found"}</span>
              </p>
              <p className="text-xs text-slate-600">
                Response: {typeof health.responseMs === "number" ? `${health.responseMs} ms` : "-"}
              </p>
            </section>
            <section className="rounded-xl border border-border bg-white p-4">
              <div className="mb-3 flex items-center gap-2 text-slate-700">
                <LayoutDashboard size={18} />
                <h2 className="font-medium">Desk Shell</h2>
              </div>
              <p className="text-sm text-slate-600">Module runtime with list + form pattern.</p>
            </section>
            <section className="rounded-xl border border-border bg-white p-4">
              <div className="mb-3 flex items-center gap-2 text-slate-700">
                <Database size={18} />
                <h2 className="font-medium">Multi DB</h2>
              </div>
              <p className="text-sm text-slate-600">SQLite, Postgres, MySQL support scaffolded.</p>
            </section>
            <section className="rounded-xl border border-border bg-white p-4">
              <div className="mb-3 flex items-center gap-2 text-slate-700">
                <Rocket size={18} />
                <h2 className="font-medium">Coretool CLI</h2>
              </div>
              <p className="text-sm text-slate-600">Bench-like bootstrap and run commands.</p>
            </section>
          </main>
        )}

        {view === "platform-settings" && (
          <main className="grid gap-4 md:grid-cols-[340px_1fr]">
            <section className="rounded-xl border border-border bg-white p-4">
              <div className="mb-3 flex items-center justify-between">
                <div className="flex items-center gap-2 text-slate-700">
                  <Settings2 size={18} />
                  <h2 className="font-medium">Platform Settings</h2>
                </div>
                <Button onClick={createNew}>
                  <Plus size={16} /> New
                </Button>
              </div>

              <div className="mb-3 flex gap-2">
                <div className="relative flex-1">
                  <Search size={14} className="pointer-events-none absolute left-2 top-2.5 text-slate-400" />
                  <input
                    className="w-full rounded-md border border-border bg-white py-2 pl-8 pr-2 text-sm"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder="Search key"
                  />
                </div>
                <Button onClick={() => void loadRecords()}>Go</Button>
              </div>

              <div className="h-[420px] space-y-2 overflow-auto pr-1">
                {loadingRecords && <p className="text-sm text-slate-500">Loading...</p>}
                {!loadingRecords && records.length === 0 && (
                  <p className="text-sm text-slate-500">No settings found.</p>
                )}
                {records.map((row) => (
                  <button
                    key={row.id}
                    type="button"
                    onClick={() => selectRecord(row)}
                    className={`w-full rounded-md border p-3 text-left transition ${
                      row.id === selectedId
                        ? "border-blue-400 bg-blue-50"
                        : "border-border bg-white hover:border-blue-200"
                    }`}
                  >
                    <p className="font-medium text-slate-800">{row.key}</p>
                    <p className="text-xs text-slate-500">#{row.id}</p>
                  </button>
                ))}
              </div>
            </section>

            <section className="rounded-xl border border-border bg-white p-4">
              <h3 className="mb-4 text-lg font-semibold">
                {selected ? `Edit: ${selected.key}` : "Create Platform Setting"}
              </h3>

              {recordsError && (
                <div className="mb-3 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800">
                  {recordsError}
                </div>
              )}

              <div className="space-y-3">
                <label className="block">
                  <span className="mb-1 block text-sm font-medium text-slate-700">Key</span>
                  <input
                    className="w-full rounded-md border border-border bg-white px-3 py-2 text-sm"
                    value={keyInput}
                    onChange={(e) => setKeyInput(e.target.value)}
                    placeholder="theme.default"
                  />
                </label>

                <label className="block">
                  <span className="mb-1 block text-sm font-medium text-slate-700">Value (JSON)</span>
                  <textarea
                    className="h-64 w-full rounded-md border border-border bg-white px-3 py-2 font-mono text-xs"
                    value={valueInput}
                    onChange={(e) => setValueInput(e.target.value)}
                  />
                </label>
              </div>

              <div className="mt-4 flex gap-2">
                <Button onClick={() => void saveRecord()} disabled={saveBusy}>
                  {saveBusy ? "Saving..." : "Save"}
                </Button>
                <Button onClick={() => void loadRecords()} disabled={saveBusy}>
                  Reload
                </Button>
                {selected && (
                  <Button onClick={() => void deleteRecord()} disabled={saveBusy}>
                    Delete
                  </Button>
                )}
              </div>
            </section>
          </main>
        )}
      </div>
    </div>
  );
}
