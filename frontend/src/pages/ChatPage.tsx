import { X } from "lucide-react";
import { CartPanel } from "../components/cart/CartPanel";
import { ChatWorkspace } from "../components/chat/ChatWorkspace";
import { OrderPreviewModal } from "../components/orders/OrderPreviewModal";
import { useUIStore } from "../stores/uiStore";

export function ChatPage() {
  const mobileCartOpen = useUIStore((s) => s.mobileCartOpen);
  const setMobileCartOpen = useUIStore((s) => s.setMobileCartOpen);

  return (
    <div className="mx-auto grid max-w-7xl grid-cols-1 gap-4 px-4 py-4 lg:grid-cols-12">
      <div className="lg:col-span-8">
        <ChatWorkspace />
      </div>

      <div className="hidden lg:col-span-4 lg:block">
        <CartPanel />
      </div>

      {mobileCartOpen && (
        <div className="fixed inset-0 z-40 flex justify-end bg-black/40 lg:hidden">
          <div className="relative h-full w-full max-w-sm bg-[#FAF7F2] p-4">
            <button
              type="button"
              onClick={() => setMobileCartOpen(false)}
              className="mb-2 flex items-center gap-1 text-xs font-medium text-[#6B655D]"
            >
              <X className="h-4 w-4" /> Close Cart
            </button>
            <CartPanel />
          </div>
        </div>
      )}

      <OrderPreviewModal />
    </div>
  );
}
