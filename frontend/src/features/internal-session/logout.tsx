import { UnstyledButton } from "@mantine/core";
import { useState } from "react";
import { fetchClient } from "@/shared/api/instance";
import { routes } from "@/shared/model/routes";

export function Logout({ className }: { className: string }) {
  const [state, setState] = useState<"idle" | "pending" | "error">("idle");

  async function logout() {
    setState("pending");
    try {
      const { response } = await fetchClient.DELETE("/api/session");
      if (response.ok) {
        window.location.replace(routes.internal);
        return;
      }
    } catch {
      // The user can retry after reconnecting.
    }
    setState("error");
  }

  return (
    <UnstyledButton
      className={className}
      onClick={() => void logout()}
      disabled={state === "pending"}
      aria-label={state === "error" ? "Повторить выход" : "Выйти"}
      title={state === "error" ? "Не удалось выйти. Повторить выход" : "Выйти"}
    >
      <svg aria-hidden="true" viewBox="0 0 24 24">
        <path d="M10 4H5a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h5 M10 12h11 m-5-5 5 5-5 5" />
      </svg>
      {state === "error" ? "Повторить" : "Выйти"}
    </UnstyledButton>
  );
}
