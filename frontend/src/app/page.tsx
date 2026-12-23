import { ClaimPair } from "@/components/claim-pair";
import { Finder } from "@/components/finder";

export default function HomePage() {
  return (
    <>
      <section className="grid gap-x-14 gap-y-10 pt-12 pb-16 sm:pt-16 lg:grid-cols-[minmax(0,6fr)_minmax(0,7fr)] lg:items-start">
        <div>
          <h1 className="text-3xl leading-[1.08] font-bold tracking-tight sm:text-4xl">Is there proof behind the promise?</h1>
          <p className="mt-5 max-w-[48ch] text-lg">
            Companies make sustainability claims in their annual reports. Substantia puts each claim beside what the same report shows, so you can
            judge it for yourself.
          </p>
          <Finder />
        </div>
        <figure className="lg:pt-2">
          <ClaimPair
            large
            claim="We cut water use by 30% across our sites through recycling."
            verdict="partially_supported"
            passages={[
              {
                id: "example",
                quote:
                  "Water use at our two largest sites fell by 30% after recycling systems were installed. Data for the remaining sites is not yet available.",
              },
            ]}
          >
            <p className="mt-1 text-ink-soft">The cut is real at two sites. The report has no figures for the rest.</p>
          </ClaimPair>
          <figcaption className="mt-2 text-sm text-ink-soft">
            A made-up example to show how it works. Highlighted words appear in both the claim and the report.
          </figcaption>
        </figure>
      </section>
    </>
  );
}
