import Link from "next/link";
import { useId } from "react";
import { describeError } from "@/lib/api/client";
import type { AssessmentCategory } from "@/lib/api/types";
import { VERDICT } from "@/lib/format";
import { cn } from "@/lib/utils";
import { safeExternalUrl } from "@/lib/validation";

type Variant = "solid" | "line" | "quiet";

const buttonStyle = (variant: Variant, className?: string) =>
  cn(
    "inline-flex min-h-11 items-center justify-center rounded-[5px] px-4 text-base font-semibold transition-colors disabled:opacity-50",
    variant === "solid" && "bg-petrol text-white hover:bg-petrol-deep",
    variant === "line" && "border border-ink-soft bg-page text-ink hover:border-petrol hover:text-petrol",
    variant === "quiet" && "px-2 text-petrol underline decoration-rule underline-offset-4 hover:decoration-petrol",
    className,
  );

export function Button({
  variant = "solid",
  className,
  type = "button",
  ...props
}: React.ComponentProps<"button"> & { variant?: Variant }) {
  return <button type={type} className={buttonStyle(variant, className)} {...props} />;
}

export function ButtonLink({
  variant = "solid",
  className,
  ...props
}: React.ComponentProps<typeof Link> & { variant?: Variant }) {
  return <Link className={buttonStyle(variant, className)} {...props} />;
}

export const textLink = "text-petrol underline decoration-rule underline-offset-4 hover:decoration-petrol";

/** Link to a source document. Anything that isn't a web address is shown as plain text, never as a link. */
export function SourceLink({ href, children }: { href: string | null | undefined; children: React.ReactNode }) {
  const safe = safeExternalUrl(href);
  if (!safe) return <span>{children}</span>;
  return (
    <a href={safe} target="_blank" rel="noopener noreferrer nofollow" className={textLink}>
      {children}
      <span className="sr-only"> (opens in a new tab)</span>
    </a>
  );
}

const control =
  "min-h-11 w-full rounded-[5px] border border-ink-soft bg-page px-3 text-base text-ink placeholder:text-ink-soft aria-invalid:border-inconsistent";

export function Field({
  label,
  hint,
  error,
  className,
  ...props
}: { label: string; hint?: string; error?: string | null } & React.ComponentProps<"input">) {
  const id = useId();
  const note = error ?? hint;
  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1 block font-semibold">
        {label}
      </label>
      <input id={id} aria-invalid={!!error} aria-describedby={note ? `${id}-note` : undefined} className={control} {...props} />
      {note ? (
        <p
          id={`${id}-note`}
          role={error ? "alert" : undefined}
          className={cn("mt-1 text-sm", error ? "text-inconsistent" : "text-ink-soft")}
        >
          {note}
        </p>
      ) : null}
    </div>
  );
}

export function SelectField({
  label,
  hideLabel,
  className,
  ...props
}: { label: string; hideLabel?: boolean } & React.ComponentProps<"select">) {
  const id = useId();
  return (
    <div className={className}>
      <label htmlFor={id} className={hideLabel ? "sr-only" : "mb-1 block font-semibold"}>
        {label}
      </label>
      <select id={id} className={control} {...props} />
    </div>
  );
}

/** Each verdict has its own shape as well as colour, so it survives greyscale and colour blindness. */
export function VerdictMark({ value, className }: { value: AssessmentCategory; className?: string }) {
  return (
    <svg viewBox="0 0 16 16" aria-hidden className={cn("size-4 shrink-0", VERDICT[value].text, className)} fill="none" stroke="currentColor" strokeWidth="2">
      {value === "supported" ? <path d="M2.5 8.5 6.3 12.5 13.5 3.5" strokeWidth="2.6" /> : null}
      {value === "partially_supported" ? (
        <>
          <circle cx="8" cy="8" r="5.8" />
          <path d="M8 2.2a5.8 5.8 0 0 1 0 11.6z" fill="currentColor" stroke="none" />
        </>
      ) : null}
      {value === "unsubstantiated" ? <circle cx="8" cy="8" r="5.8" /> : null}
      {value === "inconsistent" ? <path d="m3 3 10 10M13 3 3 13" strokeWidth="2.6" /> : null}
      {value === "insufficient_evidence" ? <path d="M2 8h2.5M6.75 8h2.5M11.5 8H14" strokeWidth="2.4" /> : null}
    </svg>
  );
}

export function Verdict({ value, className }: { value: AssessmentCategory; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-1.5 font-semibold", VERDICT[value].text, className)}>
      <VerdictMark value={value} />
      {VERDICT[value].label}
    </span>
  );
}

export function Loading({ children }: { children: React.ReactNode }) {
  return (
    <p role="status" className="py-6 text-ink-soft">
      {children}
    </p>
  );
}

export function ErrorNote({ error, onRetry, children }: { error: unknown; onRetry?: () => void; children?: React.ReactNode }) {
  const { title, message } = describeError(error);
  return (
    <div role="alert" className="border-l-4 border-inconsistent bg-desk px-5 py-4">
      <p className="font-semibold">{title}</p>
      <p className="mt-1 max-w-prose break-words">{message}</p>
      {children}
      {onRetry ? (
        <Button variant="line" className="mt-3" onClick={onRetry}>
          Try again
        </Button>
      ) : null}
    </div>
  );
}
