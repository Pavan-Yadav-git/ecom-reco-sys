"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Activity,
  Cpu,
  FlaskConical,
  Package,
  RefreshCw,
  ShieldAlert,
  Sliders,
} from "lucide-react";
import { api } from "@/services/api";
import { useAuth } from "@/components/providers";
import { formatPrice } from "@/lib/utils";
import { Badge, Button, Card, Input } from "@/components/ui/primitives";
import type { RecommendationConfig } from "@/types";

export default function AdminDashboardPage() {
  const { user, isAdmin, loading, toast } = useAuth();
  const qc = useQueryClient();
  const [tab, setTab] = useState<"overview" | "reco" | "models" | "catalog" | "config">("overview");
  const [evalResult, setEvalResult] = useState<Record<string, unknown> | null>(null);
  const [busyAction, setBusyAction] = useState(false);

  // Config form state
  const [cfgForm, setCfgForm] = useState<Partial<RecommendationConfig>>({});

  // Add product state
  const [newSku, setNewSku] = useState("");
  const [newTitle, setNewTitle] = useState("");
  const [newDesc, setNewDesc] = useState("");
  const [newPrice, setNewPrice] = useState("99");
  const [newStock, setNewStock] = useState("25");
  const [newCatId, setNewCatId] = useState("");
  const [newBrandId, setNewBrandId] = useState("");

  const { data: overview } = useQuery({
    queryKey: ["admin-overview"],
    queryFn: api.getOverviewAnalytics,
    enabled: isAdmin,
  });
  const { data: recoStats } = useQuery({
    queryKey: ["admin-reco"],
    queryFn: api.getRecoAnalytics,
    enabled: isAdmin,
  });
  const { data: userStats } = useQuery({
    queryKey: ["admin-users"],
    queryFn: api.getUserAnalytics,
    enabled: isAdmin,
  });
  const { data: modelStats } = useQuery({
    queryKey: ["admin-models"],
    queryFn: api.getModelMonitoring,
    enabled: isAdmin,
  });
  const { data: configData } = useQuery({
    queryKey: ["admin-config"],
    queryFn: api.getRecoConfig,
    enabled: isAdmin,
  });
  const { data: products } = useQuery({
    queryKey: ["admin-products"],
    queryFn: () => api.getProducts({ page: 1, page_size: 40, include_inactive: true }),
    enabled: isAdmin && tab === "catalog",
  });
  const { data: categories } = useQuery({
    queryKey: ["categories"],
    queryFn: api.getCategories,
    enabled: isAdmin,
  });
  const { data: brands } = useQuery({
    queryKey: ["brands"],
    queryFn: () => api.getBrands(false),
    enabled: isAdmin,
  });

  useEffect(() => {
    if (configData) setCfgForm(configData);
  }, [configData]);

  if (loading) {
    return <div className="py-16 text-center text-sm text-slate-500">Checking permissions...</div>;
  }

  if (!user || !isAdmin) {
    return (
      <Card className="mx-auto max-w-md p-10 text-center">
        <ShieldAlert className="mx-auto h-10 w-10 text-rose-500" />
        <h1 className="mt-3 text-lg font-semibold text-slate-900">Administrator access required</h1>
        <p className="mt-1 text-sm text-slate-500">
          Sign in with an admin account to view analytics, model monitoring, and catalog controls.
        </p>
        <Link href="/auth/login" className="mt-5 inline-flex rounded-lg bg-slate-900 px-5 py-2.5 text-sm font-medium text-white hover:bg-indigo-600">
          Sign in as Admin
        </Link>
      </Card>
    );
  }

  const handleSaveConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusyAction(true);
    try {
      await api.updateRecoConfig({
        content_weight: Number(cfgForm.content_weight),
        popularity_weight: Number(cfgForm.popularity_weight),
        cooccurrence_weight: Number(cfgForm.cooccurrence_weight),
        recency_weight: Number(cfgForm.recency_weight),
        similarity_threshold: Number(cfgForm.similarity_threshold),
        category_diversity: Number(cfgForm.category_diversity),
        default_limit: Number(cfgForm.default_limit),
        cache_ttl_seconds: Number(cfgForm.cache_ttl_seconds),
      });
      await qc.invalidateQueries({ queryKey: ["admin-config"] });
      toast("Recommendation weights saved & cache invalidated", "success");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to save config", "error");
    } finally {
      setBusyAction(false);
    }
  };

  const handleSyncEmbeddings = async () => {
    setBusyAction(true);
    try {
      const res = await api.syncEmbeddings(false);
      await qc.invalidateQueries({ queryKey: ["admin-models"] });
      toast(`Embeddings synced: ${res.generated} generated, ${res.skipped} skipped`, "success");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Sync failed", "error");
    } finally {
      setBusyAction(false);
    }
  };

  const handleRunEval = async () => {
    setBusyAction(true);
    try {
      const report = await api.runEvaluation(10);
      setEvalResult(report);
      toast("Chronological offline evaluation finished", "success");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Evaluation failed", "error");
    } finally {
      setBusyAction(false);
    }
  };

  const handleCreateProduct = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.createProduct({
        sku: newSku,
        title: newTitle,
        description: newDesc,
        price: Number(newPrice),
        stock_quantity: Number(newStock),
        category_id: Number(newCatId || categories?.[0]?.id),
        brand_id: Number(newBrandId || brands?.[0]?.id),
        tags: [],
      });
      setNewSku("");
      setNewTitle("");
      setNewDesc("");
      await qc.invalidateQueries({ queryKey: ["admin-products"] });
      await qc.invalidateQueries({ queryKey: ["admin-overview"] });
      toast("Product created; background embedding queued", "success");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Create failed", "error");
    }
  };

  const ov = (overview || {}) as Record<string, unknown>;
  const rs = (recoStats || {}) as Record<string, unknown>;
  const us = (userStats || {}) as Record<string, unknown>;
  const ms = (modelStats || {}) as Record<string, unknown>;
  const embSvc = (ms.embedding_service || {}) as Record<string, unknown>;
  const embCov = (ms.embeddings_coverage || {}) as Record<string, unknown>;
  const runtime = (ms.runtime_metrics || {}) as Record<string, unknown>;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Admin Dashboard
          </h1>
          <p className="text-sm text-slate-500">
            Live database metrics, recommendation analytics, model monitoring, and catalog controls.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" disabled={busyAction} onClick={() => void handleSyncEmbeddings()}>
            <RefreshCw className="h-3.5 w-3.5" /> Sync Embeddings
          </Button>
          <Button variant="secondary" size="sm" disabled={busyAction} onClick={() => void handleRunEval()}>
            <FlaskConical className="h-3.5 w-3.5" /> Run Evaluation
          </Button>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-2">
        {[
          { id: "overview", label: "Overview", icon: Activity },
          { id: "reco", label: "Recommendations", icon: FlaskConical },
          { id: "models", label: "Model Monitoring", icon: Cpu },
          { id: "catalog", label: "Catalog CRUD", icon: Package },
          { id: "config", label: "Engine Config", icon: Sliders },
        ].map((t) => {
          const Icon = t.icon;
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              onClick={() => setTab(t.id as typeof tab)}
              className={
                active
                  ? "inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white"
                  : "inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100"
              }
            >
              <Icon className="h-3.5 w-3.5" /> {t.label}
            </button>
          );
        })}
      </div>

      {tab === "overview" && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            {[
              { label: "Total Customers", val: String(ov.total_customers ?? 0) },
              { label: "Active Products", val: `${ov.active_products ?? 0} / ${ov.total_products ?? 0}` },
              { label: "Demo Orders", val: String(ov.total_orders ?? 0) },
              { label: "Demo Revenue", val: formatPrice(Number(ov.total_demo_revenue ?? 0)) },
              { label: "Reco Requests", val: String(ov.total_recommendation_requests ?? 0) },
              { label: "Reco Impressions", val: String(ov.total_recommendation_impressions ?? 0) },
              { label: "Attributed Clicks", val: String(ov.total_recommendation_clicks ?? 0) },
              { label: "Active Users (30d)", val: String(ov.active_users_30d ?? 0) },
            ].map((kpi) => (
              <Card key={kpi.label} className="p-4">
                <div className="text-xs font-medium text-slate-500">{kpi.label}</div>
                <div className="mt-1 text-2xl font-bold text-slate-900">{kpi.val}</div>
              </Card>
            ))}
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <Card className="p-5">
              <h2 className="text-sm font-semibold text-slate-900">Daily Demo Revenue</h2>
              <div className="mt-4 h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={(ov.order_trend as Array<Record<string, unknown>>) || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="revenue" fill="#4f46e5" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card className="p-5">
              <h2 className="text-sm font-semibold text-slate-900">Most Viewed Categories</h2>
              <div className="mt-4 h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={(us.most_viewed_categories as Array<Record<string, unknown>>) || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="category" tick={{ fontSize: 10 }} interval={0} angle={-18} textAnchor="end" height={60} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="views" fill="#0f172a" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </div>
        </div>
      )}

      {tab === "reco" && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <Card className="p-4">
              <div className="text-xs text-slate-500">Impressions</div>
              <div className="mt-1 text-2xl font-bold">{String(rs.impressions ?? 0)}</div>
            </Card>
            <Card className="p-4">
              <div className="text-xs text-slate-500">Attributed Clicks</div>
              <div className="mt-1 text-2xl font-bold">{String(rs.clicks ?? 0)}</div>
            </Card>
            <Card className="p-4">
              <div className="text-xs text-slate-500">CTR</div>
              <div className="mt-1 text-2xl font-bold">
                {rs.ctr === null || rs.ctr === undefined
                  ? "N/A"
                  : `${(Number(rs.ctr) * 100).toFixed(2)}%`}
              </div>
            </Card>
            <Card className="p-4">
              <div className="text-xs text-slate-500">Conversion Rate</div>
              <div className="mt-1 text-2xl font-bold">
                {rs.conversion_rate === null || rs.conversion_rate === undefined
                  ? "N/A"
                  : `${(Number(rs.conversion_rate) * 100).toFixed(2)}%`}
              </div>
            </Card>
          </div>

          <Card className="p-5">
            <h2 className="text-sm font-semibold text-slate-900">Strategy Usage &amp; Latency</h2>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-200 text-xs text-slate-500">
                  <tr>
                    <th className="py-2">Strategy</th>
                    <th className="py-2">Requests</th>
                    <th className="py-2">Avg Latency (ms)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {((rs.strategies as Array<Record<string, unknown>>) || []).map((s) => (
                    <tr key={String(s.strategy)}>
                      <td className="py-2 font-mono text-xs">{String(s.strategy)}</td>
                      <td className="py-2">{String(s.requests)}</td>
                      <td className="py-2">{String(s.avg_latency_ms)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          {evalResult && (
            <Card className="p-5">
              <h2 className="text-sm font-semibold text-slate-900">
                Offline Chronological Evaluation (K={String(evalResult.k)})
              </h2>
              <pre className="mt-3 max-h-80 overflow-auto rounded-lg bg-slate-900 p-4 text-xs text-slate-100">
                {JSON.stringify(evalResult, null, 2)}
              </pre>
            </Card>
          )}
        </div>
      )}

      {tab === "models" && (
        <div className="grid gap-6 md:grid-cols-2">
          <Card className="space-y-3 p-5">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-900">Embedding Model Status</h2>
              <Badge variant={embSvc.is_fallback ? "amber" : "green"}>
                {embSvc.is_fallback ? "Fallback Active" : "Pretrained Ready"}
              </Badge>
            </div>
            <dl className="space-y-2 text-sm">
              <div className="flex justify-between"><dt className="text-slate-500">Configured</dt><dd className="font-mono text-xs">{String(embSvc.configured_model || "—")}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-500">Active Model</dt><dd className="font-mono text-xs">{String(embSvc.active_model || "—")}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-500">Dimension</dt><dd>{String(embSvc.dimension ?? 384)}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-500">Coverage</dt><dd>{String(embCov.embedded_products ?? 0)} / {String(embCov.total_products ?? 0)} ({(Number(embCov.coverage_ratio ?? 0) * 100).toFixed(0)}%)</dd></div>
              <div className="flex justify-between"><dt className="text-slate-500">Load Time</dt><dd>{embSvc.load_time_ms ? `${embSvc.load_time_ms} ms` : "Lazy (not loaded yet)"}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-500">LLM Enabled</dt><dd className="font-semibold text-slate-800">No (Disabled)</dd></div>
            </dl>
          </Card>

          <Card className="space-y-3 p-5">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-900">Runtime &amp; Cache Metrics</h2>
              <Badge variant={ms.cache_status === "connected" ? "green" : "amber"}>
                Redis: {String(ms.cache_status || "unknown")}
              </Badge>
            </div>
            <dl className="space-y-2 text-sm">
              <div className="flex justify-between"><dt className="text-slate-500">HTTP Requests</dt><dd>{String(runtime.http_requests_total ?? 0)}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-500">Error Rate</dt><dd>{(Number(runtime.error_rate ?? 0) * 100).toFixed(2)}%</dd></div>
              <div className="flex justify-between"><dt className="text-slate-500">Avg API Latency</dt><dd>{String(runtime.avg_api_latency_ms ?? 0)} ms</dd></div>
              <div className="flex justify-between"><dt className="text-slate-500">Avg Reco Latency</dt><dd>{String(runtime.avg_recommendation_latency_ms ?? 0)} ms</dd></div>
              <div className="flex justify-between"><dt className="text-slate-500">Cache Hit Rate</dt><dd>{(Number(runtime.cache_hit_rate ?? 0) * 100).toFixed(1)}%</dd></div>
              <div className="flex justify-between"><dt className="text-slate-500">Fallback Reads</dt><dd>{String(runtime.cache_fallbacks ?? 0)}</dd></div>
            </dl>
          </Card>
        </div>
      )}

      {tab === "catalog" && (
        <div className="space-y-6">
          <Card className="p-5">
            <h2 className="text-sm font-semibold text-slate-900">Add Product</h2>
            <form onSubmit={handleCreateProduct} className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <Input placeholder="SKU (e.g. ERS-9001)" value={newSku} onChange={(e) => setNewSku(e.target.value)} required />
              <Input placeholder="Product Title" value={newTitle} onChange={(e) => setNewTitle(e.target.value)} required />
              <Input placeholder="Price ($)" type="number" min="1" step="0.01" value={newPrice} onChange={(e) => setNewPrice(e.target.value)} required />
              <Input placeholder="Stock" type="number" min="0" value={newStock} onChange={(e) => setNewStock(e.target.value)} required />
              <select value={newCatId} onChange={(e) => setNewCatId(e.target.value)} className="h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm">
                {categories?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
              <select value={newBrandId} onChange={(e) => setNewBrandId(e.target.value)} className="h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm">
                {brands?.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
              </select>
              <Input placeholder="Description" value={newDesc} onChange={(e) => setNewDesc(e.target.value)} required className="sm:col-span-2" />
              <Button type="submit">Create product</Button>
            </form>
          </Card>

          <Card className="overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-200 bg-slate-50 text-xs text-slate-500">
                  <tr>
                    <th className="px-4 py-2.5">SKU</th>
                    <th className="px-4 py-2.5">Product</th>
                    <th className="px-4 py-2.5">Price</th>
                    <th className="px-4 py-2.5">Stock</th>
                    <th className="px-4 py-2.5">Status</th>
                    <th className="px-4 py-2.5 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {products?.items.map((p) => (
                    <tr key={p.id}>
                      <td className="px-4 py-2.5 font-mono text-xs">{p.sku}</td>
                      <td className="px-4 py-2.5 font-medium text-slate-900">{p.title}</td>
                      <td className="px-4 py-2.5">{formatPrice(p.final_price)}</td>
                      <td className="px-4 py-2.5">{p.stock_quantity}</td>
                      <td className="px-4 py-2.5">
                        <Badge variant={p.is_active ? "green" : "rose"}>
                          {p.is_active ? "active" : "inactive"}
                        </Badge>
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        {p.is_active && (
                          <button
                            type="button"
                            onClick={async () => {
                              await api.deleteProduct(p.id);
                              await qc.invalidateQueries({ queryKey: ["admin-products"] });
                              toast("Product deactivated", "info");
                            }}
                            className="text-xs font-medium text-rose-600 hover:underline"
                          >
                            Deactivate
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}

      {tab === "config" && (
        <Card className="p-6">
          <h2 className="text-sm font-semibold text-slate-900">
            Live Hybrid Recommendation Parameters
          </h2>
          <p className="mt-1 text-xs text-slate-500">
            Updates take effect immediately and invalidate cached recommendation responses.
          </p>
          <form onSubmit={handleSaveConfig} className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {[
              { key: "content_weight", label: "Content Similarity Weight (0-1)" },
              { key: "popularity_weight", label: "Popularity Weight (0-1)" },
              { key: "cooccurrence_weight", label: "Co-occurrence Weight (0-1)" },
              { key: "recency_weight", label: "Recency Weight (0-1)" },
              { key: "similarity_threshold", label: "Similarity Threshold (0-1)" },
              { key: "category_diversity", label: "Category Diversity (0-1)" },
              { key: "default_limit", label: "Default Limit (1-50)" },
              { key: "cache_ttl_seconds", label: "Cache TTL (seconds)" },
            ].map((field) => (
              <div key={field.key}>
                <label className="mb-1 block text-xs font-medium text-slate-600">
                  {field.label}
                </label>
                <Input
                  type="number"
                  step={field.key.includes("limit") || field.key.includes("ttl") ? "1" : "0.05"}
                  value={String(cfgForm[field.key as keyof RecommendationConfig] ?? "")}
                  onChange={(e) =>
                    setCfgForm((prev) => ({ ...prev, [field.key]: e.target.value }))
                  }
                />
              </div>
            ))}
            <div className="sm:col-span-2 lg:col-span-4">
              <Button type="submit" disabled={busyAction}>
                Save live configuration
              </Button>
            </div>
          </form>
        </Card>
      )}
    </div>
  );
}
