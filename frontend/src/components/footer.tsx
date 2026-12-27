import React from "react";
import Link from "next/link";
import { Layers } from "lucide-react";

export function Footer() {
  return (
    <footer className="mt-16 border-t border-slate-200 bg-white">
      <div className="mx-auto grid max-w-7xl gap-8 px-4 py-12 sm:px-6 md:grid-cols-4 lg:px-8">
        <div className="md:col-span-2">
          <div className="flex items-center gap-2">
            <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-slate-900 text-white">
              <Layers className="h-4 w-4" />
            </span>
            <span className="text-sm font-bold text-slate-900">ecom-reco-sys</span>
          </div>
          <p className="mt-3 max-w-md text-sm text-slate-600">
            Hybrid e-commerce recommendation storefront using pretrained{" "}
            <code>all-MiniLM-L6-v2</code> embeddings (384-d), pgvector, Redis caching,
            and deterministic ranking.
          </p>
        </div>
        <div>
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Storefront
          </h3>
          <ul className="mt-3 space-y-2 text-sm text-slate-600">
            <li><Link href="/products" className="hover:text-slate-900">All Products</Link></li>
            <li><Link href="/search" className="hover:text-slate-900">Hybrid Search</Link></li>
            <li><Link href="/wishlist" className="hover:text-slate-900">Wishlist</Link></li>
            <li><Link href="/orders" className="hover:text-slate-900">Order History</Link></li>
          </ul>
        </div>
        <div>
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Platform
          </h3>
          <ul className="mt-3 space-y-2 text-sm text-slate-600">
            <li><Link href="/admin" className="hover:text-slate-900">Admin Dashboard</Link></li>
            <li><Link href="/profile" className="hover:text-slate-900">Account & Preferences</Link></li>
            <li><a href="http://localhost:8000/docs" target="_blank" rel="noreferrer" className="hover:text-slate-900">OpenAPI Docs</a></li>
          </ul>
        </div>
      </div>
      <div className="border-t border-slate-100 py-4 text-center text-xs text-slate-500">
        ecom-reco-sys · Demo storefront (no real payment processing)
      </div>
    </footer>
  );
}
