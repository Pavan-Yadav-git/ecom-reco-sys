"use client";

import React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Package } from "lucide-react";
import { api } from "@/services/api";
import { useAuth } from "@/components/providers";
import { formatPrice } from "@/lib/utils";
import { Badge, Card } from "@/components/ui/primitives";

export default function OrdersPage() {
  const { user } = useAuth();
  const { data: orders, isLoading } = useQuery({
    queryKey: ["orders", user?.id],
    queryFn: api.getOrders,
    enabled: Boolean(user),
  });

  if (!user) {
    return (
      <Card className="mx-auto max-w-md p-10 text-center">
        <Package className="mx-auto h-10 w-10 text-slate-400" />
        <h1 className="mt-3 text-lg font-semibold text-slate-900">Sign in to view orders</h1>
        <Link href="/auth/login" className="mt-5 inline-flex rounded-lg bg-slate-900 px-5 py-2.5 text-sm font-medium text-white hover:bg-indigo-600">
          Sign in
        </Link>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Order History</h1>
        <p className="text-sm text-slate-500">All orders shown here are simulated demo transactions.</p>
      </div>

      {isLoading ? (
        <div className="py-12 text-center text-sm text-slate-500">Loading orders...</div>
      ) : !orders || orders.length === 0 ? (
        <Card className="p-12 text-center">
          <p className="text-sm text-slate-600">No orders placed yet.</p>
          <Link href="/products" className="mt-4 inline-flex rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-600">
            Start shopping
          </Link>
        </Card>
      ) : (
        <div className="space-y-4">
          {orders.map((order) => (
            <Card key={order.id} className="overflow-hidden">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 bg-slate-50 px-5 py-3 text-sm">
                <div className="flex items-center gap-3">
                  <span className="font-mono font-semibold text-slate-900">
                    {order.order_number}
                  </span>
                  <Badge variant="green">{order.status}</Badge>
                  {order.is_demo && <Badge variant="amber">Demo</Badge>}
                </div>
                <div className="text-xs text-slate-500">
                  {new Date(order.created_at).toLocaleString()}
                </div>
              </div>
              <div className="divide-y divide-slate-100 px-5">
                {order.items.map((item) => (
                  <div key={item.id} className="flex items-center justify-between gap-4 py-3 text-sm">
                    <div className="flex items-center gap-3">
                      {item.primary_image && (
                        <img src={item.primary_image} alt={item.product_title} className="h-12 w-14 rounded bg-slate-100 object-cover" />
                      )}
                      <div>
                        <Link href={`/products/${item.product_slug}`} className="font-medium text-slate-900 hover:text-indigo-600">
                          {item.product_title}
                        </Link>
                        <div className="text-xs text-slate-500">
                          Qty {item.quantity} × {formatPrice(item.unit_price)}
                          {item.discount_percent > 0 && ` (-${Math.round(item.discount_percent)}%)`}
                        </div>
                      </div>
                    </div>
                    <div className="font-semibold text-slate-900">{formatPrice(item.line_total)}</div>
                  </div>
                ))}
              </div>
              <div className="flex items-center justify-between border-t border-slate-100 bg-slate-50/50 px-5 py-3 text-sm font-bold text-slate-900">
                <span>Order Total</span>
                <span>{formatPrice(order.total_amount)}</span>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
