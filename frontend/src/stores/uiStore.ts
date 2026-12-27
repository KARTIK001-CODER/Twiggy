import { create } from "zustand";
import type { OrderPreview } from "../types/api";

interface UIState {
  activeSessionId: string | null;
  orderPreview: OrderPreview | null;
  mobileCartOpen: boolean;
  setActiveSessionId: (id: string | null) => void;
  setOrderPreview: (preview: OrderPreview | null) => void;
  setMobileCartOpen: (open: boolean) => void;
}

export const useUIStore = create<UIState>((set) => ({
  activeSessionId: null,
  orderPreview: null,
  mobileCartOpen: false,
  setActiveSessionId: (id) => set({ activeSessionId: id }),
  setOrderPreview: (preview) => set({ orderPreview: preview }),
  setMobileCartOpen: (open) => set({ mobileCartOpen: open }),
}));
