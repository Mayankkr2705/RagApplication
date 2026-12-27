"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Loader2, Sparkles, Database, ShieldCheck, FileText } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { getToken, loginUser, registerUser, setToken } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (getToken()) {
      router.replace("/");
    }
  }, [router]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const result =
        mode === "register"
          ? await registerUser(name.trim(), email.trim(), password)
          : await loginUser(email.trim(), password);

      setToken(result.token);
      toast.success(mode === "register" ? "Account created!" : "Welcome back!");
      router.replace("/");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen grid lg:grid-cols-2 bg-background">
      {/* Left branding panel */}
      <div className="hidden lg:flex flex-col justify-between bg-slate-950 text-slate-50 p-12 relative overflow-hidden">
        <div
          className="absolute inset-0 opacity-20 pointer-events-none"
          style={{
            backgroundImage:
              "radial-gradient(circle at 20% 25%, #2a8e9e 0%, transparent 45%), radial-gradient(circle at 80% 80%, #0ea5e9 0%, transparent 40%)",
          }}
        />
        <div className="relative z-10 flex items-center gap-2.5">
          <div className="size-9 rounded-lg bg-teal-500/20 border border-teal-400/30 flex items-center justify-center">
            <Sparkles className="size-5 text-teal-300" />
          </div>
          <span className="text-lg font-bold tracking-tight">RAGChat</span>
        </div>

        <div className="relative z-10 space-y-6 max-w-md">
          <h1 className="text-4xl font-bold leading-tight tracking-tight">
            Chat with your documents, backed by real citations.
          </h1>
          <p className="text-slate-300 text-base leading-relaxed">
            A clean, full-stack Retrieval-Augmented Generation workspace built with
            Python, FastAPI, ChromaDB, Gemini embeddings, and Next.js.
          </p>

          <div className="space-y-3 pt-2">
            <div className="flex items-center gap-3 text-sm text-slate-200">
              <FileText className="size-4 text-teal-300 shrink-0" />
              <span>PDF, TXT, Markdown, CSV, JSON & web URL ingestion</span>
            </div>
            <div className="flex items-center gap-3 text-sm text-slate-200">
              <Database className="size-4 text-teal-300 shrink-0" />
              <span>Recursive chunking & persistent ChromaDB cosine search</span>
            </div>
            <div className="flex items-center gap-3 text-sm text-slate-200">
              <ShieldCheck className="size-4 text-teal-300 shrink-0" />
              <span>JWT auth with strict per-user document isolation</span>
            </div>
          </div>
        </div>

        <p className="relative z-10 text-xs text-slate-400">
          FastAPI · ChromaDB · SQLite · Google Gemini · Next.js
        </p>
      </div>

      {/* Right auth form */}
      <div className="flex items-center justify-center p-6 sm:p-10">
        <div className="w-full max-w-md space-y-6">
          <div className="flex lg:hidden items-center gap-2 justify-center">
            <div className="size-8 rounded-lg bg-primary/10 flex items-center justify-center">
              <Sparkles className="size-4 text-primary" />
            </div>
            <span className="text-lg font-bold tracking-tight">RAGChat</span>
          </div>

          <Card className="border shadow-sm">
            <CardHeader>
              <CardTitle>
                {mode === "login" ? "Sign in to RAGChat" : "Create your account"}
              </CardTitle>
              <CardDescription>
                {mode === "login"
                  ? "Access your uploaded documents and chat history."
                  : "Start uploading documents and asking cited questions."}
              </CardDescription>
            </CardHeader>

            <CardContent>
              <form onSubmit={handleSubmit} className="space-y-4">
                {mode === "register" && (
                  <div className="space-y-1.5">
                    <Label htmlFor="name">Name</Label>
                    <Input
                      id="name"
                      type="text"
                      placeholder="Alex Rivera"
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      required
                    />
                  </div>
                )}

                <div className="space-y-1.5">
                  <Label htmlFor="email">Email</Label>
                  <Input
                    id="email"
                    type="email"
                    placeholder="you@example.com"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    required
                  />
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="password">Password</Label>
                  <Input
                    id="password"
                    type="password"
                    placeholder={mode === "register" ? "At least 6 characters" : "••••••••"}
                    minLength={mode === "register" ? 6 : 1}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    required
                  />
                </div>

                <Button type="submit" className="w-full" disabled={submitting}>
                  {submitting && <Loader2 className="size-4 animate-spin" />}
                  {mode === "login" ? "Sign In" : "Create Account"}
                </Button>
              </form>

              <div className="pt-2 text-center text-sm text-muted-foreground">
                {mode === "login" ? (
                  <>
                    Don&apos;t have an account?{" "}
                    <button
                      type="button"
                      className="font-medium text-primary hover:underline"
                      onClick={() => setMode("register")}
                    >
                      Sign up
                    </button>
                  </>
                ) : (
                  <>
                    Already have an account?{" "}
                    <button
                      type="button"
                      className="font-medium text-primary hover:underline"
                      onClick={() => setMode("login")}
                    >
                      Sign in
                    </button>
                  </>
                )}
              </div>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
