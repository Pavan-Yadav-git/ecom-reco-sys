"use client";

import React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Compass, Search, Sparkles } from "lucide-react";
import { api } from "@/services/api";
import { useAuth } from "@/components/providers";
import { ProductCard } from "@/components/product-card";
import { RecommendationRow } from "@/components/recommendation-row";
import { Badge } from "@/components/ui/primitives";

export default function HomePage() {
  const { user } = useAuth();
  const { data, isLoading, error } = useQuery({
    queryKey: ["home-recommendations", user?.id ?? "anon"],
    queryFn: () => api.getHomeRecommendations(8),
  });

  return (
    <div className="space-y-12">
      {/* Hero Banner */}
      <section className="rounded-2xl border border-slate-200 bg-white p-8 shadow-sm sm:p-12">
        <div className="max-w-2xl">
          <Badge variant="indigo">No-LLM Hybrid Recommendation Engine</Badge>
          <h1 className="mt-4 text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
            Curated shopping powered by real interaction &amp; similarity signals.
          </h1>
          <p className="mt-3 text-base text-slate-600">
            Discover electronics, workspace gear, coffee tools, and travel essentials
            with explainable recommendations backed by pretrained{" "}
            <code>all-MiniLM-L6-v2</code> embeddings, co-purchase rules, and live
            popularity scoring.
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            <Link
              href="/products"
              className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-5 py-2.5 text-sm font-medium text-white hover:bg-indigo-600"
            >
              <Compass className="h-4 w-4" /> Browse catalog
            </Link>
            <Link
              href="/search"
              className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-5 py-2.5 text-sm font-medium text-slate-800 hover:bg-slate-50"
            >
              <Search className="h-4 w-4" /> Try hybrid search
            </Link>
          </div>
        </div>
      </section>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          Unable to load live recommendations from the backend API. Confirm the FastAPI
          server is running at <code>NEXT_PUBLIC_API_URL</code>.
        </div>
      )}

      {/* Featured Categories */}
      {data && data.featured_categories.length > 0 && (
        <section className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-xl font-bold tracking-tight text-slate-900">
              Shop by category
            </h2>
            <Link
              href="/products"
              className="inline-flex items-center gap-1 text-sm font-medium text-indigo-600 hover:text-indigo-700"
            >
              All products <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {data.featured_categories.map((cat) => (
              <Link
                key={cat.id}
                href={`/products?category=${cat.slug}`}
                className="group overflow-hidden rounded-xl border border-slate-200 bg-white transition-shadow hover:shadow-md"
              >
                <div className="aspect-[16/9] overflow-hidden bg-slate-100">
                  <img
                    src={`/images/products/${cat.slug}.svg`}
                    alt={cat.name}
                    className="h-full w-full object-cover transition-transform group-hover:scale-105"
                  />
                </div>
                <div className="p-3">
                  <div className="text-sm font-semibold text-slate-900 group-hover:text-indigo-600">
                    {cat.name}
                  </div>
                  <div className="text-xs text-slate-500">
                    {cat.product_count} products
                  </div>
                </div>
              </Link>
            ))}
          </div>
        </section>
      )}

      {/* Recommended For You */}
      <RecommendationRow
        title={user ? "Recommended for you" : "Popular picks to get started"}
        subtitle={
          data?.recommended_for_you.is_cold_start
            ? "Cold-start fallback blending catalog popularity and freshness until you browse."
            : "Hybrid blend of content similarity, co-occurrence, popularity, and recency."
        }
        data={data?.recommended_for_you}
        loading={isLoading}
        viewAllHref="/products"
      />

      {/* Trending */}
      <RecommendationRow
        title="Trending now"
        subtitle="Time-decayed recent shopper views, clicks, carts, and orders."
        data={data?.trending}
        loading={isLoading}
      />

      {/* Best Selling */}
      <RecommendationRow
        title="Best-selling products"
        subtitle="Top items ranked by completed demo orders."
        data={data?.best_selling}
        loading={isLoading}
      />

      {/* Recently Viewed */}
      {data && data.recently_viewed.length > 0 && (
        <section className="space-y-4">
          <div className="flex items-center gap-2">
            <Sparkles className="h-5 w-5 text-indigo-600" />
            <h2 className="text-xl font-bold tracking-tight text-slate-900">
              Recently viewed
            </h2>
          </div>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {data.recently_viewed.slice(0, 4).map((p) => (
              <ProductCard key={p.id} product={p} />
            ))}
          </div>
        </section>
      )}

      {/* Featured Brands */}
      {data && data.featured_brands.length > 0 && (
        <section className="space-y-4">
          <h2 className="text-xl font-bold tracking-tight text-slate-900">
            Featured brands
          </h2>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-6">
            {data.featured_brands.map((brand) => (
              <Link
                key={brand.id}
                href={`/products?brand=${brand.slug}`}
                className="flex flex-col items-center justify-center rounded-xl border border-slate-200 bg-white px-4 py-5 text-center transition-colors hover:border-indigo-300 hover:bg-indigo-50/40"
              >
                <span className="text-sm font-semibold text-slate-900">
                  {brand.name}
                </span>
                <span className="mt-1 text-xs text-slate-500">
                  {brand.product_count} items
                </span>
              </Link>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
