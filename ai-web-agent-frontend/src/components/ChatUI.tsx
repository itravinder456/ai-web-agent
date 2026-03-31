"use client";

import { useState, useRef, useEffect } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkBreaks from "remark-breaks";
import {
  streamAgent,
  getVersion,
  type Source,
  type BuildInfo,
} from "../services/api";

// ─── Types ────────────────────────────────────────────────────────────────────

type Status = "loading" | "streaming" | "done" | "error";

type QAPair = {
  id: number;
  question: string;
  answer: string;
  sources: Source[];
  status: Status;
};

// ─── Constants ────────────────────────────────────────────────────────────────

const EXAMPLES = [
  "What are the latest features in Python 3.13?",
  "How does React Server Components work?",
  "What is AWS IAM and its key features?",
  "Explain how transformer models work in AI",
];

// ─── Helpers ──────────────────────────────────────────────────────────────────

function getDomain(url: string) {
  try {
    return new URL(url).hostname.replace("www.", "");
  } catch {
    return url;
  }
}

// ─── Sub-components ───────────────────────────────────────────────────────────

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);

  return (
    <button
      onClick={async () => {
        await navigator.clipboard.writeText(text);
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
      }}
      title="Copy answer"
      className="flex items-center gap-1.5 text-xs text-slate-400 hover:text-white px-2.5 py-1.5 rounded-lg hover:bg-white/10 transition-all"
    >
      {copied ? (
        <>
          <svg
            className="w-3.5 h-3.5 text-green-400"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={2}
              d="M5 13l4 4L19 7"
            />
          </svg>
          <span className="text-green-400">Copied!</span>
        </>
      ) : (
        <>
          <svg
            className="w-3.5 h-3.5"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={2}
              d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z"
            />
          </svg>
          Copy
        </>
      )}
    </button>
  );
}

function SourceCard({ source, index }: { source: Source; index: number }) {
  return (
    <a
      href={source.url}
      target="_blank"
      rel="noopener noreferrer"
      className="group flex flex-col gap-2 p-3.5 rounded-xl bg-slate-900/70 border border-slate-700/60 hover:border-indigo-500/50 hover:bg-slate-900 transition-all min-w-0 flex-1 basis-40"
    >
      <div className="flex items-center gap-2">
        <span className="w-5 h-5 rounded-full bg-indigo-500/20 text-indigo-400 text-[10px] flex items-center justify-center font-bold flex-shrink-0">
          {index + 1}
        </span>
        <span className="text-xs text-indigo-400 group-hover:text-indigo-300 font-medium truncate">
          {getDomain(source.url)}
        </span>
      </div>
      <p className="text-xs text-slate-300 font-medium line-clamp-2 leading-relaxed">
        {source.title}
      </p>
      <p className="text-xs text-slate-500 line-clamp-2 leading-relaxed">
        {source.snippet}
      </p>
    </a>
  );
}

function BuildBadge({
  label,
  sha,
  buildTime,
}: {
  label: string;
  sha: string;
  buildTime: string;
}) {
  const shortSha = sha === "dev" ? "dev" : sha.slice(0, 7);
  const formattedTime =
    buildTime === "unknown"
      ? "local"
      : new Date(buildTime).toLocaleString(undefined, {
          month: "short",
          day: "numeric",
          hour: "2-digit",
          minute: "2-digit",
        });
  return (
    <span
      title={`${label} deployed: ${buildTime}`}
      className="hidden sm:inline text-xs text-slate-500 bg-slate-800/80 border border-slate-700/50 px-2.5 py-1 rounded-full font-mono"
    >
      <span className="text-slate-600">{label} </span>
      {shortSha} · {formattedTime}
    </span>
  );
}

function LoadingPulse() {
  return (
    <div className="space-y-3 py-1">
      <div className="h-3 rounded-full bg-slate-700/70 animate-pulse w-4/5" />
      <div className="h-3 rounded-full bg-slate-700/70 animate-pulse w-3/5" />
      <div className="h-3 rounded-full bg-slate-700/70 animate-pulse w-2/5" />
    </div>
  );
}

