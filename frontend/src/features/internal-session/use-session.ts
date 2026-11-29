import { useMutation, useQuery } from "@tanstack/react-query";
import { fetchClient } from "@/shared/api/instance";

export function useSession() {
  const session = useQuery({
    queryKey: ["internal-session"],
    queryFn: async () => {
      const { response } = await fetchClient.GET("/api/session");
      if (response.status === 401) return false;
      if (!response.ok) throw new Error("Не удалось проверить сессию.");
      return true;
    },
    refetchInterval: 30_000,
    retry: false,
  });
  const login = useMutation({
    mutationFn: async (body: { username: string; password: string }) => {
      const { response } = await fetchClient.POST("/api/session", { body });
      if (!response.ok)
        throw new Error(
          response.status === 401
            ? "Неверный логин или пароль."
            : "Не удалось войти. Попробуйте ещё раз.",
        );
      await session.refetch();
    },
  });
  return { session, login };
}
