"""Builds the OpenAPI 3 spec served at /api/openapi.json (viewable at /docs)."""
TEXT = {"200": "OK", "201": "Created", "400": "Validation error", "401": "Not authenticated / invalid credentials",
        "404": "Not found", "409": "Conflict (duplicate or insufficient stock)"}
S, I, N = {"type": "string"}, {"type": "integer"}, {"type": "number"}
ERR = {"$ref": "#/components/schemas/Error"}


def param(name, where="query", schema=S, required=False, desc=""):
    return {"name": name, "in": where, "required": required, "schema": schema, "description": desc}


def op(tag, summary, codes, auth=False, body=None, params=(), example=None):
    o = {"tags": [tag], "summary": summary, "responses": {}}
    codes = list(codes) + (["401"] if auth and "401" not in codes else [])
    for c in codes:
        o["responses"][c] = {"description": TEXT[c], "content": {"application/json": {
            "schema": ERR if c[0] in "45" else {"type": "object"}}}}
    if auth: o["security"] = [{"cookieAuth": []}]
    if params: o["parameters"] = list(params)
    if body:
        o["requestBody"] = {"required": True, "content": {"application/json": {"schema": {
            "type": "object", "required": list(body), "properties": body}, "example": example}}}
    return o


def build_spec():
    plist = [param("category", desc="Filter by category"), param("sort", desc="price_asc | price_desc | best"),
             param("limit", schema=I)]
    pid = param("id", "path", I, True, "Product id")
    addr = {k: S for k in ("full_name", "phone", "street", "city", "postal_code")}
    return {"openapi": "3.0.3", "info": {"title": "AAMASON API", "version": "1.0.0",
            "description": "REST API for the AAMASON e-commerce demo. Auth uses a session cookie set by /api/login."},
            "components": {"securitySchemes": {"cookieAuth": {"type": "apiKey", "in": "cookie", "name": "session"}},
                           "schemas": {"Error": {"type": "object", "properties": {"error": S}}}},
            "paths": {
        "/api/register": {"post": op("Auth", "Register a user", ["201", "400", "409"],
            body={"name": S, "email": S, "password": S},
            example={"name": "Test User", "email": "test@example.com", "password": "Passw0rd123"})},
        "/api/login": {"post": op("Auth", "Log in (sets session cookie)", ["200", "400", "401"],
            body={"email": S, "password": S}, example={"email": "test@example.com", "password": "Passw0rd123"})},
        "/api/logout": {"post": op("Auth", "Log out", ["200"])},
        "/api/products": {"get": op("Products", "List products", ["200", "400"], params=plist + [param("featured", desc="1 = featured only")])},
        "/api/products/search": {"get": op("Products", "Search products", ["200", "400"], params=[param("q", required=True)] + plist)},
        "/api/products/{id}": {"get": op("Products", "Get product details", ["200", "404"], params=[pid])},
        "/api/cart": {"get": op("Cart", "Get current cart with subtotal", ["200"], auth=True)},
        "/api/cart/add": {"post": op("Cart", "Add product to cart (qty 1-10, stock validated)", ["201", "400", "404", "409"],
            auth=True, body={"product_id": I, "quantity": I}, example={"product_id": 1, "quantity": 2})},
        "/api/cart/update": {"put": op("Cart", "Set item quantity (0 removes)", ["200", "400", "404", "409"],
            auth=True, body={"product_id": I, "quantity": I}, example={"product_id": 1, "quantity": 3})},
        "/api/cart/remove/{id}": {"delete": op("Cart", "Remove product from cart", ["200", "404"], auth=True,
            params=[param("id", "path", I, True, "Product id")])},
        "/api/orders": {
            "post": op("Orders", "Place order (Cash on Delivery)", ["201", "400", "409"], auth=True,
                body=dict(addr, payment_method=S),
                example={"full_name": "Test User", "phone": "9876543210", "street": "12 Main Street",
                         "city": "Chennai", "postal_code": "600001", "payment_method": "COD"}),
            "get": op("Orders", "List my orders", ["200"], auth=True)},
        "/api/orders/{id}": {"get": op("Orders", "Get one of my orders", ["200", "404"], auth=True,
            params=[param("id", "path", I, True, "Order id")])},
    }}
