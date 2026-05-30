import streamlit as st
import sqlite3
import pandas as pd
import plotly.express as px
from datetime import datetime, timedelta
import random

# ------------------- DATABASE SETUP -------------------
def init_db():
    conn = sqlite3.connect('agrimarket.db')
    c = conn.cursor()
    # Users table
    c.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        role TEXT NOT NULL,
        location TEXT,
        password TEXT,
        rating_sum INTEGER DEFAULT 0,
        rating_count INTEGER DEFAULT 0
    )''')
    # Products table
    c.execute('''CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        farmer_id INTEGER NOT NULL,
        name TEXT NOT NULL,
        category TEXT NOT NULL,
        price_per_kg REAL NOT NULL,
        quantity_kg REAL NOT NULL,
        location TEXT NOT NULL,
        lat REAL,
        lon REAL,
        harvest_date TEXT,
        created_at TEXT
    )''')
    # Orders table (added tracking fields)
    c.execute('''CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER NOT NULL,
        buyer_id INTEGER NOT NULL,
        quantity_kg REAL NOT NULL,
        total_price REAL NOT NULL,
        status TEXT DEFAULT 'pending',   -- pending, shipped, delivered
        payment_status TEXT DEFAULT 'unpaid',
        tracking_number TEXT,
        shipped_date TEXT,
        delivered_date TEXT,
        order_date TEXT
    )''')
    # Cold storage requests
    c.execute('''CREATE TABLE IF NOT EXISTS storage_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        user_role TEXT NOT NULL,
        product_name TEXT,
        quantity_kg REAL NOT NULL,
        duration_days INTEGER NOT NULL,
        total_cost REAL NOT NULL,
        status TEXT DEFAULT 'pending',
        request_date TEXT
    )''')
    # Price history table (for trends)
    c.execute('''CREATE TABLE IF NOT EXISTS price_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_name TEXT NOT NULL,
        category TEXT,
        price REAL NOT NULL,
        record_date TEXT
    )''')
    # Insert demo users if empty
    c.execute("SELECT COUNT(*) FROM users")
    if c.fetchone()[0] == 0:
        c.execute("INSERT INTO users (name, email, role, location, password) VALUES (?,?,?,?,?)",
                  ("Mbare Organic Farm", "farmer@agri.com", "farmer", "Harare", "123"))
        c.execute("INSERT INTO users (name, email, role, location, password) VALUES (?,?,?,?,?)",
                  ("City Restaurant", "buyer@agri.com", "buyer", "Harare", "123"))
        # demo product
        c.execute("INSERT INTO products (farmer_id, name, category, price_per_kg, quantity_kg, location, lat, lon, harvest_date, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                  (1, "Tomatoes", "Vegetables", 1.50, 200, "Harare", -17.825, 31.033, "2026-06-05", datetime.now().isoformat()))
    # Generate mock price history if empty
    c.execute("SELECT COUNT(*) FROM price_history")
    if c.fetchone()[0] == 0:
        products = ["Tomatoes", "Onions", "Cabbage", "Potatoes", "Spinach"]
        for prod in products:
            base_price = random.uniform(0.8, 2.5)
            for i in range(30):  # last 30 days
                price = base_price + random.uniform(-0.3, 0.3)
                date = (datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d")
                c.execute("INSERT INTO price_history (product_name, category, price, record_date) VALUES (?,?,?,?)",
                          (prod, "Vegetables", round(price, 2), date))
    conn.commit()
    conn.close()

init_db()

def get_db_connection():
    return sqlite3.connect('agrimarket.db')

def add_product(farmer_id, name, category, price, quantity, location, lat, lon, harvest_date):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("INSERT INTO products (farmer_id, name, category, price_per_kg, quantity_kg, location, lat, lon, harvest_date, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
              (farmer_id, name, category, price, quantity, location, lat, lon, harvest_date, datetime.now().isoformat()))
    conn.commit()
    conn.close()

def get_farmer_products(farmer_id):
    conn = get_db_connection()
    df = pd.read_sql_query("SELECT id, name, category, price_per_kg, quantity_kg, location, harvest_date FROM products WHERE farmer_id = ?", conn, params=(farmer_id,))
    conn.close()
    return df

def search_products(name_filter, location_filter, max_price):
    conn = get_db_connection()
    query = """SELECT p.id, p.name, p.category, p.price_per_kg, p.quantity_kg, p.location, p.lat, p.lon, p.harvest_date, 
                      u.name as farmer_name, u.id as farmer_id 
               FROM products p 
               JOIN users u ON p.farmer_id = u.id 
               WHERE 1=1"""
    params = []
    if name_filter:
        query += " AND p.name LIKE ?"
        params.append(f"%{name_filter}%")
    if location_filter:
        query += " AND p.location LIKE ?"
        params.append(f"%{location_filter}%")
    if max_price:
        query += " AND p.price_per_kg <= ?"
        params.append(max_price)
    df = pd.read_sql_query(query, conn, params=params)
    conn.close()
    return df

def place_order(product_id, buyer_id, quantity_kg):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("SELECT price_per_kg, quantity_kg, farmer_id FROM products WHERE id = ?", (product_id,))
    row = c.fetchone()
    if not row:
        conn.close()
        return False, "Product not found"
    price, available, farmer_id = row
    if quantity_kg > available:
        conn.close()
        return False, f"Insufficient quantity. Only {available} kg left."
    total = quantity_kg * price
    c.execute("UPDATE products SET quantity_kg = quantity_kg - ? WHERE id = ?", (quantity_kg, product_id))
    c.execute("""INSERT INTO orders (product_id, buyer_id, quantity_kg, total_price, status, payment_status, order_date)
                 VALUES (?,?,?,?,?,?,?)""",
              (product_id, buyer_id, quantity_kg, total, 'pending', 'unpaid', datetime.now().isoformat()))
    conn.commit()
    conn.close()
    return True, f"Order placed! Total: ${total:.2f}. Complete mock payment."

def get_farmer_orders(farmer_id):
    conn = get_db_connection()
    query = """SELECT o.id, p.name as product_name, o.quantity_kg, o.total_price, o.status, o.payment_status, 
                      o.tracking_number, o.shipped_date, o.delivered_date, o.order_date, u.name as buyer_name
               FROM orders o
               JOIN products p ON o.product_id = p.id
               JOIN users u ON o.buyer_id = u.id
               WHERE p.farmer_id = ?"""
    df = pd.read_sql_query(query, conn, params=(farmer_id,))
    conn.close()
    return df

def get_buyer_orders(buyer_id):
    conn = get_db_connection()
    query = """SELECT o.id, p.name as product_name, o.quantity_kg, o.total_price, o.status, o.payment_status, 
                      o.tracking_number, o.shipped_date, o.delivered_date, o.order_date
               FROM orders o
               JOIN products p ON o.product_id = p.id
               WHERE o.buyer_id = ?"""
    df = pd.read_sql_query(query, conn, params=(buyer_id,))
    conn.close()
    return df

def update_order_status(order_id, new_status, farmer_id):
    conn = get_db_connection()
    c = conn.cursor()
    # Verify this order belongs to a product of this farmer (security)
    c.execute("""UPDATE orders SET status = ?,
                  shipped_date = CASE WHEN ? = 'shipped' THEN ? ELSE shipped_date END,
                  delivered_date = CASE WHEN ? = 'delivered' THEN ? ELSE delivered_date END
                WHERE id = ? AND product_id IN (SELECT id FROM products WHERE farmer_id = ?)""",
              (new_status, new_status, datetime.now().isoformat(), new_status, datetime.now().isoformat(), order_id, farmer_id))
    conn.commit()
    conn.close()

def mock_payment(order_id, buyer_id):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("UPDATE orders SET payment_status = 'paid', status = 'pending' WHERE id = ? AND buyer_id = ?", (order_id, buyer_id))
    conn.commit()
    conn.close()

def rate_farmer(farmer_id, rating):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("UPDATE users SET rating_sum = rating_sum + ?, rating_count = rating_count + 1 WHERE id = ?", (rating, farmer_id))
    conn.commit()
    conn.close()

def get_farmer_rating(farmer_id):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("SELECT rating_sum, rating_count FROM users WHERE id = ?", (farmer_id,))
    row = c.fetchone()
    conn.close()
    if row and row[1] > 0:
        return row[0] / row[1]
    return 0.0

def request_storage(user_id, user_role, product_name, quantity_kg, duration_days):
    total = quantity_kg * 1.0 * duration_days
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("""INSERT INTO storage_requests (user_id, user_role, product_name, quantity_kg, duration_days, total_cost, status, request_date)
                 VALUES (?,?,?,?,?,?,?,?)""",
              (user_id, user_role, product_name, quantity_kg, duration_days, total, 'pending', datetime.now().isoformat()))
    conn.commit()
    conn.close()
    return total

def get_storage_requests(user_id=None):
    conn = get_db_connection()
    if user_id:
        df = pd.read_sql_query("SELECT * FROM storage_requests WHERE user_id = ? ORDER BY request_date DESC", conn, params=(user_id,))
    else:
        df = pd.read_sql_query("SELECT * FROM storage_requests ORDER BY request_date DESC", conn)
    conn.close()
    return df

def get_price_trend(product_name):
    conn = get_db_connection()
    df = pd.read_sql_query("SELECT record_date, price FROM price_history WHERE product_name = ? ORDER BY record_date", conn, params=(product_name,))
    conn.close()
    return df

# ------------------- STREAMLIT UI -------------------
st.set_page_config(page_title="AgriMarket Zimbabwe", layout="wide", page_icon="🌽")
st.title("🌽 AgriMarket Zimbabwe")
st.caption("Direct from farm to table – compare, order, pay, track logistics, and store surplus")

# Simple login
if 'logged_in' not in st.session_state:
    st.session_state.logged_in = False
    st.session_state.user_id = None
    st.session_state.user_role = None
    st.session_state.user_name = None

if not st.session_state.logged_in:
    st.subheader("🔐 Login to Demo")
    email = st.text_input("Email")
    password = st.text_input("Password", type="password")
    if st.button("Login"):
        conn = get_db_connection()
        c = conn.cursor()
        c.execute("SELECT id, name, role FROM users WHERE email = ? AND password = ?", (email, password))
        user = c.fetchone()
        conn.close()
        if user:
            st.session_state.logged_in = True
            st.session_state.user_id = user[0]
            st.session_state.user_name = user[1]
            st.session_state.user_role = user[2]
            st.rerun()
        else:
            st.error("Use farmer@agri.com / 123  OR  buyer@agri.com / 123")
    st.stop()

st.sidebar.write(f"👋 **{st.session_state.user_name}** ({st.session_state.user_role})")
if st.sidebar.button("🚪 Logout"):
    st.session_state.logged_in = False
    st.rerun()

# ------------------- COLD STORAGE SECTION -------------------
with st.sidebar.expander("❄️ Cold Storage Hub ($1/kg/day)"):
    st.write("Store surplus produce in our solar-powered cold rooms.")
    product_name = st.text_input("Product to store (e.g., tomatoes)")
    quantity = st.number_input("Quantity (kg)", min_value=1.0, step=10.0)
    days = st.number_input("Number of days", min_value=1, step=1)
    if st.button("Request Storage"):
        if product_name and quantity > 0:
            total = request_storage(st.session_state.user_id, st.session_state.user_role, product_name, quantity, days)
            st.success(f"Storage request submitted! Total cost: ${total:.2f}. A hub agent will contact you (demo).")
        else:
            st.error("Please enter product name and quantity.")

# ------------------- FARMER DASHBOARD -------------------
if st.session_state.user_role == "farmer":
    st.header("👨‍🌾 Farmer Dashboard")
    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs(["📦 Add Produce", "📋 My Listings", "📞 Orders & Logistics", "⭐ My Rating", "❄️ Storage Requests", "📈 Price Trends"])

    with tab1:
        with st.form("add_product", clear_on_submit=True):
            col1, col2 = st.columns(2)
            with col1:
                name = st.text_input("Product name")
                category = st.selectbox("Category", ["🥕 Vegetables", "🍎 Fruits", "🌽 Grains", "🐔 Poultry", "🐄 Livestock", "🍯 Other"])
                price = st.number_input("Price per kg (USD)", min_value=0.0, step=0.1)
            with col2:
                quantity = st.number_input("Quantity (kg)", min_value=0.0, step=1.0)
                location = st.text_input("Location (e.g., Harare)")
                harvest_date = st.date_input("Harvest date")
            lat = -17.825 if "harare" in location.lower() else -19.015
            lon = 31.033 if "harare" in location.lower() else 29.154
            st.caption("📍 Demo coordinates. Real app uses GPS.")
            submitted = st.form_submit_button("🌱 Add Product", use_container_width=True)
            if submitted and name and location:
                add_product(st.session_state.user_id, name, category, price, quantity, location, lat, lon, str(harvest_date))
                st.success(f"✅ {name} added!")

    with tab2:
        st.subheader("Your Current Listings")
        df = get_farmer_products(st.session_state.user_id)
        if df.empty:
            st.info("No products yet.")
        else:
            st.dataframe(df, use_container_width=True)

    with tab3:
        st.subheader("Orders Received & Logistics Management")
        orders = get_farmer_orders(st.session_state.user_id)
        if orders.empty:
            st.info("No orders yet. When buyers order, they'll appear here.")
        else:
            for idx, row in orders.iterrows():
                with st.container():
                    cols = st.columns([4, 2, 2, 1])
                    cols[0].markdown(f"**Order #{row['id']}** – {row['product_name']} – {row['quantity_kg']} kg – ${row['total_price']:.2f}")
                    cols[1].write(f"Buyer: {row['buyer_name']}")
                    cols[2].write(f"Status: {row['status']} | Payment: {row['payment_status']}")
                    if row['payment_status'] == 'paid' and row['status'] == 'pending':
                        if cols[3].button(f"🚚 Mark Shipped", key=f"ship_{row['id']}"):
                            update_order_status(row['id'], 'shipped', st.session_state.user_id)
                            st.success(f"Order #{row['id']} marked as shipped.")
                            st.rerun()
                    elif row['status'] == 'shipped':
                        if cols[3].button(f"✅ Mark Delivered", key=f"deliver_{row['id']}"):
                            update_order_status(row['id'], 'delivered', st.session_state.user_id)
                            st.success(f"Order #{row['id']} delivered.")
                            st.rerun()
                    elif row['status'] == 'delivered':
                        cols[3].write("✅ Completed")
                    st.divider()

    with tab4:
        rating = get_farmer_rating(st.session_state.user_id)
        st.metric("Your average rating", f"{rating:.1f} ⭐")

    with tab5:
        st.subheader("Your Cold Storage Requests")
        storage_df = get_storage_requests(st.session_state.user_id)
        if storage_df.empty:
            st.info("You haven't requested storage yet. Use the sidebar.")
        else:
            st.dataframe(storage_df, use_container_width=True)

    with tab6:
        st.subheader("Price Trend Analysis (Last 30 Days)")
        # Get unique product names from farmer's own products
        my_products = get_farmer_products(st.session_state.user_id)
        if not my_products.empty:
            selected = st.selectbox("Select a product", my_products['name'].unique())
            trend = get_price_trend(selected)
            if not trend.empty:
                fig = px.line(trend, x='record_date', y='price', title=f"Price trend for {selected} (USD/kg)")
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.info("No historical data for this product.")
        else:
            st.info("Add products to see price trends.")

# ------------------- BUYER DASHBOARD -------------------
elif st.session_state.user_role == "buyer":
    st.header("🛒 Buyer Dashboard")

    # Show buyer's existing orders with payment and tracking
    with st.expander("📦 My Orders – Payment & Tracking", expanded=False):
        buyer_orders = get_buyer_orders(st.session_state.user_id)
        if buyer_orders.empty:
            st.info("You have no orders yet.")
        else:
            for idx, row in buyer_orders.iterrows():
                with st.container():
                    col1, col2, col3, col4 = st.columns([3,1,1,1])
                    col1.write(f"**{row['product_name']}** – {row['quantity_kg']} kg – ${row['total_price']:.2f}")
                    col2.write(f"Payment: {row['payment_status']}")
                    col3.write(f"Status: {row['status']}")
                    if row['payment_status'] == 'unpaid':
                        if col4.button(f"💳 Mock Pay", key=f"pay_{row['id']}"):
                            mock_payment(row['id'], st.session_state.user_id)
                            st.success("Mock payment successful! Farmer will prepare your order.")
                            st.rerun()
                    else:
                        if row['status'] == 'shipped':
                            col4.write("🚚 On the way")
                        elif row['status'] == 'delivered':
                            col4.write("✅ Delivered")
                        else:
                            col4.write("⏳ Processing")
                    if row['shipped_date']:
                        st.caption(f"Shipped: {row['shipped_date'][:10]}")
                    if row['delivered_date']:
                        st.caption(f"Delivered: {row['delivered_date'][:10]}")
                    st.divider()

    # Search and order
    with st.expander("🔍 Find & Order Produce", expanded=True):
        col1, col2, col3 = st.columns(3)
        with col1:
            search_name = st.text_input("Product name")
        with col2:
            search_location = st.text_input("Location")
        with col3:
            max_price = st.number_input("Max price (USD/kg)", min_value=0.0, step=0.5, value=0.0)

    if st.button("🔎 Search"):
        results = search_products(search_name, search_location, max_price if max_price > 0 else None)
        if results.empty:
            st.warning("No products found.")
        else:
            st.success(f"Found {len(results)} products")
            # Map
            map_data = results[['lat', 'lon']].dropna()
            if not map_data.empty:
                st.map(map_data)
            # Demand chart
            demand_data = results.groupby('name')['quantity_kg'].sum().reset_index()
            if not demand_data.empty:
                fig = px.bar(demand_data, x='name', y='quantity_kg', title="Available Quantity by Product", color='name')
                st.plotly_chart(fig, use_container_width=True)
            # Price trend for selected product (optional)
            with st.expander("📈 See price trend for a product"):
                trend_product = st.selectbox("Select product", results['name'].unique())
                trend_df = get_price_trend(trend_product)
                if not trend_df.empty:
                    fig2 = px.line(trend_df, x='record_date', y='price', title=f"Price trend: {trend_product}")
                    st.plotly_chart(fig2, use_container_width=True)
            # Product list
            for idx, row in results.iterrows():
                with st.container():
                    cols = st.columns([3,1,1,1,2])
                    emoji = "🥕" if "vegetable" in row['category'].lower() else "🍎" if "fruit" in row['category'].lower() else "🌽"
                    cols[0].markdown(f"**{emoji} {row['name']}**  \n*{row['farmer_name']}*  \n📍 {row['location']}")
                    cols[1].write(f"**${row['price_per_kg']}**/kg")
                    cols[2].write(f"{row['quantity_kg']} kg left")
                    cols[3].write(f"🌾 {row['harvest_date']}")
                    with cols[4]:
                        qty = st.number_input("kg", min_value=0.0, max_value=float(row['quantity_kg']), step=1.0, key=f"qty_{row['id']}", label_visibility="collapsed")
                        if st.button("🛒 Order", key=f"order_{row['id']}"):
                            if qty <= 0:
                                st.error("Enter a valid quantity")
                            else:
                                success, msg = place_order(row['id'], st.session_state.user_id, qty)
                                if success:
                                    st.success(msg)
                                    st.balloons()
                                    st.rerun()
                                else:
                                    st.error(msg)
                    with st.expander(f"⭐ Rate {row['farmer_name']}"):
                        rating = st.selectbox("Your rating", [1,2,3,4,5], key=f"rate_{row['farmer_id']}")
                        if st.button("Submit rating", key=f"submit_{row['farmer_id']}"):
                            rate_farmer(row['farmer_id'], rating)
                            st.success("Thanks for rating!")
                    st.divider()

    # Cold storage for buyers
    with st.expander("❄️ Request Cold Storage for Your Surplus", expanded=False):
        st.write("If you bought more than you need, store it here at $1/kg/day.")
        prod_name = st.text_input("Product to store")
        store_qty = st.number_input("Quantity (kg)", min_value=1.0, step=1.0)
        store_days = st.number_input("Days", min_value=1, step=1)
        if st.button("Request Storage for Buyer"):
            if prod_name and store_qty > 0:
                total = request_storage(st.session_state.user_id, st.session_state.user_role, prod_name, store_qty, store_days)
                st.success(f"Request submitted! Total: ${total:.2f}. Hub will contact you.")
            else:
                st.error("Enter product and quantity.")