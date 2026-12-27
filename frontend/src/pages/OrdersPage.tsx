import { Link } from "react-router-dom";
import { useOrders } from "../hooks/useApi";

export function OrdersPage() {
  const { data, isLoading } = useOrders();

  if (isLoading) {
    return <div className="mx-auto max-w-4xl p-6 text-sm text-[#6B655D]">Loading orders...</div>;
  }

  const orders = data?.items || [];

  return (
    <div className="mx-auto max-w-4xl px-4 py-6">
      <h1 className="text-xl font-bold text-[#1F1D1A]">Your Orders</h1>
      {orders.length === 0 ? (
        <p className="mt-4 text-sm text-[#6B655D]">You have not placed any orders yet.</p>
      ) : (
        <div className="mt-4 space-y-3">
          {orders.map((order) => (
            <Link
              key={order.id}
              to={`/orders/${order.id}`}
              className="flex items-center justify-between rounded-2xl border border-[#E8E0D2] bg-white p-4 transition-colors hover:border-[#D94E28]"
            >
              <div>
                <p className="font-semibold text-[#1F1D1A]">
                  {order.restaurant_name || order.restaurant_id}
                </p>
                <p className="text-xs text-[#6B655D]">
                  {order.items.length} item(s) · {new Date(order.created_at).toLocaleString()}
                </p>
              </div>
              <div className="text-right">
                <span className="inline-block rounded-full bg-[#FAF7F2] px-3 py-1 text-xs font-semibold text-[#D94E28]">
                  {order.status}
                </span>
                <p className="mt-1 text-sm font-bold text-[#1F1D1A]">₹{order.total_inr}</p>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
