"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Sparkles,
  Plus,
  MessageSquare,
  Database,
  LogOut,
  Trash2,
  Menu,
  X,
  Loader2,
} from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import ChatView from "@/components/ChatView";
import KnowledgeBaseView from "@/components/KnowledgeBaseView";
import {
  ChatMessage,
  Conversation,
  DocumentItem,
  User,
  clearToken,
  deleteConversation,
  fetchConversationMessages,
  fetchConversations,
  fetchDocuments,
  fetchMe,
  getToken,
} from "@/lib/api";

export default function HomePage() {
  const router = useRouter();
  const [authLoading, setAuthLoading] = useState(true);
  const [user, setUser] = useState<User | null>(null);
  const [activeTab, setActiveTab] = useState<"chat" | "knowledge">("chat");
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);

  const loadDocuments = useCallback(async () => {
    const res = await fetchDocuments();
    setDocuments(res.documents);
  }, []);

  const loadConversations = useCallback(async () => {
    const res = await fetchConversations();
    setConversations(res.conversations);
  }, []);

  useEffect(() => {
    const token = getToken();
    if (!token) {
      router.replace("/login");
      return;
    }

    (async () => {
      try {
        const me = await fetchMe();
        setUser(me.user);
        await Promise.all([loadDocuments(), loadConversations()]);
      } catch {
        clearToken();
        router.replace("/login");
      } finally {
        setAuthLoading(false);
      }
    })();
  }, [router, loadDocuments, loadConversations]);

  const handleSelectConversation = async (convId: string) => {
    setActiveConversationId(convId);
    setActiveTab("chat");
    setSidebarOpen(false);
    try {
      const res = await fetchConversationMessages(convId);
      setMessages(res.messages);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to load conversation");
    }
  };

  const handleNewChat = () => {
    setActiveConversationId(null);
    setMessages([]);
    setActiveTab("chat");
    setSidebarOpen(false);
  };

  const handleDeleteConversation = async (e: React.MouseEvent, convId: string) => {
    e.stopPropagation();
    try {
      await deleteConversation(convId);
      setConversations((prev) => prev.filter((c) => c.id !== convId));
      if (activeConversationId === convId) {
        setActiveConversationId(null);
        setMessages([]);
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to delete chat");
    }
  };

  const handleConversationUpdate = useCallback((conv: Conversation) => {
    setActiveConversationId(conv.id);
    setConversations((prev) => {
      const exists = prev.some((c) => c.id === conv.id);
      if (exists) {
        return [conv, ...prev.filter((c) => c.id !== conv.id)];
      }
      return [conv, ...prev];
    });
  }, []);

  const handleLogout = () => {
    clearToken();
    router.replace("/login");
  };

  if (authLoading) {
    return (
      <div className="h-screen flex items-center justify-center bg-background">
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="size-4 animate-spin text-primary" />
          Loading workspace…
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-screen bg-background overflow-hidden">
      {/* Mobile overlay */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/40 md:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed md:static inset-y-0 left-0 z-40 w-64 bg-card border-r flex flex-col shrink-0 transition-transform duration-200 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full md:translate-x-0"
        }`}
      >
        <div className="h-14 px-4 border-b flex items-center justify-between shrink-0">
          <div className="flex items-center gap-2">
            <div className="size-7 rounded-lg bg-primary/10 flex items-center justify-center">
              <Sparkles className="size-4 text-primary" />
            </div>
            <span className="font-bold text-sm tracking-tight">RAGChat</span>
          </div>
          <Button
            variant="ghost"
            size="icon"
            className="md:hidden"
            onClick={() => setSidebarOpen(false)}
          >
            <X className="size-4" />
          </Button>
        </div>

        <div className="p-3 space-y-1.5 border-b shrink-0">
          <Button className="w-full justify-start" onClick={handleNewChat}>
            <Plus className="size-4" />
            New Chat
          </Button>
          <Button
            variant={activeTab === "knowledge" ? "secondary" : "ghost"}
            className="w-full justify-between"
            onClick={() => {
              setActiveTab("knowledge");
              setSidebarOpen(false);
            }}
          >
            <span className="flex items-center gap-2">
              <Database className="size-4 text-primary" />
              Knowledge Base
            </span>
            <span className="text-xs text-muted-foreground">
              {documents.filter((d) => d.status === "ready").length}
            </span>
          </Button>
        </div>

        {/* Conversations list */}
        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          <div className="px-2 py-1 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
            Recent Chats
          </div>
          {conversations.length === 0 ? (
            <p className="px-2 py-3 text-xs text-muted-foreground">
              Your conversations will appear here.
            </p>
          ) : (
            conversations.map((conv) => {
              const active = activeTab === "chat" && activeConversationId === conv.id;
              return (
                <button
                  key={conv.id}
                  type="button"
                  onClick={() => handleSelectConversation(conv.id)}
                  className={`group w-full flex items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-left text-xs transition-colors ${
                    active
                      ? "bg-accent text-accent-foreground font-medium"
                      : "text-foreground/80 hover:bg-muted"
                  }`}
                >
                  <span className="flex items-center gap-2 min-w-0">
                    <MessageSquare className="size-3.5 shrink-0 text-muted-foreground" />
                    <span className="truncate">{conv.title}</span>
                  </span>
                  <span
                    role="button"
                    tabIndex={0}
                    onClick={(e) => handleDeleteConversation(e, conv.id)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        handleDeleteConversation(e as unknown as React.MouseEvent, conv.id);
                      }
                    }}
                    className="opacity-0 group-hover:opacity-100 p-1 rounded hover:bg-destructive/10 hover:text-destructive transition-opacity shrink-0"
                    title="Delete chat"
                  >
                    <Trash2 className="size-3" />
                  </span>
                </button>
              );
            })
          )}
        </div>

        {/* User footer */}
        <div className="p-3 border-t flex items-center justify-between gap-2 shrink-0">
          <div className="min-w-0">
            <p className="text-xs font-medium truncate">{user?.name}</p>
            <p className="text-[11px] text-muted-foreground truncate">{user?.email}</p>
          </div>
          <Button
            variant="ghost"
            size="icon"
            onClick={handleLogout}
            title="Sign out"
            className="text-muted-foreground hover:text-destructive shrink-0"
          >
            <LogOut className="size-4" />
          </Button>
        </div>
      </aside>

      {/* Main viewport */}
      <main className="flex-1 flex flex-col min-w-0 h-screen">
        {/* Top bar */}
        <header className="h-14 border-b bg-card/60 px-4 flex items-center justify-between shrink-0">
          <div className="flex items-center gap-3 min-w-0">
            <Button
              variant="ghost"
              size="icon"
              className="md:hidden"
              onClick={() => setSidebarOpen(true)}
            >
              <Menu className="size-4" />
            </Button>
            <h1 className="text-sm font-semibold truncate">
              {activeTab === "knowledge"
                ? "Knowledge Base"
                : conversations.find((c) => c.id === activeConversationId)?.title ||
                  "RAG Assistant"}
            </h1>
          </div>

          <div className="flex items-center gap-1.5">
            <Button
              variant={activeTab === "chat" ? "secondary" : "ghost"}
              size="sm"
              onClick={() => setActiveTab("chat")}
            >
              Chat
            </Button>
            <Button
              variant={activeTab === "knowledge" ? "secondary" : "ghost"}
              size="sm"
              onClick={() => setActiveTab("knowledge")}
            >
              Documents
            </Button>
          </div>
        </header>

        <div className="flex-1 min-h-0">
          {activeTab === "chat" ? (
            <ChatView
              messages={messages}
              setMessages={setMessages}
              activeConversationId={activeConversationId}
              onConversationUpdate={handleConversationUpdate}
              documents={documents}
              onGoToKnowledgeBase={() => setActiveTab("knowledge")}
            />
          ) : (
            <KnowledgeBaseView documents={documents} onRefresh={loadDocuments} />
          )}
        </div>
      </main>
    </div>
  );
}
