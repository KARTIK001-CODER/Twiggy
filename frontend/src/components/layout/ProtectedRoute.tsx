import type { ReactNode } from "react";
import { Navigate } from "react-router-dom";
import { useMe } from "../../hooks/useApi";

export function ProtectedRoute({ children }: { children: ReactNode }) {
  const { data: user, isLoading } = useMe();

  if (isLoading) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center text-sm text-[#6B655D]">
        Loading your Twiggy Genie session...
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  return <>{children}</>;
}
