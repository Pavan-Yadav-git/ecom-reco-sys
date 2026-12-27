"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/services/api";
import { useAuth } from "@/components/providers";
import { ProductCard } from "@/components/product-card";
import { Badge, Button, Card, Input } from "@/components/ui/primitives";

export default function ProfilePage() {
  const { user, toast, refreshUser } = useAuth();
  const qc = useQueryClient();
  const [fullName, setFullName] = useState(user?.full_name || "");
  const [selectedCats, setSelectedCats] = useState<string[]>([]);
  const [priceSens, setPriceSens] = useState<"low" | "medium" | "high">("medium");

  const { data: categories } = useQuery({
    queryKey: ["categories"],
    queryFn: api.getCategories,
  });
  const { data: prefs } = useQuery({
    queryKey: ["preferences", user?.id],
    queryFn: api.getPreferences,
    enabled: Boolean(user),
  });
  const { data: recentlyViewed } = useQuery({
    queryKey: ["recently-viewed", user?.id],
    queryFn: () => api.getRecentlyViewed(4),
    enabled: Boolean(user),
  });

  useEffect(() => {
    if (user) setFullName(user.full_name);
  }, [user]);

  useEffect(() => {
    if (prefs) {
      setSelectedCats(prefs.preferred_categories || []);
      setPriceSens(prefs.price_sensitivity || "medium");
    }
  }, [prefs]);

  if (!user) {
    return (
      <Card className="mx-auto max-w-md p-10 text-center">
        <h1 className="text-lg font-semibold text-slate-900">Sign in to manage your account</h1>
        <Link href="/auth/login" className="mt-5 inline-flex rounded-lg bg-slate-900 px-5 py-2.5 text-sm font-medium text-white hover:bg-indigo-600">
          Sign in
        </Link>
      </Card>
    );
  }

  const toggleCat = (slug: string) => {
    setSelectedCats((prev) =>
      prev.includes(slug) ? prev.filter((s) => s !== slug) : [...prev, slug]
    );
  };

  const saveAll = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.updateProfile(fullName);
      await api.updatePreferences({
        preferred_categories: selectedCats,
        price_sensitivity: priceSens,
      });
      await refreshUser();
      await qc.invalidateQueries({ queryKey: ["home-recommendations"] });
      toast("Profile & recommendation preferences saved", "success");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Save failed", "error");
    }
  };

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Account Profile</h1>
          <p className="text-sm text-slate-500">
            {user.email} · <Badge variant="indigo">{user.role}</Badge>
          </p>
        </div>
        <div className="flex gap-2">
          <Link href="/orders" className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50">
            Order history
          </Link>
          <Link href="/wishlist" className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50">
            Wishlist
          </Link>
        </div>
      </div>

      <Card className="p-6">
        <form onSubmit={saveAll} className="space-y-5">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">Full Name</label>
              <Input value={fullName} onChange={(e) => setFullName(e.target.value)} required />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">Price Sensitivity</label>
              <select
                value={priceSens}
                onChange={(e) => setPriceSens(e.target.value as "low" | "medium" | "high")}
                className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
              >
                <option value="low">Low (prefer premium options)</option>
                <option value="medium">Medium (balanced value)</option>
                <option value="high">High (prefer deals &amp; budget)</option>
              </select>
            </div>
          </div>

          <div>
            <label className="mb-2 block text-xs font-medium text-slate-600">
              Preferred Categories (boosted inside hybrid recommendations)
            </label>
            <div className="flex flex-wrap gap-2">
              {categories?.map((cat) => {
                const active = selectedCats.includes(cat.slug);
                return (
                  <button
                    key={cat.id}
                    type="button"
                    onClick={() => toggleCat(cat.slug)}
                    className={
                      active
                        ? "rounded-full border border-indigo-600 bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white"
                        : "rounded-full border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    }
                  >
                    {cat.name}
                  </button>
                );
              })}
            </div>
          </div>

          <Button type="submit">Save preferences</Button>
        </form>
      </Card>

      {recentlyViewed && recentlyViewed.length > 0 && (
        <section className="space-y-4">
          <h2 className="text-xl font-bold tracking-tight text-slate-900">Recently viewed</h2>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {recentlyViewed.map((p) => (
              <ProductCard key={p.id} product={p} />
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
