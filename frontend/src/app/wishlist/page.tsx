"use client";

import React from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Heart, Trash2 } from "lucide-react";
import { api } from "@/services/api";
import { useAuth } from "@/components/providers";
import { ProductCard } from "@/components/product-card";
import { Card } from "@/components/ui/primitives";

export default function WishlistPage() {
  const { user, toast } = useAuth();
  const qc = useQueryClient();

  const { data: items, isLoading } = useQuery({
    queryKey: ["wishlist", user?.id],
    queryFn: api.getWishlist,
    enabled: Boolean(user),
  });

  if (!user) {
    return (
      <Card className="mx-auto max-w-md p-10 text-center">
        <Heart className="mx-auto h-10 w-10 text-slate-400" />
        <h1 className="mt-3 text-lg font-semibold text-slate-900">Sign in to view your wishlist</h1>
        <Link href="/auth/login" className="mt-5 inline-flex rounded-lg bg-slate-900 px-5 py-2.5 text-sm font-medium text-white hover:bg-indigo-600">
          Sign in
        </Link>
      </Card>
    );
  }

  const remove = async (productId: number) => {
    try {
      await api.removeFromWishlist(productId);
      await qc.invalidateQueries({ queryKey: ["wishlist"] });
      toast("Removed from wishlist", "info");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to remove item", "error");
    }
  };

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold tracking-tight text-slate-900">Your Wishlist</h1>
      {isLoading ? (
        <div className="py-12 text-center text-sm text-slate-500">Loading wishlist...</div>
      ) : !items || items.length === 0 ? (
        <Card className="p-12 text-center">
          <p className="text-sm text-slate-600">You have not saved any products yet.</p>
          <Link href="/products" className="mt-4 inline-flex rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-600">
            Explore catalog
          </Link>
        </Card>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {items.map((row) => (
            <div key={row.id} className="relative">
              <ProductCard product={row.product} />
              <button
                type="button"
                onClick={() => void remove(row.product_id)}
                className="mt-2 inline-flex w-full items-center justify-center gap-1.5 rounded-lg border border-slate-200 bg-white py-1.5 text-xs font-medium text-slate-600 hover:border-rose-200 hover:text-rose-600"
              >
                <Trash2 className="h-3.5 w-3.5" /> Remove
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
