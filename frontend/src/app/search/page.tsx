"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Search as SearchIcon } from "lucide-react";
import { api } from "@/services/api";
import { ProductCard } from "@/components/product-card";
import { Badge, Button, Input, Skeleton } from "@/components/ui/primitives";

function SearchContent() {
  const sp = useSearchParams();
  const initialQ = sp.get("q") || "";
  const [inputVal, setInputVal] = useState(initialQ);
  const [query, setQuery] = useState(initialQ);
  const [mode, setMode] = useState<"hybrid" | "keyword" | "semantic">("hybrid");
  const [category, setCategory] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [sort, setSort] = useState("relevance");

  useEffect(() => {
    const paramQ = sp.get("q") || "";
    if (paramQ !== query) {
      setInputVal(paramQ);
      setQuery(paramQ);
    }
  }, [sp]);

  const { data: categories } = useQuery({
    queryKey: ["categories"],
    queryFn: api.getCategories,
  });

  const { data, isLoading } = useQuery({
    queryKey: ["search", query, mode, category, maxPrice, sort],
    queryFn: () =>
      api.search({
        q: query,
        mode,
        category: category || undefined,
        max_price: maxPrice ? Number(maxPrice) : undefined,
        sort,
        page_size: 16,
      }),
  });

  const onSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setQuery(inputVal.trim());
    if (inputVal.trim()) {
      void api.trackEvent({
        event_type: "search",
        metadata: { query: inputVal.trim(), mode },
      });
    }
  };

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          Hybrid Product Search
        </h1>
        <p className="mt-1 text-sm text-slate-500">
          Combine keyword matching with 384-d semantic vector retrieval.
        </p>

        <form onSubmit={onSubmit} className="mt-4 flex flex-wrap gap-3">
          <div className="relative flex-1 min-w-[240px]">
            <SearchIcon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <Input
              value={inputVal}
              onChange={(e) => setInputVal(e.target.value)}
              placeholder="e.g., wireless noise cancelling headphones, portable coffee brewer..."
              className="pl-9"
            />
          </div>
          <Button type="submit">Search</Button>
        </form>

        <div className="mt-4 flex flex-wrap items-center gap-3">
          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-1 text-xs font-medium">
            {(["hybrid", "keyword", "semantic"] as const).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => setMode(m)}
                className={
                  mode === m
                    ? "rounded-md bg-white px-3 py-1.5 text-slate-900 shadow-sm capitalize"
                    : "rounded-md px-3 py-1.5 text-slate-600 hover:text-slate-900 capitalize"
                }
              >
                {m}
              </button>
            ))}
          </div>

          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="h-9 rounded-lg border border-slate-300 bg-white px-2.5 text-xs"
          >
            <option value="">All categories</option>
            {categories?.map((c) => (
              <option key={c.id} value={c.slug}>{c.name}</option>
            ))}
          </select>

          <Input
            type="number"
            min={0}
            placeholder="Max $"
            value={maxPrice}
            onChange={(e) => setMaxPrice(e.target.value)}
            className="h-9 w-28 text-xs"
          />

          <select
            value={sort}
            onChange={(e) => setSort(e.target.value)}
            className="h-9 rounded-lg border border-slate-300 bg-white px-2.5 text-xs"
          >
            <option value="relevance">Sort: Relevance</option>
            <option value="price_asc">Price: Low to High</option>
            <option value="price_desc">Price: High to Low</option>
            <option value="rating">Rating</option>
          </select>
        </div>

        {data?.suggestions && data.suggestions.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-slate-500">
            <span>Suggestions:</span>
            {data.suggestions.map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => {
                  setInputVal(s);
                  setQuery(s);
                }}
                className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-slate-700 hover:border-indigo-300 hover:text-indigo-700"
              >
                {s}
              </button>
            ))}
          </div>
        )}
      </div>

      {data && (
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
          <span>
            Showing <strong>{data.items.length}</strong> of <strong>{data.total}</strong>{" "}
            results ({data.latency_ms.toFixed(1)} ms, mode: <code>{data.mode}</code>)
          </span>
          {data.embedding_is_fallback && (
            <Badge variant="amber">
              Deterministic hash vectorizer fallback active
            </Badge>
          )}
        </div>
      )}

      {isLoading ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-72 w-full" />
          ))}
        </div>
      ) : !data || data.items.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-12 text-center">
          <p className="text-sm font-medium text-slate-700">
            No matching products found for &ldquo;{query}&rdquo;.
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Try switching to Hybrid or Semantic mode, or clearing your filters.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {data.items.map((item) => (
            <ProductCard
              key={item.product.id}
              product={item.product}
              badgeText={query ? `${Math.round(item.relevance_score * 100)}% match` : undefined}
              explanation={
                query
                  ? `Match: ${item.match_reason} (kw ${item.keyword_score.toFixed(2)}, sem ${item.semantic_score.toFixed(2)})`
                  : undefined
              }
            />
          ))}
        </div>
      )}
    </div>
  );
}

export default function SearchPage() {
  return (
    <Suspense fallback={<div className="py-12 text-center text-sm text-slate-500">Loading search...</div>}>
      <SearchContent />
    </Suspense>
  );
}
