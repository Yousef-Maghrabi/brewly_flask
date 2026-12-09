import json 
from datetime import datetime 
import uuid
from flask import Flask, render_template, request, abort, redirect, url_for
import sqlite3 

app = Flask(__name__) 
db = sqlite3.connect("./static/apps/main.db", check_same_thread=False)

orders_db = sqlite3.connect("./static/apps/main.db", check_same_thread=False)

@app.template_filter("fromjson")
def fromjson_filter(value):
    if not value:
        return {}
    if isinstance(value, (dict, list)):
        return value
    return json.loads(value)
    
db.execute("""
    CREATE TABLE IF NOT EXISTS products (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      brand TEXT NOT NULL,
      title TEXT NOT NULL,
      description TEXT,
      price_cents INTEGER NOT NULL DEFAULT 0,
      details TEXT,
      features_json TEXT NOT NULL DEFAULT '{}',
      specs_json TEXT NOT NULL DEFAULT '{}',
      images_json TEXT NOT NULL DEFAULT '[]'
    );
""")

orders_db.execute("""
    CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id TEXT NOT NULL UNIQUE,
        product_id INTEGER NOT NULL,
        product_name TEXT NOT NULL,
        unit_price REAL NOT NULL CHECK (unit_price >= 0),
        quantity INTEGER NOT NULL CHECK (quantity > 0),
        total_price REAL NOT NULL CHECK (total_price >= 0),
        full_name TEXT NOT NULL,
        email TEXT NOT NULL,
        address TEXT NOT NULL,
        notes TEXT DEFAULT '',
        status TEXT NOT NULL DEFAULT 'pending',
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (product_id) REFERENCES products(id)
    );
""")

db_cr = db.cursor()

order_db_cr = orders_db.cursor()

@app.route("/")
def home():
    db_cr.execute("SELECT * from products") 
    data = db_cr.fetchall()
    return render_template("index.html", data=data)

@app.route("/product/<int:product_id>")
def product_detail(product_id: int):
    db_cr.execute("SELECT * from products") 
    data = db_cr.fetchall()
    product = next((row for row in data if int(row[0]) == product_id), None)
    if product is None:
        abort(404)
    return render_template("product_details.html", product=product)


def generate_order_id() -> str:
    return f"ORD-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


def parse_product_id(raw_value: str | None) -> int | None:
    if raw_value is None:
        return None
    try:
        value = int(raw_value)
        return value if value > 0 else None
    except (TypeError, ValueError):
        return None


@app.route("/order/new/<int:product_id>", methods=["GET", "POST"])
def order_new(product_id: int):
    db_cr.execute("SELECT id, brand, description FROM products")
    products = db_cr.fetchall()
    
    product_row = next((row for row in products if int(row[0]) == product_id), None)
    if product_row is None:
        abort(404) 

    print("price", product_row)

    product = {
        "id": product_row[0],
        "name": product_row[1],
        "price": round(float(product_row[2]) / 100.0, 2),
    }

    error_message = None

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip()
        address = request.form.get("address", "").strip()
        notes = request.form.get("notes", "").strip()

        try:
            quantity = int(request.form.get("quantity", "1"))
        except (TypeError, ValueError):
            quantity = 0

        if not full_name or not email or not address or quantity < 1:
            error_message = "Please complete Full Name, Email, Address, and a valid Quantity (1 or more)."
        else:
            unit_price = product["price"]
            total_price = round(unit_price * quantity, 2)
            order_id = generate_order_id()

            order_db_cr.execute(
                """
                INSERT INTO orders (
                    order_id, product_id, product_name, unit_price, quantity,
                    total_price, full_name, email, address, notes, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    order_id,
                    product["id"],
                    product["name"],
                    unit_price,
                    quantity,
                    total_price,
                    full_name,
                    email,
                    address,
                    notes,
                    datetime.utcnow().isoformat(),
                ),
            )
            orders_db.commit()

            return redirect(url_for("view_order", order_id=order_id))

    return render_template(
        "order.html",
        product=product,
        products=products,
        error_message=error_message,
        form_data=request.form,
    )


@app.route("/order/view", methods=["GET"])
def order_view():
    email = request.args.get("email", "").strip()
    orders = []
    searched = bool(email)
    error_message = None

    if searched:
        if "@" not in email or "." not in email.split("@")[-1]:
            error_message = "Please enter a valid email address."
        else:
            order_db_cr.execute(
                """
                SELECT id, order_id, product_id, product_name, unit_price, quantity,
                       total_price, full_name, email, address, notes, status, created_at
                FROM orders
                WHERE LOWER(email) = LOWER(?)
                ORDER BY id DESC
                """,
                (email,),
            )
            rows = order_db_cr.fetchall()
            orders = [
                {
                    "id": row[0],
                    "order_id": row[1],
                    "product_id": row[2],
                    "product_name": row[3],
                    "unit_price": float(row[4]),
                    "quantity": int(row[5]),
                    "total_price": float(row[6]),
                    "full_name": row[7],
                    "email": row[8],
                    "address": row[9],
                    "notes": row[10] or "",
                    "status": row[11],
                    "created_at": row[12],
                }
                for row in rows
            ]

    return render_template(
        "view_order.html",
        email=email,
        orders=orders,
        searched=searched,
        error_message=error_message,
    )

@app.route("/order/<order_id>", methods=["GET"])
def view_order(order_id: str):
    order_db_cr.execute(
        """
        SELECT id, order_id, product_id, product_name, unit_price, quantity,
               total_price, full_name, email, address, notes, status, created_at
        FROM orders
        WHERE order_id = ?
        """,
        (order_id,),
    )
    row = order_db_cr.fetchone()
    if row is None:
        abort(404, description="Order not found.")

    order_item = {
        "id": row[0],
        "order_id": row[1],
        "product_id": row[2],
        "product_name": row[3],
        "unit_price": float(row[4]),
        "quantity": int(row[5]),
        "total_price": float(row[6]),
        "full_name": row[7],
        "email": row[8],
        "address": row[9],
        "notes": row[10] or "",
        "status": row[11],
        "created_at": row[12],
    }

    return render_template("order_detail.html", order=order_item)
    
if __name__ == "__main__": 
    app.run(debug=True)