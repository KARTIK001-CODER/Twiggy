import { useState } from "react";
import { Link } from "react-router-dom";
import { Minus, Plus, ShoppingBag, Trash2 } from "lucide-react";
import { useCart, useCartMutations } from "../../hooks/useApi";
import { ApiError, ordersApi } from "../../services/api";
import { useUIStore } from "../../stores/uiStore";
import { Button } from "../ui/Button";

export function CartPanel() {
  const { data: cart, isLoading } = useCart();
  const { updateItem, removeItem, clearCart } = useCartMutations();
  const setOrderPreview = useUIStore((s) => s.setOrderPreview);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [previewing, setPreviewing] = useState(false);

  async function handlePreviewOrder() {
    setPreviewError(null);
    setPreviewing(true);
    try {
      const preview = await ordersApi.preview();
      setOrderPreview(preview);
    } catch (err) {
      setPreviewError(err instanceof ApiError ? err.message : "Could not preview order.");
    } finally {
      setPreviewing(false);
    }
  }

  if (isLoading) {
    return (
      <div className="rounded-2xl border border-[#E8E0D2] bg-white p-5 text-sm text-[#6B655D]">
        Loading cart...
      </div>
    );
  }

  const isEmpty = !cart || cart.items.length === 0;

  return (
    <aside className="flex h-full flex-col rounded-2xl border border-[#E8E0D2] bg-white p-5 shadow-xs">
      <div className="flex items-center justify-between border-b border-[#F3EDE2] pb-3">
        <div className="flex items-center gap-2">
          <ShoppingBag className="h-5 w-5 text-[#D94E28]" />
          <h2 className="font-semibold text-[#1F1D1A]">Your Cart</h2>
        </div>
        {!isEmpty && (
          <button
            type="button"
            onClick={() => clearCart.mutate()}
            className="text-xs text-[#6B655D] hover:text-red-600"
          >
            Clear
          </button>
        )}
      </div>

      {isEmpty ? (
        <div className="flex flex-1 flex-col items-center justify-center py-10 text-center">
          <p className="text-sm font-medium text-[#1F1D1A]">Your cart is empty</p>
          <p className="mt-1 text-xs text-[#6B655D]">
            Ask Genie to find dishes and add them to your cart.
          </p>
        </div>
      ) : (
        <>
          <div className="mt-3 rounded-xl bg-[#FAF7F2] px-3 py-2 text-xs font-medium text-[#1F1D1A]">
            {cart.restaurant_name || cart.restaurant_id}
          </div>

          <ul className="mt-3 flex-1 space-y-3 overflow-y-auto pr-1">
            {cart.items.map((item) => (
              <li
                key={item.id}
                className="flex items-center justify-between gap-2 border-b border-[#F3EDE2] pb-3"
              >
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-[#1F1D1A]">{item.dish_name}</p>
                  <p className="text-xs text-[#6B655D]">₹{item.unit_price_inr} each</p>
                </div>

                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    aria-label={`Decrease ${item.dish_name}`}
                    onClick={() =>
                      updateItem.mutate({ itemId: item.id, quantity: item.quantity - 1 })
                    }
                    className="rounded-lg border border-[#E8E0D2] p-1 hover:bg-[#FAF7F2]"
                  >
                    <Minus className="h-3 w-3" />
                  </button>
                  <span className="w-6 text-center text-xs font-semibold">{item.quantity}</span>
                  <button
                    type="button"
                    aria-label={`Increase ${item.dish_name}`}
                    onClick={() =>
                      updateItem.mutate({ itemId: item.id, quantity: item.quantity + 1 })
                    }
                    className="rounded-lg border border-[#E8E0D2] p-1 hover:bg-[#FAF7F2]"
                  >
                    <Plus className="h-3 w-3" />
                  </button>
                  <button
                    type="button"
                    aria-label={`Remove ${item.dish_name}`}
                    onClick={() => removeItem.mutate(item.id)}
                    className="ml-1 rounded-lg p-1 text-[#6B655D] hover:text-red-600"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>

                <div className="w-14 text-right text-sm font-semibold">₹{item.line_total_inr}</div>
              </li>
            ))}
          </ul>

          <div className="mt-4 space-y-1.5 border-t border-[#F3EDE2] pt-3 text-sm">
            <div className="flex justify-between text-[#6B655D]">
              <span>Subtotal</span>
              <span>₹{cart.subtotal_inr}</span>
            </div>
            <div className="flex justify-between text-[#6B655D]">
              <span>Delivery Fee</span>
              <span>₹{cart.delivery_fee_inr}</span>
            </div>
            <div className="flex justify-between text-[#6B655D]">
              <span>Taxes (5%)</span>
              <span>₹{cart.tax_inr}</span>
            </div>
            <div className="flex justify-between pt-1 text-base font-bold text-[#1F1D1A]">
              <span>Total</span>
              <span>₹{cart.total_inr}</span>
            </div>
          </div>

          {previewError && (
            <div className="mt-2 rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">
              {previewError}{" "}
              {previewError.toLowerCase().includes("address") && (
                <Link to="/profile" className="font-semibold underline">
                  Add address in Profile
                </Link>
              )}
            </div>
          )}

          <Button
            className="mt-4 w-full"
            onClick={handlePreviewOrder}
            disabled={previewing}
          >
            {previewing ? "Validating..." : "Preview & Checkout"}
          </Button>
        </>
      )}
    </aside>
  );
}
