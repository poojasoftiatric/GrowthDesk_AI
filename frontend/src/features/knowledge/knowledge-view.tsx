"use client";

import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { BookOpen, Search, Upload } from "lucide-react";

import { DataOriginBadge } from "@/components/common/data-origin-badge";
import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { IntegrationPill } from "@/components/common/integration-pill";
import { PageHeader } from "@/components/common/page-header";
import { StatusBadge } from "@/components/common/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { ApiError, knowledgeApi, systemApi } from "@/lib/api/client";
import { formatBytes, formatDateTime, humanizeEnum } from "@/lib/utils/format";
import { useAuth } from "@/providers/auth-provider";
import type { KnowledgeCategory, KnowledgeDocStatus } from "@/types/api";

export function KnowledgeView() {
  const { activeWorkspace } = useAuth();
  const workspaceId = activeWorkspace?.id ?? "";
  const [filename, setFilename] = React.useState("");
  const [statusFilter, setStatusFilter] = React.useState("all");
  const [categoryFilter, setCategoryFilter] = React.useState("all");
  const [uploadInfoOpen, setUploadInfoOpen] = React.useState(false);

  const docsQuery = useQuery({
    queryKey: ["knowledge-docs", workspaceId, filename, statusFilter, categoryFilter],
    queryFn: ({ signal }) =>
      knowledgeApi.listDocuments(
        workspaceId,
        {
          filename: filename.trim() || undefined,
          status: statusFilter === "all" ? undefined : (statusFilter as KnowledgeDocStatus),
          category: categoryFilter === "all" ? undefined : (categoryFilter as KnowledgeCategory),
          page: 1,
          page_size: 20,
        },
        signal,
      ),
    enabled: Boolean(workspaceId),
  });

  const capabilitiesQuery = useQuery({
    queryKey: ["system-capabilities"],
    queryFn: ({ signal }) => systemApi.getCapabilities(false, signal),
    staleTime: 60_000,
  });

  const items = docsQuery.data?.items ?? [];
  const s3Status = capabilitiesQuery.data?.integrations.aws_s3;
  const pineconeStatus = capabilitiesQuery.data?.integrations.pinecone;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Knowledge Hub"
        description="Workspace-isolated brand guidelines, SOPs, and product documents indexed for RAG retrieval."
        actions={
          <Button type="button" size="sm" onClick={() => setUploadInfoOpen(true)}>
            <Upload className="h-4 w-4" aria-hidden="true" />
            Upload Document
          </Button>
        }
      />

      {/* Pipeline Readiness Banner */}
      <div className="flex flex-wrap items-center gap-2 rounded-lg border border-border bg-card px-4 py-3 text-xs text-slate-600">
        <span className="font-medium text-slate-800">Ingestion & RAG Pipeline:</span>
        {s3Status ? <IntegrationPill name={s3Status.name} state={s3Status.status} /> : null}
        {pineconeStatus ? (
          <IntegrationPill name={pineconeStatus.name} state={pineconeStatus.status} />
        ) : null}
        <span className="text-slate-500">
          Supported formats: PDF, DOCX, TXT (S3 pre-signed upload + PyMuPDF/python-docx + Pinecone)
        </span>
      </div>

      <Card>
        <CardContent className="pt-5">
          <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center">
            <div className="relative flex-1">
              <Search
                className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400"
                aria-hidden="true"
              />
              <Input
                value={filename}
                onChange={(e) => setFilename(e.target.value)}
                placeholder="Filter by filename..."
                aria-label="Filter knowledge documents by filename"
                className="pl-9"
              />
            </div>

            <div className="flex flex-wrap gap-2">
              <Select value={statusFilter} onValueChange={setStatusFilter}>
                <SelectTrigger className="w-44" aria-label="Filter indexing status">
                  <SelectValue placeholder="All statuses" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All statuses</SelectItem>
                  <SelectItem value="pending_upload">Pending Upload</SelectItem>
                  <SelectItem value="ready_for_indexing">Ready For Indexing</SelectItem>
                  <SelectItem value="indexing">Indexing</SelectItem>
                  <SelectItem value="indexed">Indexed</SelectItem>
                  <SelectItem value="failed">Failed</SelectItem>
                </SelectContent>
              </Select>

              <Select value={categoryFilter} onValueChange={setCategoryFilter}>
                <SelectTrigger className="w-44" aria-label="Filter document category">
                  <SelectValue placeholder="All categories" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All categories</SelectItem>
                  <SelectItem value="brand_guidelines">Brand Guidelines</SelectItem>
                  <SelectItem value="product_docs">Product Docs</SelectItem>
                  <SelectItem value="campaign_brief">Campaign Brief</SelectItem>
                  <SelectItem value="competitor_intel">Competitor Intel</SelectItem>
                  <SelectItem value="audience_persona">Audience Persona</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>

          {docsQuery.isError ? (
            <ErrorState
              message={
                docsQuery.error instanceof ApiError
                  ? docsQuery.error.message
                  : "Failed to load knowledge documents."
              }
              onRetry={() => void docsQuery.refetch()}
            />
          ) : docsQuery.isLoading ? (
            <div className="space-y-2.5">
              {Array.from({ length: 4 }).map((_, idx) => (
                <Skeleton key={idx} className="h-12 w-full" />
              ))}
            </div>
          ) : items.length === 0 ? (
            <EmptyState
              icon={BookOpen}
              title="No knowledge documents yet"
              description="Documents uploaded and indexed into this workspace namespace appear here."
            />
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Document</TableHead>
                  <TableHead>Category</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="text-right">Chunks</TableHead>
                  <TableHead className="text-right">Size</TableHead>
                  <TableHead className="text-right">Updated</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {items.map((doc) => (
                  <TableRow key={doc.id}>
                    <TableCell>
                      <div className="space-y-0.5">
                        <p className="font-medium text-slate-900">{doc.title}</p>
                        <div className="flex items-center gap-1.5 text-xs text-slate-500">
                          <span>{doc.original_filename || `${doc.source_type.toUpperCase()} document`}</span>
                          <DataOriginBadge origin={doc.data_origin} />
                        </div>
                        {doc.error_message ? (
                          <p className="text-xs text-red-600">{doc.error_message}</p>
                        ) : null}
                      </div>
                    </TableCell>
                    <TableCell>{humanizeEnum(doc.category)}</TableCell>
                    <TableCell>
                      <StatusBadge status={doc.status} />
                    </TableCell>
                    <TableCell className="text-right">{doc.chunk_count}</TableCell>
                    <TableCell className="text-right">{formatBytes(doc.file_size_bytes)}</TableCell>
                    <TableCell className="text-right text-xs text-slate-500">
                      {formatDateTime(doc.updated_at)}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <Dialog open={uploadInfoOpen} onOpenChange={setUploadInfoOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Knowledge Document Upload Entry Point</DialogTitle>
            <DialogDescription>
              Interactive S3 pre-signed upload, extraction confirmation, Pinecone indexing trigger, and semantic search UI will be integrated in Milestone 6.
            </DialogDescription>
          </DialogHeader>
          <div className="rounded-md border border-border bg-slate-50 p-3 text-xs text-slate-600">
            Backend endpoints ready: `POST /api/v1/knowledge/documents/presign-upload`, `POST /confirm`, `POST /index`, and `POST /search`.
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
