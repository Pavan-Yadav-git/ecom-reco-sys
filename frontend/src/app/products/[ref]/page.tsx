"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, Heart, ShoppingBag, Star } from "lucide-react";
import { api } from "@/services/api";
import { useAuth } from "@/components/providers";
import { formatPrice } from "@/lib/utils";
import { Badge, Button, Card, Skeleton } from "@/components/ui/primitives";
import { RecommendationRow } from "@/components/recommendation-row";

export default function ProductDetailPage() {
  const params = useParams<{ ref: string }>();
  const ref = params.ref;
  const { user, toast, refreshCartCount } = useAuth();
  const [qty, setQty] = useState(1);

  const { data: product, isLoading, error } = useQuery({
    queryKey: ["product", ref],
    queryFn: () => api.getProduct(ref),
    enabled: Boolean(ref),
  });

  useEffect(() => {
    if (product?.id) {
      void api.trackEvent({
        event_type: "product_view",
        product_id: product.id,
      });
    }
  }, [product?.id]);

  const { data: similar, isLoading: simLoading } = useQuery({
    queryKey: ["similar", product?.id],
    queryFn: () => api.getSimilarProducts(product!.id, 4),
    enabled: Boolean(product?.id),
  });

  const { data: fbt, isLoading: fbtLoading } = useQuery({
    queryKey: ["fbt", product?.id],
    queryFn: () => api.getFrequentlyBoughtTogether(product!.id, 4),
    enabled: Boolean(product?.id),
  });

  const { data: alsoViewed, isLoading: avLoading } = useQuery({
    queryKey: ["also-viewed", product?.id],
    queryFn: () => api.getAlsoViewed(product!.id, 4),
    enabled: Boolean(product?.id),
  });

  const handleAddToCart = async () => {
    if (!user || !product) {
      toast("Please sign in to add items to your cart", "info");
      return;
    }
    try {
      await api.addToCart(product.id, qty);
      await refreshCartCount();
      toast(`Added ${qty} × ${product.title} to cart`, "success");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not add to cart", "error");
    }
  };

  const handleWishlist = async () => {
    if (!user || !product) {
      toast("Please sign in to save items", "info");
      return;
    }
    try {
      await api.addToWishlist(product.id);
      toast("Saved to wishlist", "success");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not save item", "error");
    }
  };

  if (isLoading) {
    return (
      <div className="grid gap-8 md:grid-cols-2">
        <Skeleton className="aspect-[4/3] w-full" />
        <div className="space-y-4">
          <Skeleton className="h-6 w-1/3" />
          <Skeleton className="h-10 w-3/4" />
          <Skeleton className="h-24 w-full" />
        </div>
      </div>
    );
  }

  if (error || !product) {
    return (
      <Card className="p-12 text-center">
        <p className="text-sm font-medium text-slate-700">Product not found.</p>
        <Link href="/products" className="mt-4 inline-block text-sm text-indigo-600 hover:underline">
          Back to catalog
        </Link>
      </Card>
    );
  }

  return (
    <div className="space-y-14">
      <div className="grid gap-8 lg:grid-cols-2">
        <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
          <img
            src={product.primary_image || `/images/products/${product.category_slug}.svg`}
            alt={product.title}
            className="aspect-[4/3] w-full object-cover"
          />
        </div>

        <div className="space-y-5">
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
            <Link href={`/products?category=${product.category_slug}`} className="hover:text-indigo-600">
              {product.category_name}
            </Link>
            <span>/</span>
            <span>{product.brand_name}</span>
            <Badge variant="default" className="ml-auto font-mono">
              SKU {product.sku}
            </Badge>
          </div>

          <h1 className="text-3xl font-bold tracking-tight text-slate-900">
            {product.title}
          </h1>

          <div className="flex items-center gap-3">
            <div className="flex items-center gap-1 text-sm font-semibold text-slate-900">
              <Star className="h-4 w-4 fill-amber-400 text-amber-400" />
              {product.rating.toFixed(1)}
            </div>
            <span className="text-sm text-slate-500">
              ({product.review_count} reviews)
            </span>
            {product.in_stock ? (
              <Badge variant="green">
                <CheckCircle2 className="mr-1 h-3 w-3" /> In stock ({product.stock_quantity})
              </Badge>
            ) : (
              <Badge variant="rose">Out of stock</Badge>
            )}
          </div>

          <div className="flex items-baseline gap-3">
            <span className="text-3xl font-bold text-slate-900">
              {formatPrice(product.final_price)}
            </span>
            {product.discount_percent > 0 && (
              <>
                <span className="text-lg text-slate-400 line-through">
                  {formatPrice(product.price)}
                </span>
                <Badge variant="rose">Save {Math.round(product.discount_percent)}%</Badge>
              </>
            )}
          </div>

          <p className="text-sm leading-relaxed text-slate-600">{product.description}</p>

          {/* Quantity & Actions */}
          <div className="flex flex-wrap items-center gap-3 pt-2">
            <div className="flex items-center rounded-lg border border-slate-300 bg-white">
              <button
                type="button"
                onClick={() => setQty((q) => Math.max(1, q - 1))}
                className="px-3 py-2 text-slate-600 hover:bg-slate-50"
              >
                -
              </button>
              <span className="min-w-[2.5rem] text-center text-sm font-medium">{qty}</span>
              <button
                type="button"
                onClick={() => setQty((q) => Math.min(product.stock_quantity || 1, q + 1))}
                className="px-3 py-2 text-slate-600 hover:bg-slate-50"
              >
                +
              </button>
            </div>
            <Button
              size="lg"
              disabled={!product.in_stock}
              onClick={() => void handleAddToCart()}
              className="flex-1 sm:flex-none"
            >
              <ShoppingBag className="h-4 w-4" /> Add to cart
            </Button>
            <Button variant="outline" size="lg" onClick={() => void handleWishlist()}>
              <Heart className="h-4 w-4" /> Wishlist
            </Button>
          </div>

          {/* Product Attributes */}
          {product.attributes && Object.keys(product.attributes).length > 0 && (
            <Card className="p-4">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Specifications
              </h2>
              <dl className="mt-2.5 grid grid-cols-2 gap-2 text-sm">
                {Object.entries(product.attributes).map(([k, v]) => (
                  <div key={k} className="rounded-lg bg-slate-50 px-3 py-2">
                    <dt className="text-xs capitalize text-slate-500">{k}</dt>
                    <dd className="font-medium text-slate-900">{String(v)}</dd>
                  </div>
                ))}
              </dl>
            </Card>
          )}
        </div>
      </div>

      <RecommendationRow
        title="Frequently bought together"
        subtitle="Association rules calculated from completed orders (support, confidence, and lift)."
        data={fbt}
        loading={fbtLoading}
        showAssociationMetrics
      />

      <RecommendationRow
        title="Similar products"
        subtitle="Content-based cosine similarity over 384-dimensional product embeddings."
        data={similar}
        loading={simLoading}
      />

      <RecommendationRow
        title="Customers also viewed"
        subtitle="Item-to-item session co-occurrence recommendations."
        data={alsoViewed}
        loading={avLoading}
      />
    </div>
  );
}
