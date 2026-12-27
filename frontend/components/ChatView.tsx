"use client";

import React, { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import {
  Send,
  Loader2,
  FileText,
  Globe,
  ChevronDown,
  ChevronUp,
  Sparkles,
  BookOpen,
  SlidersHorizontal,
} from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  ChatMessage,
  Conversation,
  DocumentItem,
  SourceCitation,
  streamRagChat,
} from "@/lib/api";

interface ChatViewProps {
  messages: ChatMessage[];
  setMessages: React.Dispatch<React.SetStateAction<ChatMessage[]>>;
  activeConversationId: string | null;
  onConversationUpdate: (conv: Conversation) => void;
  documents: DocumentItem[];
  onGoToKnowledgeBase: () => void;
}

function CitationPanel({ sources }: { sources: SourceCitation[] }) {
  const [open, setOpen] = useState(false);
  if (!sources || sources.length === 0) return null;

  return (
    <div className="mt-3 pt-2.5 border-t border-border/70">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground hover:text-foreground transition-colors"
      >
        <BookOpen className="size-3.5 text-primary" />
        <span>
          {sources.length} source {sources.length === 1 ? "excerpt" : "excerpts"} retrieved
        </span>
        {open ? <ChevronUp className="size-3.5" /> : <ChevronDown className="size-3.5" />}
      </button>

      {open && (
        <div className="mt-2 space-y-2">
          {sources.map((src, idx) => (
            <div
              key={`${src.doc_id}-${src.chunk_index}-${idx}`}
              className="rounded-lg border bg-muted/40 p-2.5 text-xs"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
                <div className="flex items-center gap-1.5 font-medium text-foreground min-w-0">
                  <span className="inline-flex items-center justify-center size-4 rounded bg-primary/15 text-primary text-[10px] font-bold shrink-0">
                    {idx + 1}
                  </span>
                  {src.source_type === "url" ? (
                    <Globe className="size-3.5 text-muted-foreground shrink-0" />
                  ) : (
                    <FileText className="size-3.5 text-muted-foreground shrink-0" />
                  )}
                  <span className="truncate">{src.doc_name}</span>
                  {src.page && (
                    <span className="text-muted-foreground shrink-0">p. {src.page}</span>
                  )}
                </div>
                <span className="rounded-full bg-primary/10 text-primary px-2 py-0.5 text-[10px] font-semibold shrink-0">
                  {Math.round(src.score * 100)}% match
                </span>
              </div>
              <p className="text-muted-foreground leading-relaxed line-clamp-4">
                {src.content}
              </p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default function ChatView({
  messages,
  setMessages,
  activeConversationId,
  onConversationUpdate,
  documents,
  onGoToKnowledgeBase,
}: ChatViewProps) {
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);
  const [topK, setTopK] = useState(5);
  const [showFilters, setShowFilters] = useState(false);
  const endRef = useRef<HTMLDivElement | null>(null);

  const readyDocs = documents.filter((d) => d.status === "ready");

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  // Drop deleted documents from active filter
  useEffect(() => {
    const validIds = new Set(readyDocs.map((d) => d.id));
    setSelectedDocIds((prev) => prev.filter((id) => validIds.has(id)));
  }, [documents]); // eslint-disable-line react-hooks/exhaustive-deps

  const toggleDocFilter = (docId: string) => {
    setSelectedDocIds((prev) =>
      prev.includes(docId) ? prev.filter((id) => id !== docId) : [...prev, docId]
    );
  };

  const handleSend = async (promptOverride?: string) => {
    const text = (promptOverride ?? input).trim();
    if (!text || sending) return;

    setInput("");
    setSending(true);

    const userMsg: ChatMessage = {
      id: `user-${Date.now()}`,
      role: "user",
      content: text,
      sources: [],
    };
    const assistantTempId = `assistant-${Date.now()}`;
    const assistantMsg: ChatMessage = {
      id: assistantTempId,
      role: "assistant",
      content: "",
      sources: [],
    };

    setMessages((prev) => [...prev, userMsg, assistantMsg]);

    try {
      await streamRagChat(
        {
          message: text,
          conversation_id: activeConversationId,
          doc_ids: selectedDocIds.length > 0 ? selectedDocIds : null,
          top_k: topK,
        },
        {
          onConversation: (conv) => {
            onConversationUpdate(conv);
          },
          onSources: (sources) => {
            setMessages((prev) =>
              prev.map((m) => (m.id === assistantTempId ? { ...m, sources } : m))
            );
          },
          onChunk: (delta) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantTempId ? { ...m, content: m.content + delta } : m
              )
            );
          },
          onDone: ({ message_id, conversation }) => {
            onConversationUpdate(conversation);
            setMessages((prev) =>
              prev.map((m) => (m.id === assistantTempId ? { ...m, id: message_id } : m))
            );
          },
          onError: (error) => {
            toast.error(error);
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantTempId
                  ? {
                      ...m,
                      content: m.content || `Error: ${error}`,
                    }
                  : m
              )
            );
          },
        }
      );
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to send message.";
      toast.error(msg);
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantTempId ? { ...m, content: `Error: ${msg}` } : m
        )
      );
    } finally {
      setSending(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const starterPrompts = [
    "Summarize the main points from my uploaded documents.",
    "What key facts, metrics, or deadlines are mentioned?",
    "Explain the core architecture or concepts in simple terms.",
  ];

  return (
    <div className="flex flex-col h-full min-h-0">
      {/* Messages area */}
      <div className="flex-1 overflow-y-auto px-4 sm:px-6 py-6">
        <div className="max-w-3xl mx-auto space-y-5">
          {messages.length === 0 ? (
            <div className="flex flex-col items-center justify-center text-center pt-12 pb-6 space-y-5">
              <div className="size-12 rounded-2xl bg-primary/10 flex items-center justify-center">
                <Sparkles className="size-6 text-primary" />
              </div>
              <div className="space-y-2 max-w-md">
                <h2 className="text-2xl font-bold tracking-tight">Ask your knowledge base</h2>
                <p className="text-sm text-muted-foreground leading-relaxed">
                  {readyDocs.length > 0
                    ? `Searching across ${readyDocs.length} indexed ${
                        readyDocs.length === 1 ? "document" : "documents"
                      } in ChromaDB with source citations.`
                    : "Upload a PDF, text file, or web URL first so answers can be grounded in your documents."}
                </p>
              </div>

              {readyDocs.length === 0 ? (
                <Button onClick={onGoToKnowledgeBase}>Upload your first document</Button>
              ) : (
                <div className="grid sm:grid-cols-3 gap-2.5 w-full pt-2">
                  {starterPrompts.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => handleSend(prompt)}
                      className="rounded-xl border bg-card p-3.5 text-left text-xs text-muted-foreground hover:text-foreground hover:border-primary/40 hover:bg-accent/40 transition-colors"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              )}
            </div>
          ) : (
            messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
              >
                <div
                  className={
                    msg.role === "user"
                      ? "max-w-[85%] rounded-2xl rounded-br-sm bg-primary text-primary-foreground px-4 py-2.5 text-sm leading-relaxed shadow-xs whitespace-pre-wrap"
                      : "w-full max-w-[92%] rounded-2xl rounded-bl-sm border bg-card px-4 py-3 text-sm leading-relaxed shadow-xs"
                  }
                >
                  {msg.role === "assistant" ? (
                    <>
                      {msg.content ? (
                        <div className="prose-chat">
                          <ReactMarkdown>{msg.content}</ReactMarkdown>
                        </div>
                      ) : (
                        <div className="flex items-center gap-2 text-muted-foreground text-xs py-1">
                          <Loader2 className="size-3.5 animate-spin" />
                          <span>Retrieving context and generating answer…</span>
                        </div>
                      )}
                      <CitationPanel sources={msg.sources} />
                    </>
                  ) : (
                    msg.content
                  )}
                </div>
              </div>
            ))
          )}
          <div ref={endRef} />
        </div>
      </div>

      {/* Composer */}
      <div className="border-t bg-card/80 backdrop-blur-sm px-4 sm:px-6 py-3 shrink-0">
        <div className="max-w-3xl mx-auto space-y-2.5">
          {showFilters && (
            <div className="rounded-xl border bg-background p-3 space-y-3 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-medium text-foreground">Retrieval settings</span>
                <label className="flex items-center gap-2 text-muted-foreground">
                  <span>Top-K chunks:</span>
                  <select
                    value={topK}
                    onChange={(e) => setTopK(Number(e.target.value))}
                    className="rounded border bg-background px-2 py-0.5 text-foreground"
                  >
                    {[3, 5, 8, 10].map((k) => (
                      <option key={k} value={k}>
                        {k}
                      </option>
                    ))}
                  </select>
                </label>
              </div>

              {readyDocs.length > 0 && (
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between text-muted-foreground">
                    <span>Scope search to specific documents (optional):</span>
                    {selectedDocIds.length > 0 && (
                      <button
                        type="button"
                        onClick={() => setSelectedDocIds([])}
                        className="text-primary hover:underline"
                      >
                        Clear filter
                      </button>
                    )}
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {readyDocs.map((doc) => {
                      const active = selectedDocIds.includes(doc.id);
                      return (
                        <button
                          key={doc.id}
                          type="button"
                          onClick={() => toggleDocFilter(doc.id)}
                          className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 transition-colors max-w-[200px] ${
                            active
                              ? "border-primary bg-primary/10 text-primary font-medium"
                              : "border-border text-muted-foreground hover:text-foreground"
                          }`}
                        >
                          <span className="truncate">{doc.name}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          )}

          <div className="flex items-end gap-2 rounded-xl border bg-background p-2 shadow-xs focus-within:ring-2 focus-within:ring-ring/30">
            <Button
              type="button"
              variant="ghost"
              size="icon"
              onClick={() => setShowFilters((v) => !v)}
              title="Retrieval filters"
              className={
                selectedDocIds.length > 0 || showFilters ? "text-primary bg-accent" : ""
              }
            >
              <SlidersHorizontal className="size-4" />
            </Button>

            <textarea
              rows={1}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder={
                readyDocs.length > 0
                  ? "Ask a question about your documents… (Enter to send)"
                  : "Upload a document in Knowledge Base, or type a question…"
              }
              className="flex-1 resize-none bg-transparent py-2 text-sm outline-none max-h-36 placeholder:text-muted-foreground"
              disabled={sending}
            />

            <Button
              type="button"
              size="icon"
              onClick={() => handleSend()}
              disabled={sending || !input.trim()}
            >
              {sending ? <Loader2 className="size-4 animate-spin" /> : <Send className="size-4" />}
            </Button>
          </div>

          <div className="flex items-center justify-between text-[11px] text-muted-foreground px-1">
            <span>
              {selectedDocIds.length > 0
                ? `Filtering ${selectedDocIds.length} selected ${
                    selectedDocIds.length === 1 ? "doc" : "docs"
                  }`
                : `Searching all ${readyDocs.length} ready ${
                    readyDocs.length === 1 ? "doc" : "docs"
                  }`}{" "}
              · top-{topK} cosine similarity
            </span>
            <span className="hidden sm:inline">Powered by ChromaDB & Gemini</span>
          </div>
        </div>
      </div>
    </div>
  );
}
