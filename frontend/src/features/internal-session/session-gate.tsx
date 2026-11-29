import {
  Button,
  Center,
  Paper,
  PasswordInput,
  Stack,
  Text,
  TextInput,
  Title,
} from "@mantine/core";
import { Outlet } from "react-router-dom";
import { useSession } from "./use-session";
import { Brand } from "@/shared/ui/brand";
import { QueryStatus } from "@/shared/ui/query-status";

export function SessionGate() {
  const { session, login } = useSession();
  if (session.data) return <Outlet />;
  return (
    <Center mih="100dvh" p="md">
      <Paper withBorder radius="lg" p="xl" w="100%" maw={380}>
        <Stack>
          <Brand />
          <Title order={1} size="h2">
            Вход в кабинет
          </Title>
          <QueryStatus
            query={session}
            source="Сессия"
            loading="Проверяем сессию…"
            failure="Не удалось проверить сессию."
          />
          {session.data === false && (
            <form
              onSubmit={(event) => {
                event.preventDefault();
                const form = new FormData(event.currentTarget);
                login.mutate({
                  username: String(form.get("username")),
                  password: String(form.get("password")),
                });
              }}
            >
              <Stack>
                <TextInput
                  name="username"
                  label="Логин"
                  autoComplete="username"
                  required
                />
                <PasswordInput
                  name="password"
                  label="Пароль"
                  autoComplete="current-password"
                  required
                />
                {login.isError && (
                  <Text c="red" role="alert">
                    {login.error.message}
                  </Text>
                )}
                <Button type="submit" loading={login.isPending}>
                  Войти
                </Button>
              </Stack>
            </form>
          )}
        </Stack>
      </Paper>
    </Center>
  );
}
