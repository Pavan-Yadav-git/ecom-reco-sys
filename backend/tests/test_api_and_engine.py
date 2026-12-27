from __future__ import annotations

import uuid


def test_health_and_metrics(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["service"] == "ecom-reco-sys"
    assert body["llm_enabled"] is False
    assert body["database"]["status"] == "ok"
    assert body["redis"]["status"] == "unavailable_fallback"

    m = client.get("/api/v1/metrics")
    assert m.status_code == 200
    assert "ecom_reco_http_requests_total" in m.text


def test_register_login_refresh_and_unauthorized_admin(client):
    email = f"new-{uuid.uuid4().hex[:8]}@ecomrecosys.com"
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Test Shopper", "password": "StrongPassword!1"},
    )
    assert reg.status_code == 201, reg.text
    tokens = reg.json()
    assert tokens["user"]["role"] == "customer"
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    # Duplicate email rejected
    dup = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Dup", "password": "StrongPassword!1"},
    )
    assert dup.status_code == 409

    # Invalid password rejected
    bad = client.post("/api/v1/auth/login", json={"email": email, "password": "Wrong"})
    assert bad.status_code == 401

    # Refresh token works
    ref = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert ref.status_code == 200
    assert "access_token" in ref.json()

    # Unauthorized admin access blocked with 403
    adm = client.get("/api/v1/analytics/overview", headers=headers)
    assert adm.status_code == 403

    # Unauthenticated admin access blocked with 401
    assert client.get("/api/v1/analytics/overview").status_code == 401


def test_catalog_browse_filter_sort_and_search(client):
    cats = client.get("/api/v1/categories")
    assert cats.status_code == 200
    assert len(cats.json()) >= 8

    prods = client.get("/api/v1/products?page=1&page_size=12&sort=price_asc")
    assert prods.status_code == 200
    data = prods.json()
    assert data["total"] >= 100
    prices = [p["price"] for p in data["items"]]
    assert prices == sorted(prices)

    # Hybrid search
    s = client.get("/api/v1/search?q=noise+cancelling+headphones&mode=hybrid")
    assert s.status_code == 200
    s_body = s.json()
    assert s_body["total"] >= 1
    assert "QuietWave" in s_body["items"][0]["product"]["title"]
    assert s_body["embedding_is_fallback"] is True

    # Keyword search works
    kw = client.get("/api/v1/search?q=kettle&mode=keyword")
    assert kw.status_code == 200
    assert kw.json()["total"] >= 1

    # Semantic search works
    sem = client.get("/api/v1/search?q=portable+coffee+brewer&mode=semantic")
    assert sem.status_code == 200
    assert sem.json()["total"] >= 1


def test_recommendations_cold_start_and_attribution(client, demo_user_headers):
    # Cold-start anonymous home recommendations
    anon_home = client.get("/api/v1/recommendations/home?limit=6")
    assert anon_home.status_code == 200
    anon_body = anon_home.json()
    assert anon_body["recommended_for_you"]["is_cold_start"] is True
    assert len(anon_body["recommended_for_you"]["items"]) == 6
    assert len(anon_body["trending"]["items"]) == 6
    assert len(anon_body["best_selling"]["items"]) == 6

    # Authenticated personalized recommendations
    home = client.get("/api/v1/recommendations/home?limit=6", headers=demo_user_headers)
    assert home.status_code == 200
    rec_block = home.json()["recommended_for_you"]
    rec_id = rec_block["recommendation_id"]
    first_pid = rec_block["items"][0]["product"]["id"]
    assert rec_block["items"][0]["explanation"]

    # Explanations endpoint returns stored breakdown
    exp = client.get(f"/api/v1/recommendations/explanations/{rec_id}")
    assert exp.status_code == 200
    assert len(exp.json()["items"]) == 6

    # Valid attributed click
    clk = client.post(
        "/api/v1/events",
        headers=demo_user_headers,
        json={
            "event_id": f"clk-{uuid.uuid4().hex}",
            "event_type": "recommendation_click",
            "product_id": first_pid,
            "recommendation_request_id": rec_id,
        },
    )
    assert clk.status_code == 201
    assert clk.json()["attributed_click"] is True

    # Idempotent replay returns deduplicated=True
    same_id = f"dedup-{uuid.uuid4().hex}"
    e1 = client.post("/api/v1/events", json={"event_id": same_id, "event_type": "product_view", "product_id": first_pid})
    e2 = client.post("/api/v1/events", json={"event_id": same_id, "event_type": "product_view", "product_id": first_pid})
    assert e1.json()["deduplicated"] is False
    assert e2.json()["deduplicated"] is True

    # Unattributed click (fake request ID) is NOT credited
    fake_clk = client.post(
        "/api/v1/events",
        json={
            "event_type": "recommendation_click",
            "product_id": first_pid,
            "recommendation_request_id": "non-existent-req-id",
        },
    )
    assert fake_clk.status_code == 201
    assert fake_clk.json()["attributed_click"] is False


