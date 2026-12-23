import type { Metadata } from "next";
import { Suspense } from "react";
import { Loading } from "@/components/ui";
import { CompanyPage } from "./company-page";

export const metadata: Metadata = { title: "Company" };

export default function Page() {
  return (
    <Suspense fallback={<Loading>Opening company</Loading>}>
      <CompanyPage />
    </Suspense>
  );
}
