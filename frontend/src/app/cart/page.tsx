"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ShoppingBag, Trash2 } from "lucide-react";
import { api } from "@/services/api";
import { useAuth } from "@/components/providers";
import { formatPrice } from "@/lib/utils";
import { Badge, Button, Card, Input } from "@/components/ui/primitives";

export default function CartPage() {
  const router = useRouter();
  const qc = useQueryClient();
  const { user, toast, refreshCartCount } = useAuth();
  const [address, setAddress] = useState("123 Demo Commerce Way, Sample City");
  const [checkingOut, setCheckingOut] = useState(false);

  const { data: cart, isLoading } = useQuery({
    queryKey: ["cart", user?.id],
    queryFn: api.getCart,
    enabled: Boolean(user),
  });

  if (!user) {
    return (
      <Card className="mx-auto max-w-md p-10 text-center">
        <ShoppingBag className="mx-auto h-10 w-10 text-slate-400" />
        <h1 className="mt-3 text-lg font-semibold text-slate-900">Sign in to view your cart</h1>
        <p className="mt-1 text-sm text-slate-500">Your cart persists across sessions when logged in.</p>
        <Link href="/auth/login" className="mt-5 inline-flex rounded-lg bg-slate-900 px-5 py-2.5 text-sm font-medium text-white hover:bg-indigo-600">
          Sign in
        </Link>
      </Card>
    );
  }

  const updateQty = async (productId: number, quantity: number) => {
    try {
      await api.updateCartItem(productId, quantity);
      await qc.invalidateQueries({ queryKey: ["cart"] });
      await refreshCartCount();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Update failed", "error");
    }
  };

  const removeItem = async (productId: number) => {
    try {
      await api.removeCartItem(productId);
      await qc.invalidateQueries({ queryKey: ["cart"] });
      await refreshCartCount();
      toast("Removed item from cart", "info");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Remove failed", "error");
    }
  };

  const handleCheckout = async (e: React.FormEvent) => {
    e.preventDefault();
    setCheckingOut(true);
    try {
      const order = await api.checkout(address);
      await qc.invalidateQueries({ queryKey: ["cart"] });
      await qc.invalidateQueries({ queryKey: ["orders"] });
      await qc.invalidateQueries({ queryKey: ["home-recommendations"] });
      await refreshCartCount();
      toast(`Demo order ${order.order_number} confirmed!`, "success");
      router.push("/orders");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Checkout failed", "error");
    } finally {
      setCheckingOut(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Shopping Cart</h1>
        <p className="text-sm text-slate-500">Demo checkout updates purchase events and recommendation history.</p>
      </div>

      {isLoading ? (
        <div className="py-12 text-center text-sm text-slate-500">Loading cart...</div>
      ) : !cart || cart.items.length === 0 ? (
        <Card className="p-12 text-center">
          <p className="text-sm font-medium text-slate-700">Your cart is empty.</p>
          <Link href="/products" className="mt-4 inline-flex rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-600">
            Browse products
          </Link>
        </Card>
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-3 lg:col-span-2">
            {cart.items.map((item) => (
              <Card key={item.id} className="flex flex-wrap items-center gap-4 p-4">
                <img
                  src={item.product.primary_image || `/images/products/${item.product.category_slug}.svg`}
                  alt={item.product.title}
                  className="h-20 w-24 rounded-lg bg-slate-100 object-cover"
                />
                <div className="min-w-[180px] flex-1">
                  <Link href={`/products/${item.product.slug}`} className="text-sm font-semibold text-slate-900 hover:text-indigo-600">
                    {item.product.title}
                  </Link>
                  <div className="mt-0.5 text-xs text-slate-500">{item.product.brand_name}</div>
                  <div className="mt-1 flex items-center gap-2 text-sm font-medium text-slate-900">
                    {formatPrice(item.final_unit_price)}
                    {item.discount_percent > 0 && (
                      <span className="text-xs text-slate-400 line-through">{formatPrice(item.unit_price)}</span>
                    )}
                  </div>
                </div>
                <div className="flex items-center rounded-lg border border-slate-300">
                  <button
                    type="button"
                    disabled={item.quantity <= 1}
                    onClick={() => void updateQty(item.product_id, item.quantity - 1)}
                    className="px-2.5 py-1 text-slate-600 hover:bg-slate-50 disabled:opacity-40"
                  >
                    -
                  </button>
                  <span className="min-w-[2rem] text-center text-sm font-medium">{item.quantity}</span>
                  <button
                    type="button"
                    onClick={() => void updateQty(item.product_id, item.quantity + 1)}
                    className="px-2.5 py-1 text-slate-600 hover:bg-slate-50"
                  >
                    +
                  </button>
                </div>
                <div className="w-24 text-right text-sm font-bold text-slate-900">
                  {formatPrice(item.line_total)}
                </div>
                <button
                  type="button"
                  onClick={() => void removeItem(item.product_id)}
                  aria-label="Remove item"
                  className="rounded-lg p-2 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </Card>
            ))}
          </div>

          <Card className="h-fit space-y-4 p-5">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-slate-900">Order Summary</h2>
              <Badge variant="amber">Demo Checkout</Badge>
            </div>
            <dl className="space-y-2 border-b border-slate-100 pb-4 text-sm">
              <div className="flex justify-between text-slate-600">
                <dt>Subtotal ({cart.item_count} items)</dt>
                <dd>{formatPrice(cart.subtotal)}</dd>
              </div>
              <div className="flex justify-between text-emerald-700">
                <dt>Discounts</dt>
                <dd>-{formatPrice(cart.discount_total)}</dd>
              </div>
              <div className="flex justify-between text-base font-bold text-slate-900">
                <dt>Total</dt>
                <dd>{formatPrice(cart.total_amount)}</dd>
              </div>
            </dl>
            <form onSubmit={handleCheckout} className="space-y-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600">
                  Demo shipping address
                </label>
                <Input
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  required
                  minLength={5}
                />
              </div>
              <Button type="submit" className="w-full" size="lg" disabled={checkingOut}>
                {checkingOut ? "Processing demo order..." : "Complete demo order"}
              </Button>
              <p className="text-[11px] text-slate-500">
                No real card or payment is charged. This simulates checkout to record
                order history and purchase interactions for recommendations.
              </p>
            </form>
          </Card>
        </div>
      )}
    </div>
  );
}
