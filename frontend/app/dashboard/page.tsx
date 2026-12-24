"use client";

import { useCallback, useEffect, useState } from "react";
import { motion } from "framer-motion";
import {
  Archive,
  ArrowUpRight,
  BarChart3,
  FileUp,
  Layers3,
  LayoutDashboard,
  MessageSquareText,
  RefreshCw,
  ShieldCheck,
  Trash2,
  Users,
} from "lucide-react";

import { BACKEND_URL } from "@/lib/api";

const STORAGE_KEY = "adminToken";
const OFFLINE = "The backend cannot be reached. The data below may be out of date.";

type ViewKey = "overview" | "leads" | "transcripts" | "knowledge";

type LeadRow = {
  id: number;
  name: string | null;
  email: string;
  check_in_date: string | null;
  message: string;
  created_at: string;
};

type TranscriptRow = {
  id: number;
  session_id: string;
  role: string;
  content: string;
  created_at: string;
};

type ChatSessionRow = {
  session_id: string;
  session_title: string | null;
  summary: string | null;
  message_count: number;
  created_at: string | null;
  last_activity: string | null;
};

type KnowledgeBaseDocument = {
  id: number;
  original_name: string;
  file_type: string;
  created_at: string | null;
  source?: string;
  size?: number;
  can_delete?: boolean;
};

type Metrics = {
  lead_count: number;
  transcript_count: number;
  active_sessions: number;
  knowledge_base_documents: number;
  messages_today: number;
  latest_activity: string | null;
  answer_coverage: number | null;
};

const navItems: Array<{ key: ViewKey; label: string; icon: typeof LayoutDashboard }> = [
  { key: "overview", label: "Overview", icon: LayoutDashboard },
  { key: "leads", label: "Lead management", icon: Users },
  { key: "transcripts", label: "Live transcripts", icon: MessageSquareText },
  { key: "knowledge", label: "Knowledge base", icon: Archive },
];

