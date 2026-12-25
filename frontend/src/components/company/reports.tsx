"use client";

import { useState } from "react";
import type { ReportSelection } from "@/lib/api/endpoints";
import type { DocumentSourceType, MarketDocument, SecFiling } from "@/lib/api/types";
import { DOCUMENT_TYPE, formatDate } from "@/lib/format";
import type { SavedResult } from "@/lib/library";
import { cn } from "@/lib/utils";
import { validateReportingPeriod, validateReportUrl } from "@/lib/validation";
import { Button, Field, SelectField, SourceLink } from "../ui";

function ReportRow({
  title,
  facts,
  url,
  busy,
  done,
  onAssess,
}: {
  title: string;
  facts: (string | null)[];
  url: string | null;
  busy: boolean;
  done: boolean;
  onAssess: () => void;
}) {
  return (
    <li className="flex flex-wrap items-center justify-between gap-x-8 gap-y-3 border-t border-desk-deep py-4">
      <div className="min-w-0">
        <p className="text-lg font-semibold">{title}</p>
        <p className="text-ink-soft">
          {facts.filter(Boolean).join(", ")}. <SourceLink href={url}>Open the document</SourceLink>
        </p>
      </div>
      <Button variant={done ? "line" : "solid"} disabled={busy} onClick={onAssess}>
        {done ? "Assess again" : "Assess this report"}
      </Button>
    </li>
  );
}

export function SecReport({ filing, saved, busy, onAssess }: { filing: SecFiling; saved: SavedResult[]; busy: boolean; onAssess: (r: ReportSelection) => void }) {
  const filed = formatDate(filing.filing_date);
  const ended = formatDate(filing.report_date);
  return (
    <ul>
      <ReportRow
        title={`Form ${filing.form_type}${filing.fiscal_year ? ` for ${filing.fiscal_year}` : ""}`}
        facts={["Latest annual filing", ended && `year ending ${ended}`, filed && `filed ${filed}`]}
        url={filing.filing_url}
        busy={busy}
        done={saved.some((s) => s.data.source?.document_id === filing.accession_number)}
        onAssess={() => onAssess({})}
      />
    </ul>
  );
}

const LINK_TYPES: DocumentSourceType[] = ["annual_report", "sustainability_report", "integrated_report"];

function OwnLink({ draft, busy, onAssess }: { draft: ReportSelection | null; busy: boolean; onAssess: (r: ReportSelection) => void }) {
  const [url, setUrl] = useState(draft?.sourceUrl ?? "");
  const [period, setPeriod] = useState(draft?.reportingPeriod ?? "");
  const [type, setType] = useState<DocumentSourceType>(draft?.sourceType ?? "annual_report");
  const [errors, setErrors] = useState<{ url?: string; period?: string }>({});

  return (
    <form
      noValidate
      className="grid gap-4 sm:grid-cols-[1fr_1fr]"
      onSubmit={(e) => {
        e.preventDefault();
        const u = validateReportUrl(url);
        const p = validateReportingPeriod(period);
        setErrors({ url: u.ok ? undefined : u.error, period: p.ok ? undefined : p.error });
        if (u.ok && p.ok) onAssess({ sourceUrl: u.value, sourceType: type, reportingPeriod: p.value || null });
      }}
    >
      <Field
        className="sm:col-span-2"
        label="Link to the report"
        hint="A public PDF or web page. Substantia can't confirm that it really is this company's report, so check that yourself."
        error={errors.url}
        type="url"
        placeholder="https://"
        value={url}
        onChange={(e) => setUrl(e.target.value)}
        autoComplete="off"
      />
      <SelectField label="Kind of report" value={type} onChange={(e) => setType(e.target.value as DocumentSourceType)}>
        {LINK_TYPES.map((t) => (
          <option key={t} value={t}>
            {DOCUMENT_TYPE[t]}
          </option>
        ))}
      </SelectField>
      <Field
        label="Year covered (optional)"
        error={errors.period}
        placeholder="2024"
        maxLength={20}
        value={period}
        onChange={(e) => setPeriod(e.target.value)}
      />
      <div>
        <Button type="submit" disabled={busy}>
          Assess this report
        </Button>
      </div>
    </form>
  );
}

export function GseReports({
  documents,
  saved,
  busy,
  draft,
  onAssess,
  onAssessLink,
}: {
  documents: MarketDocument[];
  saved: SavedResult[];
  busy: boolean;
  /** The last link the user entered. It is offered again until it has been assessed, so a failed run loses nothing. */
  draft: ReportSelection | null;
  onAssess: (r: ReportSelection) => void;
  onAssessLink: (r: ReportSelection) => void;
}) {
  const unread = draft && !saved.some((s) => s.data.source?.url === draft.sourceUrl) ? draft : null;
  const verified = documents.filter((d) => d.source_url);
  const [open, setOpen] = useState(unread !== null);
  const form = <OwnLink draft={unread} busy={busy} onAssess={onAssessLink} />;

  if (verified.length === 0) {
    return (
      <>
        <p className="mb-5 max-w-[65ch]">
          There&apos;s no verified report on file for this company yet. Ghana has no central filing library, so paste a link to one of its public
          reports. You can usually find them under &ldquo;Investors&rdquo; on the company&apos;s website.
        </p>
        {form}
      </>
    );
  }
  return (
    <>
      <ul>
        {verified.map((d) => (
          <ReportRow
            key={d.document_id}
            title={d.title}
            facts={[DOCUMENT_TYPE[d.source_type], formatDate(d.publication_date) && `published ${formatDate(d.publication_date)}`]}
            url={d.source_url}
            busy={busy}
            done={saved.some((s) => s.data.source?.url === d.source_url)}
            onAssess={() => onAssess({ sourceUrl: d.source_url, sourceType: d.source_type, reportingPeriod: d.reporting_period })}
          />
        ))}
      </ul>
      <div className="border-t border-desk-deep py-4">
        <Button variant="quiet" className="px-0" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
          {open ? "Hide the link form" : "Use a different report"}
        </Button>
        <div className={cn("pt-3", !open && "hidden")}>{form}</div>
      </div>
    </>
  );
}
