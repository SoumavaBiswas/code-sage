"use client";

import React, { Suspense, useEffect } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { setStoredToken } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { Spinner } from "@/components/ui/primitives";

function CallbackHandler() {
  const params = useSearchParams();
  const router = useRouter();
  const { refreshUser } = useAuth();

  useEffect(() => {
    const token = params.get("token");
    if (token) {
      setStoredToken(token);
      refreshUser().then(() => router.replace("/"));
    } else {
      router.replace("/auth");
    }
  }, [params, refreshUser, router]);

  return <Spinner label="Completing GitHub sign-in..." />;
}

export default function AuthCallbackPage() {
  return (
    <div className="flex min-h-screen items-center justify-center">
      <Suspense fallback={<Spinner label="Loading..." />}>
        <CallbackHandler />
      </Suspense>
    </div>
  );
}