export default function DashboardPage() {
  const [activeView, setActiveView] = useState<ViewKey>("overview");
  const [adminToken, setAdminToken] = useState("");
  const [tokenInput, setTokenInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [errorText, setErrorText] = useState("");

  const [metrics, setMetrics] = useState<Metrics>({
    lead_count: 0,
    transcript_count: 0,
    active_sessions: 0,
    knowledge_base_documents: 0,
    messages_today: 0,
    latest_activity: null,
    answer_coverage: null,
  });
  const [leads, setLeads] = useState<LeadRow[]>([]);
  const [transcripts, setTranscripts] = useState<TranscriptRow[]>([]);
  const [sessions, setSessions] = useState<ChatSessionRow[]>([]);
  const [documents, setDocuments] = useState<KnowledgeBaseDocument[]>([]);
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [isDraggingFile, setIsDraggingFile] = useState(false);
  const [confirmingDelete, setConfirmingDelete] = useState<string | null>(null);

  const latestLead = leads[0];
  const latestTranscript = transcripts[0];
  const latestSession = sessions[0];
  // Uploads come newest first, after the built-in document, which has no date.
  const latestDocument = documents.find((document) => document.created_at) ?? documents[0];

  const loadDashboard = useCallback(async (tokenToUse: string, inBackground = false) => {
    if (!tokenToUse) {
      return;
    }

    if (!inBackground) {
      setLoading(true);
      setErrorText("");
    }

    try {
      const [metricsResponse, leadsResponse, transcriptsResponse, sessionsResponse, knowledgeBaseResponse] = await Promise.all([
        fetch(`${BACKEND_URL}/admin/metrics`, {
          headers: { "X-Admin-Token": tokenToUse },
        }),
        fetch(`${BACKEND_URL}/admin/leads`, {
          headers: { "X-Admin-Token": tokenToUse },
        }),
        fetch(`${BACKEND_URL}/admin/transcripts`, {
          headers: { "X-Admin-Token": tokenToUse },
        }),
        fetch(`${BACKEND_URL}/admin/sessions`, {
          headers: { "X-Admin-Token": tokenToUse },
        }),
        fetch(`${BACKEND_URL}/admin/knowledge-base`, {
          headers: { "X-Admin-Token": tokenToUse },
        }),
      ]);

      const responses = [metricsResponse, leadsResponse, transcriptsResponse, sessionsResponse, knowledgeBaseResponse];
      // The backend only rate-limits wrong tokens, so 429 also means this token is not valid.
      if (responses.some((response) => response.status === 403 || response.status === 429)) {
        const tooMany = responses.some((response) => response.status === 429);
        setErrorText(tooMany ? "Too many attempts. Please wait a minute and try again." : "Invalid admin token.");
        setAdminToken("");
        setTokenInput("");
        localStorage.removeItem(STORAGE_KEY);
        return;
      }
      if (responses.some((response) => !response.ok)) {
        throw new Error("The dashboard data could not be loaded.");
      }

      const metricsData = (await metricsResponse.json()) as Metrics;
      const leadsData = (await leadsResponse.json()) as { leads: LeadRow[] };
      const transcriptsData = (await transcriptsResponse.json()) as { transcripts: TranscriptRow[] };
      const sessionsData = (await sessionsResponse.json()) as { sessions: ChatSessionRow[] };
      const knowledgeBaseData = (await knowledgeBaseResponse.json()) as { documents: KnowledgeBaseDocument[] };

      setMetrics(metricsData);
      setLeads(leadsData.leads ?? []);
      setTranscripts(transcriptsData.transcripts ?? []);
      setSessions(sessionsData.sessions ?? []);
      setDocuments(knowledgeBaseData.documents ?? []);
      if (inBackground) {
        setErrorText((current) => (current === OFFLINE ? "" : current));
      }
    } catch (error) {
      // A passing network problem must not sign the admin out.
      console.error(error);
      setErrorText(OFFLINE);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const timeoutId = window.setTimeout(() => {
      const storedToken = localStorage.getItem(STORAGE_KEY) ?? "";
      if (!storedToken) {
        return;
      }

      setAdminToken(storedToken);
      setTokenInput(storedToken);
      void loadDashboard(storedToken);
    }, 0);

    return () => window.clearTimeout(timeoutId);
  }, [loadDashboard]);

  useEffect(() => {
    if (!adminToken) {
      return;
    }

    const intervalId = window.setInterval(() => {
      void loadDashboard(adminToken, true);
    }, 15000);

    return () => window.clearInterval(intervalId);
  }, [adminToken, loadDashboard]);

  const apiFetch = async (path: string, options: RequestInit = {}) => {
    return fetch(`${BACKEND_URL}${path}`, {
      ...options,
      headers: {
        ...(options.headers ?? {}),
        "X-Admin-Token": adminToken,
      },
    });
  };

  const unlockDashboard = async () => {
    const trimmedToken = tokenInput.trim();
    if (!trimmedToken) {
      setErrorText("Enter the admin token to continue.");
      return;
    }

    localStorage.setItem(STORAGE_KEY, trimmedToken);
    setAdminToken(trimmedToken);
    setTokenInput(trimmedToken);
    await loadDashboard(trimmedToken);
  };

  const refreshDashboard = async () => {
    if (!adminToken) {
      return;
    }
    await loadDashboard(adminToken);
  };

  const deleteLead = async (leadId: number) => {
    const response = await apiFetch(`/admin/leads/${leadId}`, { method: "DELETE" });
    if (!response.ok) {
      setErrorText("The lead could not be deleted.");
      return;
    }
    await refreshDashboard();
  };

  const uploadKnowledgeBaseFile = async () => {
    if (!uploadFile) {
      setErrorText("Choose a .txt, .md, or .pdf file first.");
      return;
    }

    const formData = new FormData();
    formData.append("file", uploadFile);

    setIsUploading(true);
    setErrorText("");
    try {
      const response = await apiFetch("/admin/knowledge-base/upload", { method: "POST", body: formData });
      if (!response.ok) {
        const payload = (await response.json().catch(() => ({}))) as { detail?: string };
        setErrorText(payload.detail ?? "The document could not be uploaded.");
        return;
      }
      setUploadFile(null);
      await refreshDashboard();
    } catch {
      setErrorText("The document could not be uploaded.");
    } finally {
      setIsUploading(false);
    }
  };

  /** The first click asks for confirmation, the second one deletes. */
  const confirmDelete = (key: string, remove: () => Promise<void>) => {
    if (confirmingDelete !== key) {
      setConfirmingDelete(key);
      return;
    }
    setConfirmingDelete(null);
    void remove();
  };

  const deleteKnowledgeBaseDocument = async (documentId: number) => {
    const response = await apiFetch(`/admin/knowledge-base/${documentId}`, { method: "DELETE" });
    if (!response.ok) {
      setErrorText("The document could not be deleted.");
      return;
    }
    await refreshDashboard();
  };

  const overviewCards = [
    { label: "Leads", value: metrics.lead_count, icon: Users },
    { label: "Messages", value: metrics.transcript_count, icon: MessageSquareText },
    { label: "Conversations", value: metrics.active_sessions, icon: BarChart3 },
    { label: "KB documents", value: metrics.knowledge_base_documents, icon: Archive },
  ];

  const formatTimestamp = (value: string | null | undefined) => {
    if (!value) {
      return "-";
    }

    // The backend sends UTC times without a time zone.
    const parsedDate = new Date(/(Z|[+-]\d\d:\d\d)$/.test(value) ? value : `${value}Z`);
    if (Number.isNaN(parsedDate.getTime())) {
      return value;
    }

    return `${parsedDate.toISOString().replace("T", " ").slice(0, 16)} UTC`;
  };

  const formatSessionTitle = (session: ChatSessionRow | undefined) => {
    if (!session) {
      return "No sessions yet";
    }

    return session.session_title?.trim() || `Conversation ${session.session_id.slice(0, 8)}`;
  };

  if (!adminToken) {
    return (
      <div className="relative h-[100dvh] overflow-hidden bg-[#07070b] text-white">
        <div className="absolute inset-0 " />
        <div className="relative z-10 flex min-h-screen items-center justify-center px-4 py-10">
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            className="w-full max-w-xl rounded-[2rem] border border-white/10 bg-white/[0.06] p-6 shadow-[0_40px_120px_rgba(0,0,0,0.6)] backdrop-blur-3xl md:p-8"
          >
            <div className="mb-6 flex items-center gap-3">
              <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-cyan-400 to-fuchsia-500 text-black">
                <ShieldCheck className="h-6 w-6" />
              </div>
              <div>
                <p className="text-xs uppercase tracking-[0.35em] text-white/40">Admin access</p>
                <h1 className="text-2xl font-semibold text-white">Unlock the dashboard</h1>
              </div>
            </div>

            <p className="mb-6 text-sm leading-7 text-white/55">
              This page is protected by the admin token and exposes lead management, live transcripts, analytics, and knowledge-base controls.
            </p>

            <div className="space-y-3">
              <input
                value={tokenInput}
                onChange={(event) => setTokenInput(event.target.value)}
                type="password"
                onKeyDown={(event) => {
                  if (event.key === "Enter") {
                    void unlockDashboard();
                  }
                }}
                aria-label="Admin token"
                placeholder="Enter admin token"
                className="w-full rounded-2xl border border-white/10 bg-black/25 px-4 py-3 text-sm text-white outline-none placeholder:text-white/25 focus:border-cyan-400/40"
              />
              <button
                type="button"
                onClick={() => void unlockDashboard()}
                className="inline-flex w-full items-center justify-center gap-2 rounded-2xl bg-gradient-to-r from-cyan-400 to-fuchsia-500 px-4 py-3 text-sm font-semibold text-black transition hover:scale-[1.01]"
              >
                <ShieldCheck className="h-4 w-4" />
                Unlock dashboard
              </button>
            </div>

            {errorText ? <p className="mt-4 text-sm text-rose-300">{errorText}</p> : null}
          </motion.div>
        </div>
      </div>
    );
  }

  return (
    <div className="relative h-[100dvh] overflow-hidden bg-[#07070b] text-white">
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_top_left,_rgba(77,124,255,0.28),_transparent_30%),radial-gradient(circle_at_top_right,_rgba(236,72,153,0.18),_transparent_28%),radial-gradient(circle_at_bottom,_rgba(16,185,129,0.10),_transparent_38%),linear-gradient(180deg,_#09090f_0%,_#050509_100%)]" />
      <div className="absolute left-[-8rem] top-16 h-72 w-72 rounded-full bg-cyan-400/18 blur-3xl" />
      <div className="absolute right-[-6rem] top-32 h-80 w-80 rounded-full bg-fuchsia-500/16 blur-3xl" />
      <div className="absolute bottom-0 left-1/3 h-72 w-72 rounded-full bg-emerald-400/10 blur-3xl" />
      <div className="relative z-10 mx-auto flex h-full w-full max-w-[1700px] gap-5 p-4 md:p-6">
        <aside className="hidden w-[290px] shrink-0 flex-col justify-between rounded-[2rem] border border-white/10 bg-white/[0.06] p-5 shadow-[0_35px_90px_rgba(0,0,0,0.55)] backdrop-blur-3xl lg:flex">
          <div className="space-y-6">
            <div className="flex items-center gap-3">
              <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-cyan-400 to-fuchsia-500 text-black shadow-[0_20px_40px_rgba(34,211,238,0.16)]">
                <LayoutDashboard className="h-6 w-6" />
              </div>
              <div>
                <p className="text-[11px] uppercase tracking-[0.35em] text-white/40">Admin console</p>
                <h2 className="text-lg font-semibold text-white">Operations dashboard</h2>
              </div>
            </div>

            <nav className="space-y-2">
              {navItems.map((item) => {
                const Icon = item.icon;
                const isActive = activeView === item.key;
                return (
                  <button
                    key={item.key}
                    type="button"
                    onClick={() => setActiveView(item.key)}
                    className={`flex w-full items-center gap-3 rounded-2xl border px-4 py-3 text-left text-sm transition ${
                      isActive
                        ? "border-cyan-400/30 bg-white/10 text-white shadow-[0_18px_40px_rgba(34,211,238,0.08)]"
                        : "border-white/10 bg-white/5 text-white/65 hover:border-white/20 hover:bg-white/8 hover:text-white"
                    }`}
                  >
                    <Icon className="h-4 w-4" />
                    {item.label}
                  </button>
                );
              })}
            </nav>

            <div className="rounded-[1.5rem] border border-white/10 bg-black/20 p-4">
              <div className="mb-3 flex items-center gap-2 text-white/80">
                <RefreshCw className="h-4 w-4 text-cyan-300" />
                Live connection
              </div>
              <p className="text-sm leading-7 text-white/55">
                Every panel is driven by the backend so the dashboard reflects leads, transcripts, and KB files in real time.
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => void refreshDashboard()}
            className="inline-flex items-center justify-center gap-2 rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-sm text-white/75 transition hover:bg-white/10 hover:text-white"
          >
            <RefreshCw className="h-4 w-4" />
            Refresh data
          </button>
        </aside>

        <main className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-[2.25rem] border border-white/10 bg-white/[0.05] shadow-[0_40px_120px_rgba(0,0,0,0.62)] backdrop-blur-3xl">
          <motion.header
            initial={{ opacity: 0, y: -10 }}
            animate={{ opacity: 1, y: 0 }}
            className="flex flex-wrap items-center justify-between gap-4 border-b border-white/10 px-5 py-4 md:px-8"
          >
            <div>
              <p className="text-[11px] uppercase tracking-[0.35em] text-white/40">Admin dashboard</p>
              <h1 className="mt-1 text-2xl font-semibold text-white md:text-3xl">Lead management, transcripts, analytics, and KB control</h1>
            </div>
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={() => void refreshDashboard()}
                className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-4 py-2 text-xs font-medium text-white/75 transition hover:bg-white/10 hover:text-white"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Refresh
              </button>
              <button
                type="button"
                onClick={() => {
                  localStorage.removeItem(STORAGE_KEY);
                  setAdminToken("");
                  setTokenInput("");
                }}
                className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-4 py-2 text-xs font-medium text-white/65 transition hover:bg-white/10 hover:text-white"
              >
                <ShieldCheck className="h-3.5 w-3.5" />
                Lock
              </button>
            </div>
          </motion.header>

          <div className="flex min-h-0 flex-1 flex-col overflow-hidden px-4 py-4 md:px-8 md:py-6">
            <nav aria-label="Dashboard sections" className="mb-4 flex shrink-0 gap-2 overflow-x-auto pb-1 lg:hidden">
              {navItems.map((item) => (
                <button
                  key={item.key}
                  type="button"
                  onClick={() => setActiveView(item.key)}
                  className={`shrink-0 rounded-full border px-4 py-2 text-xs transition ${
                    activeView === item.key
                      ? "border-cyan-400/30 bg-white/10 text-white"
                      : "border-white/10 bg-white/5 text-white/65"
                  }`}
                >
                  {item.label}
                </button>
              ))}
            </nav>
            {loading ? <div className="mb-4 rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-sm text-white/60">Loading dashboard data...</div> : null}
            {errorText ? <div className="mb-4 rounded-2xl border border-rose-400/20 bg-rose-400/10 px-4 py-3 text-sm text-rose-200">{errorText}</div> : null}

            {activeView === "overview" ? (
              <div className="min-h-0 space-y-6 overflow-y-auto pr-1">
                <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
                  {overviewCards.map((card) => {
                    const Icon = card.icon;
                    return (
                      <motion.div
                        key={card.label}
                        initial={{ opacity: 0, y: 12 }}
                        animate={{ opacity: 1, y: 0 }}
                        className="rounded-[1.75rem] border border-white/10 bg-white/[0.05] p-5 shadow-[0_18px_45px_rgba(0,0,0,0.28)]"
                      >
                        <div className="mb-4 flex items-center justify-between text-white/65">
                          <span className="text-sm">{card.label}</span>
                          <Icon className="h-5 w-5" />
                        </div>
                        <div className="text-3xl font-semibold text-white">{card.value}</div>
                      </motion.div>
                    );
                  })}
                </section>

                <section className="grid gap-4 xl:grid-cols-[1.3fr_0.7fr]">
                  <div className="rounded-[1.75rem] border border-white/10 bg-black/20 p-5">
                    <div className="mb-4 flex items-center justify-between">
                      <div>
                        <p className="text-xs uppercase tracking-[0.3em] text-white/35">Performance metrics</p>
                        <h2 className="mt-1 text-xl font-semibold text-white">System activity</h2>
                      </div>
                      <BarChart3 className="h-5 w-5 text-cyan-300" />
                    </div>
                    <div className="space-y-4 text-sm text-white/65">
                      <div className="flex items-center justify-between">
                        <span>Messages today</span>
                        <span className="font-medium text-white">{metrics.messages_today}</span>
                      </div>
                      <div className="flex items-center justify-between">
                        <span>Replies backed by a source</span>
                        <span className="font-medium text-white">
                          {metrics.answer_coverage === null ? "No replies yet" : `${metrics.answer_coverage}%`}
                        </span>
                      </div>
                      <div className="h-2 rounded-full bg-white/8">
                        <div
                          className="h-2 rounded-full bg-gradient-to-r from-emerald-400 to-cyan-400"
                          style={{ width: `${metrics.answer_coverage ?? 0}%` }}
                        />
                      </div>
                      <div className="flex items-center justify-between">
                        <span>Knowledge base docs</span>
                        <span className="font-medium text-white">{metrics.knowledge_base_documents}</span>
                      </div>
                    </div>
                  </div>

                  <div className="rounded-[1.75rem] border border-white/10 bg-black/20 p-5">
                    <div className="mb-4 flex items-center justify-between">
                      <div>
                        <p className="text-xs uppercase tracking-[0.3em] text-white/35">Latest activity</p>
                        <h2 className="mt-1 text-xl font-semibold text-white">Freshest records</h2>
                      </div>
                      <ArrowUpRight className="h-5 w-5 text-fuchsia-300" />
                    </div>
                    <div className="space-y-4 text-sm text-white/68">
                      <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
                        <p className="text-white/40">Latest lead</p>
                        <p className="mt-1 font-medium text-white">{latestLead ? (latestLead.name ?? "Name not given") : "No leads yet"}</p>
                        <p className="mt-1 text-white/55">{latestLead ? latestLead.email : "Lead table is empty."}</p>
                      </div>
                      <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
                        <p className="text-white/40">Latest transcript</p>
                        <p className="mt-1 font-medium text-white">{formatSessionTitle(latestSession)}</p>
                        <p className="mt-1 line-clamp-3 text-white/55">{latestTranscript ? latestTranscript.content : "Conversation logs will appear here as users chat."}</p>
                      </div>
                      <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
                        <p className="text-white/40">Latest KB update</p>
                        <p className="mt-1 font-medium text-white">{latestDocument?.original_name ?? "No documents yet"}</p>
                        <p className="mt-1 text-white/55">{latestDocument?.created_at ? formatTimestamp(latestDocument.created_at) : "Included with the app"}</p>
                      </div>
                    </div>
                  </div>
                </section>
              </div>
            ) : null}

            {activeView === "leads" ? (
              <section className="min-h-0 flex-1 rounded-[1.75rem] border border-white/10 bg-black/20 p-5">
                <div className="mb-5 flex items-center justify-between">
                  <div>
                    <p className="text-xs uppercase tracking-[0.3em] text-white/35">Lead management</p>
                    <h2 className="mt-1 text-xl font-semibold text-white">Captured contacts</h2>
                  </div>
                  <Users className="h-5 w-5 text-cyan-300" />
                </div>
                <div className="min-h-0 overflow-hidden rounded-[1.5rem] border border-white/10">
                  <div className="max-h-[calc(100dvh-18rem)] overflow-auto">
                    <table className="min-w-full divide-y divide-white/10 text-left text-sm">
                      <thead className="bg-white/5 text-white/45">
                        <tr>
                          <th className="px-4 py-3 font-medium">Name</th>
                          <th className="px-4 py-3 font-medium">Email</th>
                          <th className="whitespace-nowrap px-4 py-3 font-medium">Check-in</th>
                          <th className="px-4 py-3 font-medium">Message</th>
                          <th className="px-4 py-3 font-medium">Created</th>
                          <th className="px-4 py-3 font-medium">Action</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-white/10">
                        {leads.length === 0 ? (
                          <tr>
                            <td colSpan={6} className="px-4 py-8 text-center text-white/45">
                              No leads captured yet.
                            </td>
                          </tr>
                        ) : (
                          leads.map((lead) => (
                            <tr key={lead.id} className="bg-white/[0.02] hover:bg-white/[0.04]">
                              <td className="whitespace-nowrap px-4 py-4 font-medium text-white">{lead.name ?? "Not given"}</td>
                              <td className="px-4 py-4 text-white/65">{lead.email}</td>
                              <td className="whitespace-nowrap px-4 py-4 text-white/65">{lead.check_in_date ?? "Not given"}</td>
                              <td className="px-4 py-4 text-white/55">
                                <span className="line-clamp-2 min-w-48 max-w-md">{lead.message}</span>
                              </td>
                              <td className="whitespace-nowrap px-4 py-4 text-white/50">{formatTimestamp(lead.created_at)}</td>
                              <td className="px-4 py-4">
                                <button
                                  type="button"
                                  onClick={() => confirmDelete(`lead-${lead.id}`, () => deleteLead(lead.id))}
                                  className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-2 text-xs text-white/65 transition hover:border-rose-400/30 hover:bg-rose-400/10 hover:text-rose-200"
                                >
                                  <Trash2 className="h-3.5 w-3.5" />
                                  {confirmingDelete === `lead-${lead.id}` ? "Confirm delete" : "Delete"}
                                </button>
                              </td>
                            </tr>
                          ))
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>
              </section>
            ) : null}

            {activeView === "transcripts" ? (
              <section className="min-h-0 flex-1 rounded-[1.75rem] border border-white/10 bg-black/20 p-5">
                <div className="mb-5 flex items-center justify-between">
                  <div>
                    <p className="text-xs uppercase tracking-[0.3em] text-white/35">Live chat transcripts</p>
                    <h2 className="mt-1 text-xl font-semibold text-white">Recent conversation logs</h2>
                  </div>
                  <MessageSquareText className="h-5 w-5 text-fuchsia-300" />
                </div>
                <div className="mb-5 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                  {sessions.length === 0 ? (
                    <div className="rounded-2xl border border-white/10 bg-white/5 p-4 text-sm text-white/45 md:col-span-2 xl:col-span-3">
                      No sessions yet.
                    </div>
                  ) : (
                    sessions.map((session) => (
                      <div key={session.session_id} className="rounded-2xl border border-white/10 bg-white/5 p-4">
                        <p className="text-sm font-medium text-white">{formatSessionTitle(session)}</p>
                        <p className="mt-2 text-xs uppercase tracking-[0.25em] text-white/35">{session.message_count} messages</p>
                        <p className="mt-1 text-xs text-white/50">{formatTimestamp(session.last_activity)}</p>
                      </div>
                    ))
                  )}
                </div>
                <div className="min-h-0 overflow-hidden rounded-[1.5rem] border border-white/10 bg-white/[0.03]">
                  <div className="max-h-[calc(100dvh-16rem)] overflow-y-auto p-4 md:p-5">
                    <div className="grid gap-4 lg:grid-cols-2">
                  {transcripts.length === 0 ? (
                    <div className="rounded-[1.5rem] border border-white/10 bg-white/5 p-6 text-white/45 lg:col-span-2">
                      No transcript entries yet.
                    </div>
                  ) : (
                    transcripts.map((transcript) => (
                      <article key={transcript.id} className="rounded-[1.5rem] border border-white/10 bg-white/5 p-4">
                        <div className="mb-3 flex items-center justify-between gap-3">
                          <div>
                            <p className="text-[11px] uppercase tracking-[0.3em] text-white/35">Session</p>
                            <h3 className="mt-1 text-sm font-semibold text-white">{formatSessionTitle(sessions.find((session) => session.session_id === transcript.session_id))}</h3>
                            <p className="mt-1 text-[11px] text-white/40">{transcript.session_id.slice(0, 12)}</p>
                          </div>
                          <span className={`rounded-full border px-3 py-1 text-[11px] uppercase tracking-[0.25em] ${transcript.role === "assistant" ? "border-cyan-400/30 bg-cyan-400/10 text-cyan-200" : "border-fuchsia-400/30 bg-fuchsia-400/10 text-fuchsia-200"}`}>
                            {transcript.role}
                          </span>
                        </div>
                        <p className="line-clamp-5 whitespace-pre-wrap text-sm leading-7 text-white/65">{transcript.content}</p>
                        <p className="mt-4 text-[11px] uppercase tracking-[0.25em] text-white/30">{formatTimestamp(transcript.created_at)}</p>
                      </article>
                    ))
                  )}
                    </div>
                  </div>
                </div>
              </section>
            ) : null}

            {activeView === "knowledge" ? (
              <section className="min-h-0 space-y-5 overflow-y-auto pr-1">
                <div className="grid gap-5 xl:grid-cols-[0.75fr_1.25fr]">
                  <div className="rounded-[1.75rem] border border-white/10 bg-black/20 p-5">
                    <div className="mb-4 flex items-center justify-between">
                      <div>
                        <p className="text-xs uppercase tracking-[0.3em] text-white/35">Knowledge base management</p>
                        <h2 className="mt-1 text-xl font-semibold text-white">Upload new sources</h2>
                      </div>
                      <FileUp className="h-5 w-5 text-emerald-300" />
                    </div>

                    <label
                      onDragOver={(event) => {
                        event.preventDefault();
                        setIsDraggingFile(true);
                      }}
                      onDragLeave={() => setIsDraggingFile(false)}
                      onDrop={(event) => {
                        event.preventDefault();
                        setIsDraggingFile(false);
                        setUploadFile(event.dataTransfer.files[0] ?? null);
                      }}
                      className={`flex cursor-pointer flex-col items-center justify-center rounded-[1.5rem] border border-dashed px-4 py-10 text-center transition hover:border-cyan-400/35 hover:bg-white/8 ${
                        isDraggingFile ? "border-cyan-400/60 bg-cyan-400/10" : "border-white/15 bg-white/5"
                      }`}
                    >
                      <input
                        type="file"
                        accept=".txt,.md,.pdf"
                        className="hidden"
                        onChange={(event) => setUploadFile(event.target.files?.[0] ?? null)}
                      />
                      <Archive className="mb-3 h-8 w-8 text-cyan-300" />
                      <p className="text-sm font-medium text-white">Drop a PDF or text file here, or click to choose</p>
                      <p className="mt-2 text-xs text-white/45">PDF, TXT or Markdown, up to 10 MB.</p>
                    </label>

                    <div className="mt-4 rounded-2xl border border-white/10 bg-white/5 p-4 text-sm text-white/65">
                      <p className="text-white/85">Selected file</p>
                      <p className="mt-1 truncate">{uploadFile ? uploadFile.name : "No file selected"}</p>
                    </div>

                    <button
                      type="button"
                      disabled={!uploadFile || isUploading}
                      onClick={() => void uploadKnowledgeBaseFile()}
                      className="mt-4 inline-flex w-full items-center justify-center gap-2 rounded-2xl bg-gradient-to-r from-emerald-400 to-cyan-400 px-4 py-3 text-sm font-semibold text-black transition hover:scale-[1.01] disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      <FileUp className="h-4 w-4" />
                      {isUploading ? "Indexing document..." : "Upload document"}
                    </button>
                  </div>

                  <div className="rounded-[1.75rem] border border-white/10 bg-black/20 p-5">
                    <div className="mb-4 flex items-center justify-between">
                      <div>
                        <p className="text-xs uppercase tracking-[0.3em] text-white/35">Knowledge base files</p>
                        <h2 className="mt-1 text-xl font-semibold text-white">Current documents</h2>
                      </div>
                      <Layers3 className="h-5 w-5 text-fuchsia-300" />
                    </div>

                    <div className="space-y-3">
                      {documents.length === 0 ? (
                        <div className="rounded-2xl border border-white/10 bg-white/5 p-5 text-sm text-white/45">
                          No documents loaded yet.
                        </div>
                      ) : (
                        documents.map((document) => (
                          <div key={`${document.id}-${document.original_name}`} className="rounded-2xl border border-white/10 bg-white/5 p-4">
                            <div className="flex items-start justify-between gap-3">
                              <div>
                                <p className="font-medium text-white">{document.original_name}</p>
                                <p className="mt-1 text-xs uppercase tracking-[0.25em] text-white/35">{document.file_type}</p>
                                <p className="mt-2 text-sm text-white/55">{document.source === "default" ? "Default knowledge base file." : "Uploaded file."}</p>
                              </div>
                              {document.can_delete ? (
                                <button
                                  type="button"
                                  onClick={() =>
                                    confirmDelete(`document-${document.id}`, () => deleteKnowledgeBaseDocument(document.id))
                                  }
                                  className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-2 text-xs text-white/65 transition hover:border-rose-400/30 hover:bg-rose-400/10 hover:text-rose-200"
                                >
                                  <Trash2 className="h-3.5 w-3.5" />
                                  {confirmingDelete === `document-${document.id}` ? "Confirm delete" : "Delete"}
                                </button>
                              ) : (
                                <span className="rounded-full border border-cyan-400/20 bg-cyan-400/10 px-3 py-2 text-xs text-cyan-200">Protected</span>
                              )}
                            </div>
                            <p className="mt-3 text-[11px] uppercase tracking-[0.25em] text-white/30">
                              {document.size ? `${Math.max(1, Math.round(document.size / 1024))} KB` : "Size unavailable"}
                            </p>
                          </div>
                        ))
                      )}
                    </div>
                  </div>
                </div>
              </section>
            ) : null}
          </div>
        </main>
      </div>
    </div>
  );
}