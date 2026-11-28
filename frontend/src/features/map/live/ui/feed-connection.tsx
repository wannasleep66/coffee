import { useState } from "react";
import { Button, Group, PasswordInput } from "@mantine/core";

export function FeedConnection({
  connected,
  connect,
}: {
  connected: boolean;
  connect: (token: string) => void;
}) {
  const [draft, setDraft] = useState("");
  return (
    <details>
      <summary>
        {connected ? "Эфир подключён" : "Эфир · обновление по HTTP"}
      </summary>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          if (!draft.trim()) return;
          connect(draft.trim());
          setDraft("");
        }}
      >
        <Group align="end" mt="xs">
          <PasswordInput
            label="Токен сессии для подключения к эфиру"
            value={draft}
            onChange={(event) => setDraft(event.currentTarget.value)}
            autoComplete="off"
          />
          <Button type="submit" disabled={!draft.trim()}>
            Подключить
          </Button>
        </Group>
      </form>
    </details>
  );
}
