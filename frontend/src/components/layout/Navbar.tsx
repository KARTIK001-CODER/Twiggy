import { Link, useLocation, useNavigate } from "react-router-dom";
import { LogOut, MessageSquare, Package, ShoppingBag, User as UserIcon, UtensilsCrossed } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { authApi } from "../../services/api";
import { useCart, useMe } from "../../hooks/useApi";
import { useUIStore } from "../../stores/uiStore";

export function Navbar() {
  const { data: user } = useMe();
  const { data: cart } = useCart(Boolean(user));
  const setMobileCartOpen = useUIStore((s) => s.setMobileCartOpen);
  const location = useLocation();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const itemCount = cart?.items.reduce((acc, i) => acc + i.quantity, 0) ?? 0;

  async function handleLogout() {
    await authApi.logout();
    qc.clear();
    navigate("/login");
  }

  const navLink = (to: string, label: string, Icon: typeof MessageSquare) => {
    const active = location.pathname.startsWith(to);
    return (
      <Link
        to={to}
        className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition-colors ${
          active ? "bg-[#F3EDE2] text-[#D94E28]" : "text-[#6B655D] hover:text-[#1F1D1A]"
        }`}
      >
        <Icon className="h-4 w-4" />
        <span className="hidden sm:inline">{label}</span>
      </Link>
    );
  };

  return (
    <header className="sticky top-0 z-30 border-b border-[#E8E0D2] bg-white/95 backdrop-blur-sm">
      <div className="mx-auto flex h-14 max-w-7xl items-center justify-between px-4">
        <Link to="/chat" className="flex items-center gap-2 font-semibold text-[#1F1D1A]">
          <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#D94E28] text-white">
            <UtensilsCrossed className="h-4 w-4" />
          </span>
          <span>Twiggy Genie</span>
        </Link>

        {user && (
          <nav className="flex items-center gap-1 sm:gap-2">
            {navLink("/chat", "Genie Chat", MessageSquare)}
            {navLink("/orders", "Orders", Package)}
            {navLink("/profile", "Profile", UserIcon)}

            <button
              type="button"
              onClick={() => setMobileCartOpen(true)}
              className="relative flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-sm text-[#1F1D1A] hover:bg-[#F3EDE2] lg:hidden"
              aria-label="Open cart"
            >
              <ShoppingBag className="h-4 w-4 text-[#D94E28]" />
              {itemCount > 0 && (
                <span className="rounded-full bg-[#D94E28] px-1.5 text-[11px] font-semibold text-white">
                  {itemCount}
                </span>
              )}
            </button>

            <button
              type="button"
              onClick={handleLogout}
              className="flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-sm text-[#6B655D] hover:bg-[#F3EDE2] hover:text-[#1F1D1A]"
              aria-label="Logout"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </nav>
        )}
      </div>
    </header>
  );
}
