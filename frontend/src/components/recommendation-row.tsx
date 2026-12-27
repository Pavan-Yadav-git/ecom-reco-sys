"use client";

import React from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { ProductCard } from "@/components/product-card";
import { Badge, Skeleton } from "@/components/ui/primitives";
import type { RecommendationResponse } from "@/types";

export function RecommendationRow({
  title,
  subtitle,
  data,
  loading,
  viewAllHref,
  showAssociationMetrics = false,
}: {
  title: string;
  subtitle?: string;
  data?: RecommendationResponse;
  loading?: boolean;
  viewAllHref?: string;
  showAssociationMetrics?: boolean;
}) {
  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <div className="flex items-center gap-2.5">
            <h2 className="text-xl font-bold tracking-tight text-slate-900">
              {title}
            </h2>
            {data?.strategy && (
              <Badge variant="default" className="font-mono text-[10px]">
                {data.strategy}
              </Badge>
            )}
          </div>
          {subtitle && (
            <p className="mt-0.5 text-sm text-slate-500">{subtitle}</p>
          )}
        </div>
        {viewAllHref && (
          <Link
            href={viewAllHref}
            className="inline-flex items-center gap-1 text-sm font-medium text-indigo-600 hover:text-indigo-700"
          >
            View all <ArrowRight className="h-4 w-4" />
          </Link>
        )}
      </div>

      {loading ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="space-y-2.5 rounded-xl border border-slate-200 bg-white p-3">
              <Skeleton className="aspect-[4/3] w-full" />
              <Skeleton className="h-4 w-2/3" />
              <Skeleton className="h-4 w-full" />
              <Skeleton className="h-8 w-1/3" />
            </div>
          ))}
        </div>
      ) : !data || data.items.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
          No recommendations available for this section yet.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {data.items.map((item) => {
            const badge =
              showAssociationMetrics && item.association_metrics
                ? `Lift ${item.association_metrics.lift.toFixed(1)}x`
                : undefined;
            return (
              <ProductCard
                key={`${data.recommendation_id}-${item.product.id}`}
                product={item.product}
                explanation={item.explanation}
                recommendationRequestId={data.recommendation_id}
                badgeText={badge}
              />
            );
          })}
        </div>
      )}
    </section>
  );
}
