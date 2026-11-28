import { Anchor, Container, Stack, Title } from "@mantine/core";

export default function App() {
  return (
    <Container component="main" py="xl">
      <Stack>
        <Title>coffee</Title>
        <Anchor href="/docs">Документация API</Anchor>
      </Stack>
    </Container>
  );
}
