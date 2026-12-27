import { useState } from "react";
import { useParams } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { Clock } from "lucide-react";
import { useOrder } from "../hooks/useApi";
import { ApiError, ordersApi } from "../services/api";
import { OrderTimeline } from "../components/orders/OrderTimeline";
import { Button } from "../components/ui/Button";

export function OrderDetailPage() {
  const { orderId } = useParams<{ orderId: string }>();
  const { data: order, isLoading } = useOrder(orderId);
  const qc = useQueryClient();
  const [cancelling, setCancelling] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (isLoading || !order) {
    return (
      <div className="mx-auto max-w-3xl p-6 text-sm text-[#6B655D]">
        Loading order tracking...
      </div>
    );
  }

  const canCancel = order.status === "PLACED" || order.status === "ACCEPTED";

  async function handleCancel() {
    if (!order) return;
    setError(null);
    setCancelling(true);
    try {
      await ordersApi.cancel(order.id);
      await qc.invalidateQueries({ queryKey: ["order", order.id] });
      await qc.invalidateQueries({ queryKey: ["orders"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not cancel order.");
    } finally {
      setCancelling(false);
    }
  }

  return (
    <div className="mx-auto max-w-3xl px-4 py-6">
      <div className="rounded-2xl border border-[#E8E0D2] bg-white p-6 shadow-xs">
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#F3EDE2] pb-4">
          <div>
            <h1 className="text-xl font-bold text-[#1F1D1A]">
              {order.restaurant_name || order.restaurant_id}
            </h1>
            <p className="text-xs text-[#6B655D]">Order #{order.id.slice(0, 8)}</p>
          </div>
          {order.estimated_eta_minutes != null && (
            <span className="inline-flex items-center gap-1 rounded-full bg-[#FAF7F2] px-3 py-1 text-xs font-medium text-[#2E6F40]">
              <Clock className="h-3.5 w-3.5" />
              ETA ~{order.estimated_eta_minutes} mins
            </span>
          )}
        </div>

        <div className="mt-6 grid gap-6 md:grid-cols-2">
          <div>
            <h2 className="mb-3 text-sm font-semibold text-[#1F1D1A]">Live Status</h2>
            <OrderTimeline status={order.status} history={order.status_history} />
          </div>

          <div>
            <h2 className="mb-3 text-sm font-semibold text-[#1F1D1A]">Order Summary</h2>
            <ul className="space-y-2 border-b border-[#F3EDE2] pb-3 text-sm">
              {order.items.map((i) => (
                <li key={i.id} className="flex justify-between">
                  <span>
                    {i.dish_name_snapshot} × {i.quantity}
                  </span>
                  <span className="font-medium">₹{i.line_total_inr}</span>
                </li>
              ))}
            </ul>
            <div className="mt-3 space-y-1 text-sm">
              <div className="flex justify-between text-[#6B655D]">
                <span>Subtotal</span>
                <span>₹{order.subtotal_inr}</span>
              </div>
              <div className="flex justify-between text-[#6B655D]">
                <span>Delivery & Tax</span>
                <span>₹{order.delivery_fee_inr + order.tax_inr}</span>
              </div>
              <div className="flex justify-between pt-1 font-bold text-[#1F1D1A]">
                <span>Total Paid</span>
                <span>₹{order.total_inr}</span>
              </div>
            </div>
          </div>
        </div>

        {error && (
          <p className="mt-4 rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">{error}</p>
        )}

        {canCancel && (
          <div className="mt-6 border-t border-[#F3EDE2] pt-4 text-right">
            <Button variant="danger" size="sm" onClick={handleCancel} disabled={cancelling}>
              {cancelling ? "Cancelling..." : "Cancel Order"}
            </Button>
          </div>
        )}
      </div>
    </div>
  );
}
