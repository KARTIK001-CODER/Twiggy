import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { agentApi, authApi, cartApi, ordersApi } from "../services/api";

export function useMe() {
  return useQuery({
    queryKey: ["me"],
    queryFn: authApi.me,
    retry: false,
  });
}

export function useCart(enabled = true) {
  return useQuery({
    queryKey: ["cart"],
    queryFn: cartApi.getCart,
    enabled,
  });
}

export function useCartMutations() {
  const qc = useQueryClient();
  const invalidate = () => qc.invalidateQueries({ queryKey: ["cart"] });

  return {
    updateItem: useMutation({
      mutationFn: ({ itemId, quantity }: { itemId: string; quantity: number }) =>
        cartApi.updateItem(itemId, quantity),
      onSuccess: invalidate,
    }),
    removeItem: useMutation({
      mutationFn: (itemId: string) => cartApi.removeItem(itemId),
      onSuccess: invalidate,
    }),
    clearCart: useMutation({
      mutationFn: () => cartApi.clearCart(),
      onSuccess: invalidate,
    }),
  };
}

export function useOrders() {
  return useQuery({
    queryKey: ["orders"],
    queryFn: () => ordersApi.list(1, 20),
    refetchInterval: 5000,
  });
}

export function useOrder(orderId: string | undefined) {
  return useQuery({
    queryKey: ["order", orderId],
    queryFn: () => ordersApi.get(orderId!),
    enabled: Boolean(orderId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      if (status === "DELIVERED" || status === "CANCELLED") return false;
      return 3000;
    },
  });
}

export function useSessions(enabled = true) {
  return useQuery({
    queryKey: ["sessions"],
    queryFn: agentApi.listSessions,
    enabled,
  });
}

export function useSessionMessages(sessionId: string | null) {
  return useQuery({
    queryKey: ["messages", sessionId],
    queryFn: () => agentApi.listMessages(sessionId!),
    enabled: Boolean(sessionId),
  });
}

export function useAddresses(enabled = true) {
  return useQuery({
    queryKey: ["addresses"],
    queryFn: authApi.listAddresses,
    enabled,
  });
}
