"use client";

import React from "react";
import Link from "next/link";
import { Heart, ShoppingBag, Star } from "lucide-react";
import { useAuth } from "@/components/providers";
import { api } from "@/services/api";
import { formatPrice } from "@/lib/utils";
import { Badge } from "@/components/ui/primitives";
import type { ProductSummary } from "@/types";

export function ProductCard({
  product,
  explanation,
  recommendationRequestId,
  badgeText,
  onCartUpdated,
}: {
  product: ProductSummary;
  explanation?: string;
  recommendationRequestId?: string;
  badgeText?: string;
  onCartUpdated?: () => void;
}) {
  const { user, toast, refreshCartCount } = useAuth();

  const handleClickProduct = () => {
    if (recommendationRequestId) {
      void api.trackEvent({
        event_type: "recommendation_click",
        product_id: product.id,
        recommendation_request_id: recommendationRequestId,
      });
    } else {
      void api.trackEvent({
        event_type: "product_click",
        product_id: product.id,
      });
    }
  };

  const handleAddToCart = async (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (!user) {
      toast("Please sign in to add items to your cart", "info");
      return;
    }
    try {
      await api.addToCart(product.id, 1);
      await refreshCartCount();
      toast(`Added "${product.title}" to cart`, "success");
      onCartUpdated?.();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not add to cart", "error");
    }
  };

  const handleWishlist = async (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (!user) {
      toast("Please sign in to save items to your wishlist", "info");
      return;
    }
    try {
      await api.addToWishlist(product.id);
      toast("Saved to wishlist", "success");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not save item", "error");
    }
  };

  return (
    <div className="group flex flex-col overflow-hidden rounded-xl border border-slate-200 bg-white transition-shadow hover:shadow-md">
      <Link
        href={`/products/${product.slug}`}
        onClick={handleClickProduct}
        className="relative block aspect-[4/3] overflow-hidden bg-slate-100"
      >
        <img
          src={product.primary_image || `/images/products/${product.category_slug}.svg`}
          alt={product.title}
          className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
        />
        <div className="absolute left-2.5 top-2.5 flex flex-wrap gap-1.5">
          {product.discount_percent > 0 && (
            <Badge variant="rose">-{Math.round(product.discount_percent)}%</Badge>
          )}
          {badgeText && <Badge variant="indigo">{badgeText}</Badge>}
        </div>
        <button
          type="button"
          onClick={handleWishlist}
          aria-label="Add to wishlist"
          className="absolute right-2.5 top-2.5 flex h-8 w-8 items-center justify-center rounded-full border border-slate-200 bg-white/90 text-slate-600 shadow-sm hover:text-rose-600"
        >
          <Heart className="h-4 w-4" />
        </button>
      </Link>

      <div className="flex flex-1 flex-col p-4">
        <div className="flex items-center justify-between text-xs text-slate-500">
          <span className="truncate">{product.brand_name}</span>
          <span className="flex shrink-0 items-center gap-1 font-medium text-slate-700">
            <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" />
            {product.rating.toFixed(1)}
          </span>
        </div>

        <Link
          href={`/products/${product.slug}`}
          onClick={handleClickProduct}
          className="mt-1.5 line-clamp-2 text-sm font-semibold text-slate-900 hover:text-indigo-600"
        >
          {product.title}
        </Link>

        {explanation && (
          <p className="mt-1.5 line-clamp-2 text-[11px] leading-snug text-indigo-700/90">
            {explanation}
          </p>
        )}

        <div className="mt-auto flex items-end justify-between gap-2 pt-3">
          <div>
            <div className="text-base font-bold text-slate-900">
              {formatPrice(product.final_price)}
            </div>
            {product.discount_percent > 0 && (
              <div className="text-xs text-slate-400 line-through">
                {formatPrice(product.price)}
              </div>
            )}
          </div>
          <button
            type="button"
            disabled={!product.in_stock}
            onClick={handleAddToCart}
            className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-slate-900 px-3 text-xs font-medium text-white transition-colors hover:bg-indigo-600 disabled:bg-slate-300"
          >
            <ShoppingBag className="h-3.5 w-3.5" />
            {product.in_stock ? "Add" : "Out"}
          </button>
        </div>
      </div>
    </div>
  );
}
