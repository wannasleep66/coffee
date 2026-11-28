import { useQuery } from "@tanstack/react-query";
import type { ComponentType } from "react";
import { QueryStatus } from "@/shared/ui/query-status";

type SectionModule = { Component: ComponentType };

export function SectionPage({
  name,
  load,
}: {
  name: string;
  load: () => Promise<SectionModule>;
}) {
  // A section opened offline for the first time may also lack its JS chunk.
  const page = useQuery({
    queryKey: ["section-module", name],
    queryFn: load,
    staleTime: Infinity,
  });
  if (page.data) return <page.data.Component />;
  return (
    <QueryStatus
      query={page}
      source={name}
      loading="Открываем раздел…"
      failure="Не удалось открыть раздел."
    />
  );
}
