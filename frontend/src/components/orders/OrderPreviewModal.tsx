import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Clock, ShieldCheck } from "lucide-react";
import { ApiError, ordersApi } from "../../services/api";
import { useMe } from "../../hooks/useApi";
import { useUIStore } from "../../stores/uiStore";
import { Button } from "../ui/Button";

export function OrderPreviewModal() {
  const preview = useUIStore((s) => s.orderPreview);
  const setOrderPreview = useUIStore((s) => s.setOrderPreview);
  const { data: user } = useMe();
  const qc = useQueryClient();
  const navigate = useNavigate();

  const [highValueChecked, setHighValueChecked] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!preview) return null;

  const needsExtraApproval = preview.requires_high_value_confirmation;
  const canConfirm = !needsExtraApproval || highValueChecked;

  async function handleConfirm() {
    if (!preview || !canConfirm) return;
    setError(null);
    setSubmitting(true);
    try {
      const order = await ordersApi.placeConfirmed({
        confirmation_id: preview.confirmation_id,
        high_value_confirmed: highValueChecked,
      });
      await qc.invalidateQueries({ queryKey: ["cart"] });
      await qc.invalidateQueries({ queryKey: ["orders"] });
      setOrderPreview(null);
      setHighValueChecked(false);
      navigate(`/orders/${order.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to place order.");
    } finally {
      setSubmitting(false);
    }
  }

  function handleCancel() {
    setOrderPreview(null);
    setHighValueChecked(false);
    setError(null);
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="order-preview-title"
    >
      <div className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-xl">
        <div className="flex items-start justify-between">
          <div>
            <h2 id="order-preview-title" className="text-lg font-bold text-[#1F1D1A]">
              Confirm Your Order
            </h2>
            <p className="text-sm text-[#6B655D]">{preview.restaurant_name}</p>
          </div>
          <span className="inline-flex items-center gap-1 rounded-full bg-[#FAF7F2] px-3 py-1 text-xs font-medium text-[#2E6F40]">
            <Clock className="h-3.5 w-3.5" />
            ~{preview.estimated_eta_minutes} mins
          </span>
        </div>

        <div className="mt-4 rounded-xl bg-[#FAF7F2] p-3 text-xs text-[#6B655D]">
          <div className="flex items-center gap-1.5 font-medium text-[#1F1D1A]">
            <ShieldCheck className="h-4 w-4 text-[#2E6F40]" />
            Safety Verified
          </div>
          <p className="mt-1">
            Diet: <span className="font-medium">{user?.profile?.diet_preference || "any"}</span> ·
            Allergens avoided:{" "}
            <span className="font-medium">
              {user?.profile?.allergens?.length ? user.profile.allergens.join(", ") : "none"}
            </span>
          </p>
        </div>

        <ul className="mt-4 max-h-48 space-y-2 overflow-y-auto border-y border-[#F3EDE2] py-3 text-sm">
          {preview.items.map((item) => (
            <li key={item.id} className="flex justify-between">
              <span>
                {item.dish_name} × {item.quantity}
              </span>
              <span className="font-medium">₹{item.line_total_inr}</span>
            </li>
          ))}
        </ul>

        <div className="mt-3 space-y-1 text-sm">
          <div className="flex justify-between text-[#6B655D]">
            <span>Subtotal</span>
            <span>₹{preview.subtotal_inr}</span>
          </div>
          <div className="flex justify-between text-[#6B655D]">
            <span>Delivery Fee & Taxes</span>
            <span>₹{preview.delivery_fee_inr + preview.tax_inr}</span>
          </div>
          <div className="flex justify-between pt-1 text-base font-bold text-[#1F1D1A]">
            <span>Total Payable</span>
            <span>₹{preview.total_inr}</span>
          </div>
        </div>

        {needsExtraApproval && (
          <div className="mt-4 rounded-xl border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
            <div className="flex items-center gap-1.5 font-semibold">
              <AlertTriangle className="h-4 w-4 text-amber-700" />
              High-Value Order Approval Required (&gt; ₹{preview.high_value_threshold_inr})
            </div>
            <label className="mt-2 flex cursor-pointer items-start gap-2">
              <input
                type="checkbox"
                checked={highValueChecked}
                onChange={(e) => setHighValueChecked(e.target.checked)}
                className="mt-0.5 rounded border-amber-400"
              />
              <span>
                I explicitly approve placing this high-value order of ₹{preview.total_inr}.
              </span>
            </label>
          </div>
        )}

        {error && (
          <p className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">{error}</p>
        )}

        <div className="mt-5 flex justify-end gap-3">
          <Button variant="secondary" onClick={handleCancel} disabled={submitting}>
            Cancel
          </Button>
          <Button onClick={handleConfirm} disabled={!canConfirm || submitting}>
            <CheckCircle2 className="mr-1.5 h-4 w-4" />
            {submitting ? "Placing Order..." : "Confirm Order"}
          </Button>
        </div>
      </div>
    </div>
  );
}
