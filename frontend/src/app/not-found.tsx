import { ButtonLink } from "@/components/ui";

export default function NotFound() {
  return (
    <div className="py-20">
      <h1 className="text-3xl font-bold">There&apos;s no page here</h1>
      <p className="mt-3 mb-6">The address may be mistyped or out of date.</p>
      <ButtonLink href="/">Find a company</ButtonLink>
    </div>
  );
}
