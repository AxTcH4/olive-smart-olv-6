"use client";

import { AlertTriangle, ArrowLeft, Inbox, PlugZap, RefreshCw } from "lucide-react";
import Link from "next/link";
import { cloneElement, useId, type ReactElement, type ReactNode } from "react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { ContractUndefinedError, errorMessage } from "@/lib/api/errors";
import type { Tone } from "@/lib/labels";
import { cn } from "@/lib/utils";

export function PageHeader({
  title,
  description,
  actions,
  back,
}: {
  title: string;
  description?: ReactNode;
  actions?: ReactNode;
  back?: { href: string; label: string };
}) {
  return (
    <header className="mb-6 space-y-2">
      {back && (
        <Link href={back.href} className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
          <ArrowLeft className="size-4" /> {back.label}
        </Link>
      )}
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
          {description && <p className="mt-1 max-w-2xl text-sm text-muted-foreground">{description}</p>}
        </div>
        {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
      </div>
    </header>
  );
}

const tones: Record<Tone, string> = {
  neutral: "border-stone-300 bg-stone-100 text-stone-800",
  info: "border-sky-300 bg-sky-50 text-sky-800",
  good: "border-emerald-300 bg-emerald-50 text-emerald-800",
  warn: "border-amber-300 bg-amber-50 text-amber-800",
  bad: "border-orange-400 bg-orange-50 text-orange-800",
  critical: "border-red-400 bg-red-50 text-red-800",
};

export function StatusBadge<T extends string>({
  labels,
  value,
}: {
  labels: Record<T, { label: string; tone: Tone }>;
  value: T;
}) {
  const { label, tone } = labels[value];
  return (
    <Badge variant="outline" className={cn("gap-1.5 rounded-none whitespace-nowrap", tones[tone])}>
      <span aria-hidden className="size-1.5 shrink-0 bg-current" />
      {label}
    </Badge>
  );
}

export function ContractNotice({ children }: { children: ReactNode }) {
  return (
    <Alert className="border-amber-300 bg-amber-50 text-amber-900">
      <PlugZap />
      <AlertTitle>Intégration en attente</AlertTitle>
      <AlertDescription className="text-amber-800">{children}</AlertDescription>
    </Alert>
  );
}

export function ErrorAlert({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  if (error instanceof ContractUndefinedError) return <ContractNotice>{error.message}</ContractNotice>;
  return (
    <Alert variant="destructive">
      <AlertTriangle />
      <AlertTitle>Une erreur est survenue</AlertTitle>
      <AlertDescription>
        <p>{errorMessage(error)}</p>
        {onRetry && (
          <Button type="button" variant="outline" size="sm" className="mt-2" onClick={onRetry}>
            <RefreshCw /> Réessayer
          </Button>
        )}
      </AlertDescription>
    </Alert>
  );
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed bg-card p-8 text-center">
      <Inbox className="size-6 text-muted-foreground" />
      <p className="font-medium">{title}</p>
      {children && <div className="text-sm text-muted-foreground">{children}</div>}
    </div>
  );
}

export function Loading() {
  return (
    <div className="space-y-3" role="status" aria-label="Chargement">
      <Skeleton className="h-8 w-1/3" />
      <Skeleton className="h-24 w-full" />
    </div>
  );
}

/** Renders the loading, error and empty states of a query before its content. */
export function QueryView<T>({
  query,
  empty,
  children,
}: {
  query: { data?: T; error?: unknown; loading: boolean; reload: () => void };
  empty?: string;
  children: (data: T) => ReactNode;
}) {
  if (query.error) return <ErrorAlert error={query.error} onRetry={query.reload} />;
  if (query.data === undefined) return query.loading ? <Loading /> : null;
  if (empty && Array.isArray(query.data) && query.data.length === 0) return <EmptyState title={empty} />;
  return children(query.data);
}

/**
 * Labelled control. The id is generated because Next keeps previously visited
 * pages in the DOM, where fixed ids would collide.
 */
export function Field({
  label,
  error,
  hint,
  children,
}: {
  label: string;
  error?: string;
  hint?: string;
  children: ReactElement<{ id?: string }>;
}) {
  const id = useId();
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{label}</Label>
      {cloneElement(children, { id })}
      {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}

export function Details({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
      {items.map(([term, value]) => (
        <div key={term}>
          <dt className="text-muted-foreground">{term}</dt>
          <dd className="break-all font-medium">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function DataTable({ head, children }: { head: string[]; children: ReactNode }) {
  return (
    <div className="overflow-x-auto rounded-lg border bg-card">
      <table className="w-full caption-bottom text-sm">
        <thead className="bg-muted/50">
          <tr className="border-b">
            {head.map((h) => (
              <th key={h} scope="col" className="h-10 px-3 text-left font-medium whitespace-nowrap">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="[&_td]:px-3 [&_td]:py-2.5 [&_tr]:border-b [&_tr:last-child]:border-0">{children}</tbody>
      </table>
    </div>
  );
}

export const linkClass = "font-medium text-primary underline-offset-4 hover:underline";
