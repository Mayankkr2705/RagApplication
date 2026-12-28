"use client";

import React, { useRef, useState } from "react";
import {
  UploadCloud,
  FileText,
  Globe,
  Trash2,
  Loader2,
  CheckCircle2,
  AlertCircle,
  Layers,
  X,
  Plus,
} from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  DocumentChunk,
  DocumentItem,
  deleteDocument,
  fetchDocumentChunks,
  ingestUrl,
  uploadFiles,
} from "@/lib/api";

interface KnowledgeBaseViewProps {
  documents: DocumentItem[];
  onRefresh: () => Promise<void>;
}

export default function KnowledgeBaseView({
  documents,
  onRefresh,
}: KnowledgeBaseViewProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [urlInput, setUrlInput] = useState("");
  const [ingestingUrl, setIngestingUrl] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const [inspectDoc, setInspectDoc] = useState<DocumentItem | null>(null);
  const [chunks, setChunks] = useState<DocumentChunk[]>([]);
  const [loadingChunks, setLoadingChunks] = useState(false);

  const totalChunks = documents.reduce((acc, doc) => acc + (doc.chunk_count || 0), 0);
  const readyCount = documents.filter((d) => d.status === "ready").length;

  const handleFiles = async (fileList: FileList | File[]) => {
    const files = Array.from(fileList);
    if (files.length === 0) return;

    setUploading(true);
    try {
      const result = await uploadFiles(files);
      if (result.documents.length > 0) {
        toast.success(
          `Indexed ${result.documents.length} ${
            result.documents.length === 1 ? "document" : "documents"
          } into ChromaDB`
        );
      }
      if (result.errors?.length) {
        for (const err of result.errors) {
          toast.error(`${err.name}: ${err.error}`);
        }
      }
      await onRefresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  const handleUrlSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const url = urlInput.trim();
    if (!url) return;

    setIngestingUrl(true);
    try {
      await ingestUrl(url);
      setUrlInput("");
      toast.success("Web page scraped, chunked, and indexed!");
      await onRefresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to ingest URL");
    } finally {
      setIngestingUrl(false);
    }
  };

  const handleDelete = async (doc: DocumentItem) => {
    setDeletingId(doc.id);
    try {
      await deleteDocument(doc.id);
      if (inspectDoc?.id === doc.id) {
        setInspectDoc(null);
        setChunks([]);
      }
      toast.success(`Removed "${doc.name}"`);
      await onRefresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Delete failed");
    } finally {
      setDeletingId(null);
    }
  };

  const openInspector = async (doc: DocumentItem) => {
    setInspectDoc(doc);
    setLoadingChunks(true);
    setChunks([]);
    try {
      const result = await fetchDocumentChunks(doc.id);
      setChunks(result.chunks);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to load chunks");
    } finally {
      setLoadingChunks(false);
    }
  };

  return (
    <div className="h-full overflow-y-auto px-4 sm:px-6 py-6">
      <div className="max-w-4xl mx-auto space-y-6">
        {/* Header stats */}
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2 className="text-2xl font-bold tracking-tight">Knowledge Base</h2>
            <p className="text-sm text-muted-foreground">
              Upload documents or ingest URLs. Files are parsed, recursively chunked, embedded with
              Gemini, and stored in ChromaDB.
            </p>
          </div>
          <div className="flex gap-3 text-xs">
            <div className="rounded-lg border bg-card px-3 py-2">
              <div className="text-muted-foreground">Indexed Docs</div>
              <div className="text-lg font-bold">{readyCount}</div>
            </div>
            <div className="rounded-lg border bg-card px-3 py-2">
              <div className="text-muted-foreground">Total Chunks</div>
              <div className="text-lg font-bold">{totalChunks}</div>
            </div>
          </div>
        </div>

        {/* Upload + URL ingest */}
        <div className="grid md:grid-cols-2 gap-4">
          <Card
            className={`transition-colors ${
              dragActive ? "border-primary bg-accent/40" : ""
            }`}
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragActive(false);
              if (e.dataTransfer.files) handleFiles(e.dataTransfer.files);
            }}
          >
            <CardHeader>
              <CardTitle className="text-base">Upload Files</CardTitle>
              <CardDescription>PDF, TXT, Markdown, CSV, or JSON (max 15 MB)</CardDescription>
            </CardHeader>
            <CardContent>
              <input
                ref={fileInputRef}
                type="file"
                multiple
                accept=".pdf,.txt,.md,.csv,.json"
                className="hidden"
                onChange={(e) => e.target.files && handleFiles(e.target.files)}
              />
              <button
                type="button"
                disabled={uploading}
                onClick={() => fileInputRef.current?.click()}
                className="w-full rounded-xl border-2 border-dashed border-border hover:border-primary/50 hover:bg-accent/30 transition-colors p-6 flex flex-col items-center gap-2 text-center disabled:opacity-60"
              >
                {uploading ? (
                  <>
                    <Loader2 className="size-7 animate-spin text-primary" />
                    <span className="text-sm font-medium">Chunking & embedding…</span>
                  </>
                ) : (
                  <>
                    <UploadCloud className="size-7 text-primary" />
                    <span className="text-sm font-medium">
                      Click to choose files or drag & drop
                    </span>
                    <span className="text-xs text-muted-foreground">
                      Multi-file upload supported
                    </span>
                  </>
                )}
              </button>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Ingest Web URL</CardTitle>
              <CardDescription>
                Fetch text from any public web page and index its content
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleUrlSubmit} className="space-y-3">
                <Input
                  type="url"
                  placeholder="https://docs.python.org/3/tutorial/"
                  value={urlInput}
                  onChange={(e) => setUrlInput(e.target.value)}
                  disabled={ingestingUrl}
                  required
                />
                <Button type="submit" className="w-full" disabled={ingestingUrl}>
                  {ingestingUrl ? (
                    <>
                      <Loader2 className="size-4 animate-spin" />
                      Scraping & embedding…
                    </>
                  ) : (
                    <>
                      <Plus className="size-4" />
                      Add URL to Knowledge Base
                    </>
                  )}
                </Button>
              </form>
            </CardContent>
          </Card>
        </div>

        {/* Document List */}
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Indexed Documents ({documents.length})</CardTitle>
          </CardHeader>
          <CardContent>
            {documents.length === 0 ? (
              <div className="py-10 text-center text-sm text-muted-foreground">
                No documents yet. Upload a PDF, text file, or URL above to get started.
              </div>
            ) : (
              <div className="divide-y">
                {documents.map((doc) => (
                  <div
                    key={doc.id}
                    className="py-3 flex flex-wrap items-center justify-between gap-3"
                  >
                    <div className="flex items-center gap-3 min-w-0 flex-1">
                      <div className="size-9 rounded-lg bg-muted flex items-center justify-center shrink-0">
                        {doc.source_type === "url" ? (
                          <Globe className="size-4 text-primary" />
                        ) : (
                          <FileText className="size-4 text-primary" />
                        )}
                      </div>
                      <div className="min-w-0">
                        <p className="text-sm font-medium truncate">{doc.name}</p>
                        <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                          <span className="uppercase">{doc.source_type}</span>
                          <span>·</span>
                          <span>{doc.chunk_count} chunks</span>
                          {doc.status === "ready" && (
                            <span className="inline-flex items-center gap-1 text-emerald-600 font-medium">
                              <CheckCircle2 className="size-3" /> Ready
                            </span>
                          )}
                          {doc.status === "processing" && (
                            <span className="inline-flex items-center gap-1 text-amber-600 font-medium">
                              <Loader2 className="size-3 animate-spin" /> Processing
                            </span>
                          )}
                          {doc.status === "error" && (
                            <span className="inline-flex items-center gap-1 text-destructive font-medium">
                              <AlertCircle className="size-3" /> Error
                            </span>
                          )}
                        </div>
                        {doc.error_message && (
                          <p className="text-xs text-destructive mt-0.5 truncate max-w-md">
                            {doc.error_message}
                          </p>
                        )}
                      </div>
                    </div>

                    <div className="flex items-center gap-2 shrink-0">
                      {doc.status === "ready" && (
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => openInspector(doc)}
                        >
                          <Layers className="size-3.5" />
                          Chunks
                        </Button>
                      )}
                      <Button
                        variant="ghost"
                        size="icon"
                        disabled={deletingId === doc.id}
                        onClick={() => handleDelete(doc)}
                        title="Delete document"
                        className="text-muted-foreground hover:text-destructive"
                      >
                        {deletingId === doc.id ? (
                          <Loader2 className="size-4 animate-spin" />
                        ) : (
                          <Trash2 className="size-4" />
                        )}
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        {/* Chunk Inspector Modal */}
        {inspectDoc && (
          <div className="fixed inset-0 z-50 bg-black/50 backdrop-blur-xs flex items-center justify-center p-4">
            <div className="bg-card border rounded-2xl shadow-xl w-full max-w-2xl max-h-[85vh] flex flex-col overflow-hidden">
              <div className="px-5 py-4 border-b flex items-center justify-between gap-3">
                <div className="min-w-0">
                  <h3 className="font-semibold text-sm truncate">
                    Chunks in ChromaDB: {inspectDoc.name}
                  </h3>
                  <p className="text-xs text-muted-foreground">
                    {chunks.length} stored text chunks
                  </p>
                </div>
                <Button
                  variant="ghost"
                  size="icon"
                  onClick={() => {
                    setInspectDoc(null);
                    setChunks([]);
                  }}
                >
                  <X className="size-4" />
                </Button>
              </div>
              <div className="flex-1 overflow-y-auto p-5 space-y-3">
                {loadingChunks ? (
                  <div className="py-12 flex items-center justify-center gap-2 text-sm text-muted-foreground">
                    <Loader2 className="size-4 animate-spin" /> Loading chunks…
                  </div>
                ) : chunks.length === 0 ? (
                  <div className="py-12 text-center text-sm text-muted-foreground">
                    No chunks found for this document.
                  </div>
                ) : (
                  chunks.map((chunk) => (
                    <div
                      key={chunk.chunk_index}
                      className="rounded-lg border bg-muted/30 p-3 space-y-1.5"
                    >
                      <div className="flex items-center justify-between text-[11px] text-muted-foreground font-medium">
                        <span>Chunk #{chunk.chunk_index + 1}</span>
                        <div className="flex items-center gap-2">
                          {chunk.page && <span>Page {chunk.page}</span>}
                          <span>{chunk.content.length} chars</span>
                        </div>
                      </div>
                      <p className="text-xs leading-relaxed whitespace-pre-wrap text-foreground/90">
                        {chunk.content}
                      </p>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