function StatusBadge({ status }: { status: Status }) {
  if (status === "loading") {
    return (
      <div className="flex items-center gap-2 text-xs text-amber-400/90">
        <svg
          className="w-3.5 h-3.5 animate-spin"
          fill="none"
          viewBox="0 0 24 24"
        >
          <circle
            className="opacity-25"
            cx="12"
            cy="12"
            r="10"
            stroke="currentColor"
            strokeWidth="4"
          />
          <path
            className="opacity-75"
            fill="currentColor"
            d="M4 12a8 8 0 018-8v8H4z"
          />
        </svg>
        Researching the web...
      </div>
    );
  }
  if (status === "streaming") {
    return (
      <div className="flex items-center gap-2 text-xs text-indigo-400">
        <span className="flex items-end gap-0.5 h-3">
          {[0, 1, 2].map((i) => (
            <span
              key={i}
              className="w-0.5 rounded-full bg-indigo-400 animate-bounce"
              style={{
                height: `${[8, 12, 8][i]}px`,
                animationDelay: `${i * 0.12}s`,
              }}
            />
          ))}
        </span>
        Writing answer...
      </div>
    );
  }
  return null;
}

// ─── Main Component ───────────────────────────────────────────────────────────

export default function ChatUI() {
  const [question, setQuestion] = useState("");
  const [pairs, setPairs] = useState<QAPair[]>([]);
  const [hasStarted, setHasStarted] = useState(false);
  const [buildInfo, setBuildInfo] = useState<BuildInfo | null>(null);

  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const idRef = useRef(0);

  useEffect(() => {
    getVersion()
      .then(setBuildInfo)
      .catch(() => {});
  }, []);

  const isActive = pairs.some(
    (p) => p.status === "loading" || p.status === "streaming",
  );

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [pairs]);

  const handleAsk = async (q?: string) => {
    const query = (q ?? question).trim();
    if (!query || isActive) return;

    const id = idRef.current++;
    setHasStarted(true);
    setQuestion("");
    inputRef.current?.focus();

    setPairs((prev) => [
      ...prev,
      { id, question: query, answer: "", sources: [], status: "loading" },
    ]);

    try {
      await streamAgent(
        query,
        (token) => {
          const t = token.replace(/\\n/g, "\n");
          setPairs((prev) =>
            prev.map((p) =>
              p.id === id
                ? { ...p, answer: p.answer + t, status: "streaming" }
                : p,
            ),
          );
        },
        (sources) => {
          setPairs((prev) =>
            prev.map((p) =>
              p.id === id ? { ...p, sources, status: "done" } : p,
            ),
          );
        },
      );
    } catch {
      setPairs((prev) =>
        prev.map((p) =>
          p.id === id
            ? {
                ...p,
                answer:
                  "Something went wrong. Please check your connection and try again.",
                status: "error",
              }
            : p,
        ),
      );
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      {/* ── Header ── */}
      <header className="sticky top-0 z-10 border-b border-slate-800/80 bg-slate-950/90 backdrop-blur-md">
        <div className="max-w-3xl mx-auto px-4 h-14 flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-indigo-600 flex items-center justify-center flex-shrink-0 shadow-md shadow-indigo-500/20">
            <svg
              className="w-4 h-4 text-white"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M21 12a9 9 0 01-9 9m9-9a9 9 0 00-9-9m9 9H3m9 9a9 9 0 01-9-9m9 9c1.657 0 3-4.03 3-9s-1.343-9-3-9m0 18c-1.657 0-3-4.03-3-9s1.343-9 3-9"
              />
            </svg>
          </div>
          <span className="font-semibold text-slate-100 tracking-tight">
            AI Web Agent
          </span>
          <div className="ml-auto flex items-center gap-2">
            <span className="hidden sm:inline text-xs text-slate-500 bg-slate-800/80 border border-slate-700/50 px-2.5 py-1 rounded-full">
              Groq · LLaMA
            </span>
            <BuildBadge
              label="UI"
              sha={process.env.NEXT_PUBLIC_BUILD_SHA ?? "dev"}
              buildTime={process.env.NEXT_PUBLIC_BUILD_TIME ?? "unknown"}
            />
            {buildInfo && (
              <BuildBadge
                label="API"
                sha={buildInfo.sha}
                buildTime={buildInfo.build_time}
              />
            )}
            {hasStarted && (
              <button
                onClick={() => {
                  setPairs([]);
                  setHasStarted(false);
                }}
                className="text-xs text-slate-500 hover:text-slate-300 px-2.5 py-1 rounded-full hover:bg-slate-800 transition-all border border-transparent hover:border-slate-700/50"
              >
                Clear
              </button>
            )}
          </div>
        </div>
      </header>

      {/* ── Main ── */}
      <main className="flex-1 max-w-3xl mx-auto w-full px-4">
        {/* Empty state */}
        {!hasStarted && (
          <div className="flex flex-col items-center gap-8 pt-20 pb-8">
            <div className="text-center">
              <div className="w-16 h-16 rounded-2xl bg-indigo-600/10 border border-indigo-500/20 flex items-center justify-center mx-auto mb-5 shadow-xl shadow-indigo-500/5">
                <svg
                  className="w-8 h-8 text-indigo-400"
                  fill="none"
                  stroke="currentColor"
                  viewBox="0 0 24 24"
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={1.5}
                    d="M21 12a9 9 0 01-9 9m9-9a9 9 0 00-9-9m9 9H3m9 9a9 9 0 01-9-9m9 9c1.657 0 3-4.03 3-9s-1.343-9-3-9m0 18c-1.657 0-3-4.03-3-9s1.343-9 3-9"
                  />
                </svg>
              </div>
              <h2 className="text-2xl font-bold text-slate-100 mb-2">
                What do you want to know?
              </h2>
              <p className="text-slate-400 text-sm">
                Search the web with AI — get instant, sourced answers
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 w-full">
              {EXAMPLES.map((ex) => (
                <button
                  key={ex}
                  onClick={() => handleAsk(ex)}
                  className="text-left p-4 rounded-xl bg-slate-800/50 border border-slate-700/50 hover:border-indigo-500/50 hover:bg-slate-800 transition-all text-sm text-slate-300 hover:text-slate-100 group"
                >
                  <span className="text-indigo-500 mr-2 group-hover:text-indigo-400">
                    ✦
                  </span>
                  {ex}
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Q&A pairs */}
        <div className="py-6 flex flex-col gap-8">
          {pairs.map((pair) => (
            <div key={pair.id} className="flex flex-col gap-3">
              {/* Question bubble */}
              <div className="flex justify-end">
                <div className="bg-indigo-600/15 border border-indigo-500/25 rounded-2xl rounded-tr-sm px-4 py-3 max-w-[85%]">
                  <p className="text-sm text-slate-200 leading-relaxed">
                    {pair.question}
                  </p>
                </div>
              </div>

              {/* Answer card */}
              <div className="bg-slate-800/40 border border-slate-700/50 rounded-2xl rounded-tl-sm">
                {/* Card header */}
                <div className="flex items-center justify-between px-5 py-3 border-b border-slate-700/40">
                  <div className="flex items-center gap-2.5 flex-wrap">
                    <div className="w-6 h-6 rounded-md bg-indigo-600 flex items-center justify-center flex-shrink-0 shadow-sm shadow-indigo-500/30">
                      <svg
                        className="w-3.5 h-3.5 text-white"
                        fill="none"
                        stroke="currentColor"
                        viewBox="0 0 24 24"
                      >
                        <path
                          strokeLinecap="round"
                          strokeLinejoin="round"
                          strokeWidth={2}
                          d="M13 10V3L4 14h7v7l9-11h-7z"
                        />
                      </svg>
                    </div>
                    <span className="text-xs font-semibold text-slate-400 uppercase tracking-wider">
                      Answer
                    </span>
                    <StatusBadge status={pair.status} />
                  </div>
                  {pair.status === "done" && <CopyButton text={pair.answer} />}
                </div>

                {/* Card body */}
                <div className="px-5 py-4">
                  {pair.status === "loading" && <LoadingPulse />}

                  {pair.status === "error" && (
                    <div className="flex items-center gap-2.5 text-sm text-red-400 bg-red-500/10 border border-red-500/20 rounded-xl px-4 py-3">
                      <svg
                        className="w-4 h-4 flex-shrink-0"
                        fill="none"
                        stroke="currentColor"
                        viewBox="0 0 24 24"
                      >
                        <path
                          strokeLinecap="round"
                          strokeLinejoin="round"
                          strokeWidth={2}
                          d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"
                        />
                      </svg>
                      {pair.answer}
                    </div>
                  )}

                  {pair.answer &&
                    pair.status !== "error" &&
                    (pair.status === "streaming" ? (
                      <pre className="whitespace-pre-wrap font-sans text-sm text-slate-300 leading-7">
                        {pair.answer}
                        <span className="animate-pulse text-indigo-400">▌</span>
                      </pre>
                    ) : (
                      <div
                        className="prose prose-invert prose-sm max-w-none
                        prose-headings:text-slate-100 prose-headings:font-semibold
                        prose-p:text-slate-300 prose-p:leading-7
                        prose-strong:text-slate-100 prose-strong:font-semibold
                        prose-em:text-slate-300
                        prose-li:text-slate-300 prose-li:leading-7
                        prose-code:text-indigo-300 prose-code:bg-slate-900/80 prose-code:px-1.5 prose-code:py-0.5 prose-code:rounded prose-code:font-mono prose-code:text-xs prose-code:before:content-none prose-code:after:content-none
                        prose-pre:bg-slate-900 prose-pre:border prose-pre:border-slate-700/60 prose-pre:rounded-xl
                        prose-blockquote:border-indigo-500/50 prose-blockquote:text-slate-400
                        prose-a:text-indigo-400 prose-a:no-underline hover:prose-a:underline
                        prose-hr:border-slate-700
                        prose-thead:text-slate-300 prose-th:border-slate-700 prose-td:border-slate-700"
                      >
                        <ReactMarkdown
                          remarkPlugins={[remarkGfm, remarkBreaks]}
                        >
                          {pair.answer}
                        </ReactMarkdown>
                      </div>
                    ))}
                </div>

                {/* Sources */}
                {pair.status === "done" && pair.sources.length > 0 && (
                  <div className="px-5 pb-5">
                    <div className="border-t border-slate-700/40 pt-4">
                      <p className="text-[10px] font-semibold uppercase tracking-widest text-slate-500 mb-3">
                        Sources
                      </p>
                      <div className="flex flex-wrap gap-2">
                        {pair.sources.map((s, i) => (
                          <SourceCard key={i} source={s} index={i} />
                        ))}
                      </div>
                    </div>
                  </div>
                )}
              </div>
            </div>
          ))}

          <div ref={bottomRef} />
        </div>
      </main>

      {/* ── Sticky input bar ── */}
      <div className="sticky bottom-0 z-10 border-t border-slate-800/80 bg-slate-950/90 backdrop-blur-md">
        <div className="max-w-3xl mx-auto px-4 py-4">
          <div
            className={`flex items-center gap-3 bg-slate-800/80 border rounded-2xl px-4 py-3 transition-all ${
              isActive
                ? "border-slate-700/40 opacity-60"
                : "border-slate-700 focus-within:border-indigo-500/60 focus-within:bg-slate-800"
            }`}
          >
            <svg
              className="w-4 h-4 text-slate-500 flex-shrink-0"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"
              />
            </svg>
            <input
              ref={inputRef}
              type="text"
              className="flex-1 bg-transparent outline-none text-sm text-slate-100 placeholder-slate-500 disabled:cursor-not-allowed"
              placeholder={isActive ? "Please wait..." : "Ask anything..."}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") handleAsk();
              }}
              disabled={isActive}
              maxLength={500}
            />
            {question.length > 400 && (
              <span className="text-xs text-slate-500 flex-shrink-0">
                {500 - question.length}
              </span>
            )}
            <button
              onClick={() => handleAsk()}
              disabled={!question.trim() || isActive}
              className="w-8 h-8 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-30 disabled:cursor-not-allowed flex items-center justify-center transition-all flex-shrink-0 shadow-sm"
            >
              <svg
                className="w-4 h-4 text-white"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M5 12h14M12 5l7 7-7 7"
                />
              </svg>
            </button>
          </div>
          <p className="text-[11px] text-slate-600 text-center mt-2">
            Press <kbd className="font-mono text-slate-500">Enter</kbd> to send
            · AI can make mistakes — verify important info
          </p>
        </div>
      </div>
    </div>
  );
}