def test_similar_fbt_and_also_viewed(client):
    res = client.get("/api/v1/products?q=QuietWave+Pro+ANC")
    assert res.status_code == 200
    pid = res.json()["items"][0]["id"]

    sim = client.get(f"/api/v1/recommendations/products/{pid}/similar?limit=6")
    assert sim.status_code == 200
    sim_ids = [it["product"]["id"] for it in sim.json()["items"]]
    assert pid not in sim_ids
    assert len(sim_ids) > 0

    fbt = client.get(f"/api/v1/recommendations/products/{pid}/frequently-bought-together?limit=4")
    assert fbt.status_code == 200
    assert len(fbt.json()["items"]) > 0
    if fbt.json()["strategy"] == "frequently_bought_together":
        metrics = fbt.json()["items"][0]["association_metrics"]
        assert metrics["support"] > 0
        assert metrics["confidence"] > 0
        assert metrics["lift"] > 0

    av = client.get(f"/api/v1/recommendations/products/{pid}/also-viewed?limit=4")
    assert av.status_code == 200
    assert len(av.json()["items"]) > 0


def test_cart_wishlist_demo_checkout_and_order_history(client, demo_user_headers):
    prods = client.get("/api/v1/products?page=1&page_size=2").json()["items"]
    pid = prods[0]["id"]

    # Wishlist add / list / remove
    assert client.post(f"/api/v1/wishlist/{pid}", headers=demo_user_headers).status_code == 201
    wl = client.get("/api/v1/wishlist", headers=demo_user_headers).json()
    assert any(it["product_id"] == pid for it in wl)
    assert client.delete(f"/api/v1/wishlist/{pid}", headers=demo_user_headers).status_code == 200

    # Cart add / update / checkout
    added = client.post(
        "/api/v1/cart/items",
        headers=demo_user_headers,
        json={"product_id": pid, "quantity": 2},
    )
    assert added.status_code == 201
    assert added.json()["item_count"] >= 2

    upd = client.patch(
        f"/api/v1/cart/items/{pid}",
        headers=demo_user_headers,
        json={"quantity": 1},
    )
    assert upd.status_code == 200

    order = client.post(
        "/api/v1/orders/checkout",
        headers=demo_user_headers,
        json={"shipping_address": "42 Demo Avenue, Testville"},
    )
    assert order.status_code == 201, order.text
    order_body = order.json()
    assert order_body["is_demo"] is True
    assert order_body["order_number"].startswith("DEMO-")

    orders = client.get("/api/v1/orders", headers=demo_user_headers).json()
    assert any(o["order_number"] == order_body["order_number"] for o in orders)


def test_admin_analytics_config_product_crud_and_evaluation(client, admin_headers):
    ov = client.get("/api/v1/analytics/overview", headers=admin_headers)
    assert ov.status_code == 200
    assert ov.json()["total_products"] >= 100
    assert ov.json()["total_orders"] > 0

    ra = client.get("/api/v1/analytics/recommendations", headers=admin_headers)
    assert ra.status_code == 200
    assert ra.json()["impressions"] > 0

    ua = client.get("/api/v1/analytics/users", headers=admin_headers)
    assert ua.status_code == 200
    assert ua.json()["total_customers"] >= 18

    mm = client.get("/api/v1/analytics/models", headers=admin_headers)
    assert mm.status_code == 200
    assert mm.json()["embeddings_coverage"]["coverage_ratio"] == 1.0

    # Live config update
    cfg = client.patch(
        "/api/v1/admin/config",
        headers=admin_headers,
        json={"content_weight": 0.4, "popularity_weight": 0.25},
    )
    assert cfg.status_code == 200
    assert cfg.json()["content_weight"] == 0.4

    # Product create -> update -> soft delete
    cat_id = client.get("/api/v1/categories").json()[0]["id"]
    brand_id = client.get("/api/v1/brands").json()[0]["id"]
    sku = f"TEST-{uuid.uuid4().hex[:6].upper()}"
    created = client.post(
        "/api/v1/admin/products",
        headers=admin_headers,
        json={
            "sku": sku,
            "title": "Test Wireless Studio Headset",
            "description": "Balanced wireless studio headphones for integration testing.",
            "price": 149.0,
            "discount_percent": 10.0,
            "stock_quantity": 25,
            "category_id": cat_id,
            "brand_id": brand_id,
            "tags": ["test", "wireless"],
        },
    )
    assert created.status_code == 201, created.text
    new_pid = created.json()["id"]

    patched = client.patch(
        f"/api/v1/admin/products/{new_pid}",
        headers=admin_headers,
        json={"price": 129.0, "stock_quantity": 30},
    )
    assert patched.status_code == 200
    assert patched.json()["price"] == 129.0

    deleted = client.delete(f"/api/v1/admin/products/{new_pid}", headers=admin_headers)
    assert deleted.status_code == 200
    assert deleted.json()["status"] == "deactivated"

    # Offline chronological evaluation
    ev = client.post("/api/v1/admin/evaluation/run?k=10", headers=admin_headers)
    assert ev.status_code == 200
    ev_body = ev.json()
    assert ev_body["status"] in ("completed", "insufficient_data")
    if ev_body["status"] == "completed":
        assert "hybrid" in ev_body["strategies"]
        assert "popularity" in ev_body["strategies"]
        assert "content_based" in ev_body["strategies"]
