import type { Metadata } from "next";
import { SavedList } from "./saved-list";

export const metadata: Metadata = { title: "Saved results" };

export default function SavedPage() {
  return (
    <div className="pt-10">
      <h1 className="text-3xl font-bold sm:text-4xl">Saved results</h1>
      <SavedList />
    </div>
  );
}
