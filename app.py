from fileinput import filename

from flask import Flask, render_template, request, redirect, send_from_directory, session, Response, jsonify
from datetime import datetime
import sqlite3
import os
import pytesseract
from PIL import Image
from dotenv import load_dotenv
from openai import OpenAI
import qrcode
import io
import base64

load_dotenv()

app = Flask(__name__)

client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY")
)
app.secret_key = "smart-warranty-secret-key"
pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

app.config["UPLOAD_FOLDER"] = "uploads"


# ---------------- DATABASE CONNECTION ----------------

def get_db():
    conn = sqlite3.connect("warranty.db")
    conn.row_factory = sqlite3.Row
    return conn


# ---------------- CREATE DATABASE ----------------

with get_db() as conn:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS warranties (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_name TEXT NOT NULL,
            brand TEXT NOT NULL,
            purchase_date TEXT NOT NULL,
            expiry_date TEXT NOT NULL,
            invoice_number TEXT NOT NULL
        )
    """)
try:
    with get_db() as conn:
        conn.execute(
            "ALTER TABLE warranties ADD COLUMN product_id TEXT"
        )
except:
    pass
# Add invoice_file column to existing database
with get_db() as conn:
    try:
        conn.execute(
            "ALTER TABLE warranties ADD COLUMN invoice_file TEXT"
        )
    except sqlite3.OperationalError:
        pass
    # Add category column to existing database
with get_db() as conn:
    try:
        conn.execute(
            "ALTER TABLE warranties ADD COLUMN category TEXT"
        )
    except sqlite3.OperationalError:
        pass
    # ---------------- MAINTENANCE TABLE ----------------

with get_db() as conn:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS maintenance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_name TEXT NOT NULL,
            service_type TEXT NOT NULL,
            service_date TEXT NOT NULL,
            next_service_date TEXT NOT NULL,
            notes TEXT
        )
    """)
    # ---------------- VEHICLE DOCUMENTS TABLE ----------------

with get_db() as conn:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS vehicle_documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            vehicle_name TEXT NOT NULL,
            insurance_expiry TEXT,
            puc_expiry TEXT,
            notes TEXT
        )
    """)
# ---------------- GENERATE PRODUCT IDs FOR OLD PRODUCTS ----------------

with get_db() as conn:

    products = conn.execute(
        """
        SELECT id
        FROM warranties
        WHERE product_id IS NULL
           OR product_id = ''
        """
    ).fetchall()

    for product in products:

        new_product_id = f"DWL-{product['id']:04d}"

        conn.execute(
            """
            UPDATE warranties
            SET product_id = ?
            WHERE id = ?
            """,
            (
                new_product_id,
                product["id"]
            )
        )

    conn.commit()
# ---------------- HOME ----------------

@app.route("/")
def home():
    if not session.get("logged_in"):
        return redirect("/login")

    search = request.args.get("search", "")
    category = request.args.get("category", "")

    # Get warranties
    with get_db() as conn:
        query = "SELECT * FROM warranties WHERE 1=1"
        params = []

        if search:
            query += " AND (product_name LIKE ? OR brand LIKE ?)"
            params.extend([
                "%" + search + "%",
                "%" + search + "%"
            ])

        if category:
            query += " AND category = ?"
            params.append(category)

        warranties = conn.execute(query, params).fetchall()

        # Get maintenance
        maintenance = conn.execute(
            "SELECT * FROM maintenance"
        ).fetchall()

        # Get vehicle documents
        vehicle_documents = conn.execute(
            "SELECT * FROM vehicle_documents"
        ).fetchall()

    warranty_list = []
    expiring_warranties = []

    today = datetime.today().date()

    # Warranty data
    for warranty in warranties:

        expiry_date = datetime.strptime(
            warranty["expiry_date"],
            "%Y-%m-%d"
        ).date()

        days_left = (expiry_date - today).days

        if days_left < 0:
            status = "Expired"
        elif days_left <= 30:
            status = "Expiring Soon"
        else:
            status = "Active"

        if 0 <= days_left <= 30:
            expiring_warranties.append({
                "product_name": warranty["product_name"],
                "expiry_date": warranty["expiry_date"],
                "days_left": days_left
            })

        warranty_list.append({
            "id": warranty["id"],
            "product_id": warranty["product_id"],
            "product_name": warranty["product_name"],
            "brand": warranty["brand"],
            "category": warranty["category"],
            "purchase_date": warranty["purchase_date"],
            "expiry_date": warranty["expiry_date"],
            "invoice_number": warranty["invoice_number"],
            "invoice_file": warranty["invoice_file"],
            "status": status
        })

    # Maintenance data
    maintenance_records = []

    for record in maintenance:

        next_service_date = datetime.strptime(
            record["next_service_date"],
            "%Y-%m-%d"
        ).date()

        days_left = (next_service_date - today).days

        maintenance_records.append({
            "product_name": record["product_name"],
            "next_service_date": record["next_service_date"],
            "days_left": days_left
        })

    # Vehicle document alerts
    vehicle_alerts = []

    for document in vehicle_documents:

        if document["insurance_expiry"]:
            insurance_date = datetime.strptime(
                document["insurance_expiry"],
                "%Y-%m-%d"
            ).date()

            insurance_days = (insurance_date - today).days

            if insurance_days <= 30:
                vehicle_alerts.append({
                    "vehicle_name": document["vehicle_name"],
                    "document_type": "Insurance",
                    "expiry_date": document["insurance_expiry"],
                    "days_left": insurance_days
                })

        if document["puc_expiry"]:
            puc_date = datetime.strptime(
                document["puc_expiry"],
                "%Y-%m-%d"
            ).date()

            puc_days = (puc_date - today).days

            if puc_days <= 30:
                vehicle_alerts.append({
                    "vehicle_name": document["vehicle_name"],
                    "document_type": "PUC",
                    "expiry_date": document["puc_expiry"],
                    "days_left": puc_days
                })

    return render_template(
        "index.html",
        warranties=warranty_list,
        expiring_warranties=expiring_warranties,
        search=search,
        category=category,
        maintenance_records=maintenance_records,
        vehicle_documents=vehicle_documents,
        vehicle_alerts=vehicle_alerts
    )

# ---------------- ADD WARRANTY ----------------

@app.route("/add-warranty", methods=["GET", "POST"])
def add_warranty():

    if request.method == "POST":

        product_name = request.form["product_name"]
        brand = request.form["brand"]
        purchase_date = request.form["purchase_date"]
        expiry_date = request.form["expiry_date"]
        invoice_number = request.form["invoice_number"]
        category = request.form["category"]

        # Get uploaded invoice
        invoice_file = request.files.get("invoice_file")

        filename = None

        # Save uploaded invoice
        if invoice_file and invoice_file.filename:

            filename = invoice_file.filename

            invoice_file.save(
                os.path.join(
                    app.config["UPLOAD_FOLDER"],
                    filename
                )
            )
        # Generate unique Product ID
        with get_db() as conn:

            last_product = conn.execute(
                "SELECT id FROM warranties ORDER BY id DESC LIMIT 1"
            ).fetchone()

            if last_product:
                next_number = last_product["id"] + 1
            else:
                next_number = 1

        product_id = f"DWL-{next_number:04d}"


        # Save warranty in database
        with get_db() as conn:

            conn.execute("""
                INSERT INTO warranties
                (
                    product_id,
                    product_name,
                    brand,
                    category,
                    purchase_date,
                    expiry_date,
                    invoice_number,
                    invoice_file
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                product_id,
                product_name,
                brand,
                category,
                purchase_date,
                expiry_date,
                invoice_number,
                filename
            ))


        return f"Warranty Saved Successfully! Product ID: {product_id}"


    return render_template("add_warranty.html")
    



# ---------------- LOGIN ----------------

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        username = request.form["username"]
        password = request.form["password"]

        if username == "admin" and password == "1234":

            session["logged_in"] = True
            session["username"] = username

            return redirect("/")

        return "Invalid Username or Password"

    return render_template("login.html")
# ---------------- LOGOUT ----------------

@app.route("/logout")
def logout():

    session.clear()

    return redirect("/login")


# ---------------- VIEW INVOICE ----------------

@app.route("/uploads/<filename>")
def uploaded_file(filename):

    return send_from_directory(
        app.config["UPLOAD_FOLDER"],
        filename
    )


# ---------------- DELETE ----------------

@app.route("/delete/<int:id>")
def delete_warranty(id):

    with get_db() as conn:

        conn.execute(
            "DELETE FROM warranties WHERE id = ?",
            (id,)
        )

    return redirect("/")


# ---------------- EDIT ----------------

@app.route("/edit/<int:id>")
def edit_warranty(id):

    with get_db() as conn:

        warranty = conn.execute(
            "SELECT * FROM warranties WHERE id = ?",
            (id,)
        ).fetchone()

    return render_template(
        "edit_warranty.html",
        warranty=warranty
    )


# ---------------- UPDATE ----------------

@app.route("/update/<int:id>", methods=["POST"])
def update_warranty(id):

    product_name = request.form["product_name"]
    brand = request.form["brand"]
    purchase_date = request.form["purchase_date"]
    expiry_date = request.form["expiry_date"]
    invoice_number = request.form["invoice_number"]

    with get_db() as conn:

        conn.execute("""
            UPDATE warranties
            SET product_name = ?,
                brand = ?,
                purchase_date = ?,
                expiry_date = ?,
                invoice_number = ?
            WHERE id = ?
        """, (
            product_name,
            brand,
            purchase_date,
            expiry_date,
            invoice_number,
            id
        ))

    return redirect("/")



# ---------------- MAINTENANCE PAGE ----------------

@app.route("/maintenance")
def maintenance():

    with get_db() as conn:
        records = conn.execute(
            "SELECT * FROM maintenance"
        ).fetchall()

    maintenance_list = []

    for record in records:

        next_service_date = datetime.strptime(
            record["next_service_date"],
            "%Y-%m-%d"
        ).date()

        today = datetime.today().date()

        days_left = (next_service_date - today).days

        maintenance_list.append({
            "id": record["id"],
            "product_name": record["product_name"],
            "service_type": record["service_type"],
            "service_date": record["service_date"],
            "next_service_date": record["next_service_date"],
            "notes": record["notes"],
            "days_left": days_left
        })

    return render_template(
        "maintenance.html",
        records=maintenance_list
    )
# ---------------- ADD MAINTENANCE ----------------

@app.route("/add-maintenance", methods=["POST"])
def add_maintenance():

    product_name = request.form["product_name"]
    service_type = request.form["service_type"]
    service_date = request.form["service_date"]
    next_service_date = request.form["next_service_date"]
    notes = request.form["notes"]

    with get_db() as conn:

        conn.execute("""
            INSERT INTO maintenance
            (
                product_name,
                service_type,
                service_date,
                next_service_date,
                notes
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            product_name,
            service_type,
            service_date,
            next_service_date,
            notes
        ))

    return redirect("/maintenance")
# ---------------- EDIT MAINTENANCE ----------------

@app.route("/edit-maintenance/<int:id>")
def edit_maintenance(id):

    with get_db() as conn:
        record = conn.execute(
            "SELECT * FROM maintenance WHERE id = ?",
            (id,)
        ).fetchone()

    return render_template(
        "edit_maintenance.html",
        record=record
    )


# ---------------- UPDATE MAINTENANCE ----------------

@app.route("/update-maintenance/<int:id>", methods=["POST"])
def update_maintenance(id):

    product_name = request.form["product_name"]
    service_type = request.form["service_type"]
    service_date = request.form["service_date"]
    next_service_date = request.form["next_service_date"]
    notes = request.form["notes"]

    with get_db() as conn:
        conn.execute("""
            UPDATE maintenance
            SET product_name = ?,
                service_type = ?,
                service_date = ?,
                next_service_date = ?,
                notes = ?
            WHERE id = ?
        """, (
            product_name,
            service_type,
            service_date,
            next_service_date,
            notes,
            id
        ))

    return redirect("/maintenance")


# ---------------- DELETE MAINTENANCE ----------------

@app.route("/delete-maintenance/<int:id>", methods=["POST"])
def delete_maintenance(id):

    with get_db() as conn:
        conn.execute(
            "DELETE FROM maintenance WHERE id = ?",
            (id,)
        )

    return redirect("/maintenance")
# ---------------- VEHICLE DOCUMENTS PAGE ----------------

@app.route("/vehicle-documents")
def vehicle_documents():

    with get_db() as conn:
        records = conn.execute(
            "SELECT * FROM vehicle_documents"
        ).fetchall()

    return render_template(
        "vehicle_documents.html",
        records=records
    )
# ---------------- ADD VEHICLE DOCUMENT ----------------

@app.route("/add-vehicle-document", methods=["POST"])
def add_vehicle_document():

    vehicle_name = request.form["vehicle_name"]
    insurance_expiry = request.form["insurance_expiry"]
    puc_expiry = request.form["puc_expiry"]
    notes = request.form["notes"]

    with get_db() as conn:

        conn.execute("""
            INSERT INTO vehicle_documents
            (
                vehicle_name,
                insurance_expiry,
                puc_expiry,
                notes
            )
            VALUES (?, ?, ?, ?)
        """, (
            vehicle_name,
            insurance_expiry,
            puc_expiry,
            notes
        ))

    return redirect("/vehicle-documents")
# ---------------- EDIT VEHICLE DOCUMENT ----------------

@app.route("/edit-vehicle-document/<int:id>")
def edit_vehicle_document(id):

    with get_db() as conn:
        document = conn.execute(
            "SELECT * FROM vehicle_documents WHERE id = ?",
            (id,)
        ).fetchone()

    return render_template(
        "edit_vehicle_document.html",
        document=document
    )


# ---------------- UPDATE VEHICLE DOCUMENT ----------------

@app.route("/update-vehicle-document/<int:id>", methods=["POST"])
def update_vehicle_document(id):

    vehicle_name = request.form["vehicle_name"]
    insurance_expiry = request.form["insurance_expiry"]
    puc_expiry = request.form["puc_expiry"]
    notes = request.form["notes"]

    with get_db() as conn:
        conn.execute("""
            UPDATE vehicle_documents
            SET vehicle_name = ?,
                insurance_expiry = ?,
                puc_expiry = ?,
                notes = ?
            WHERE id = ?
        """, (
            vehicle_name,
            insurance_expiry,
            puc_expiry,
            notes,
            id
        ))

    return redirect("/vehicle-documents")
# ---------------- DELETE VEHICLE DOCUMENT ----------------

@app.route("/delete-vehicle-document/<int:id>", methods=["POST"])
def delete_vehicle_document(id):

    with get_db() as conn:
        conn.execute(
            "DELETE FROM vehicle_documents WHERE id = ?",
            (id,)
        )

    return redirect("/vehicle-documents")
# ---------------- EXPORT WARRANTY REPORT ----------------

@app.route("/export-warranties")
def export_warranties():

    if not session.get("logged_in"):
        return redirect("/login")

    with get_db() as conn:
        warranties = conn.execute(
            "SELECT * FROM warranties"
        ).fetchall()

    csv_data = "Product Name,Brand,Category,Purchase Date,Expiry Date,Invoice Number,Status\n"

    today = datetime.today().date()

    for warranty in warranties:

        expiry_date = datetime.strptime(
            warranty["expiry_date"],
            "%Y-%m-%d"
        ).date()

        days_left = (expiry_date - today).days

        if days_left < 0:
            status = "Expired"
        elif days_left <= 30:
            status = "Expiring Soon"
        else:
            status = "Active"

        csv_data += (
            f'"{warranty["product_name"]}",'
            f'"{warranty["brand"]}",'
            f'"{warranty["category"] or ""}",'
            f'"{warranty["purchase_date"]}",'
            f'"{warranty["expiry_date"]}",'
            f'"{warranty["invoice_number"]}",'
            f'"{status}"\n'
        )

    return Response(
        csv_data,
        mimetype="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=warranty_report.csv"
        }
    )
# ---------------- SMART NOTIFICATIONS ----------------

@app.route("/notifications")
def notifications():

    if not session.get("logged_in"):
        return redirect("/login")

    notifications = []

    today = datetime.today().date()

    # ================= WARRANTY NOTIFICATIONS =================

    with get_db() as conn:
        warranties = conn.execute(
            "SELECT * FROM warranties"
        ).fetchall()

    for warranty in warranties:

        expiry_date = datetime.strptime(
            warranty["expiry_date"],
            "%Y-%m-%d"
        ).date()

        days_left = (expiry_date - today).days

        if days_left < 0:

            notifications.append({
                "type": "Warranty",
                "title": "Warranty Expired",
                "name": warranty["product_name"],
                "message": f"Expired {-days_left} days ago",
                "level": "danger"
            })

        elif days_left <= 30:

            notifications.append({
                "type": "Warranty",
                "title": "Warranty Expiring Soon",
                "name": warranty["product_name"],
                "message": f"Expires in {days_left} days",
                "level": "warning"
            })


    # ================= MAINTENANCE NOTIFICATIONS =================

    with get_db() as conn:
        maintenance_records = conn.execute(
            "SELECT * FROM maintenance"
        ).fetchall()

    for record in maintenance_records:

        next_service_date = datetime.strptime(
            record["next_service_date"],
            "%Y-%m-%d"
        ).date()

        days_left = (next_service_date - today).days

        if days_left < 0:

            notifications.append({
                "type": "Maintenance",
                "title": "Maintenance Overdue",
                "name": record["product_name"],
                "message": f"Overdue by {-days_left} days",
                "level": "danger"
            })

        elif days_left <= 30:

            notifications.append({
                "type": "Maintenance",
                "title": "Maintenance Due Soon",
                "name": record["product_name"],
                "message": f"Due in {days_left} days",
                "level": "warning"
            })


    # ================= VEHICLE DOCUMENT NOTIFICATIONS =================

    with get_db() as conn:
        vehicle_documents = conn.execute(
            "SELECT * FROM vehicle_documents"
        ).fetchall()

    for document in vehicle_documents:

        # Insurance

        if document["insurance_expiry"]:

            insurance_date = datetime.strptime(
                document["insurance_expiry"],
                "%Y-%m-%d"
            ).date()

            days_left = (insurance_date - today).days

            if days_left < 0:

                notifications.append({
                    "type": "Vehicle",
                    "title": "Insurance Expired",
                    "name": document["vehicle_name"],
                    "message": f"Expired {-days_left} days ago",
                    "level": "danger"
                })

            elif days_left <= 30:

                notifications.append({
                    "type": "Vehicle",
                    "title": "Insurance Expiring Soon",
                    "name": document["vehicle_name"],
                    "message": f"Expires in {days_left} days",
                    "level": "warning"
                })


        # PUC

        if document["puc_expiry"]:

            puc_date = datetime.strptime(
                document["puc_expiry"],
                "%Y-%m-%d"
            ).date()

            days_left = (puc_date - today).days

            if days_left < 0:

                notifications.append({
                    "type": "Vehicle",
                    "title": "PUC Expired",
                    "name": document["vehicle_name"],
                    "message": f"Expired {-days_left} days ago",
                    "level": "danger"
                })

            elif days_left <= 30:

                notifications.append({
                    "type": "Vehicle",
                    "title": "PUC Expiring Soon",
                    "name": document["vehicle_name"],
                    "message": f"Expires in {days_left} days",
                    "level": "warning"
                })


    return render_template(
        "notifications.html",
        notifications=notifications
    )
@app.route("/ai-assistant")
def ai_assistant():
  return render_template("ai_assistant.html")


  @app.route("/ask-ai", methods=["POST"])
  def ask_ai():

    data = request.get_json()
    message = data.get("message", "").strip()

    if not message:
        return jsonify({
            "reply": "Please enter a question."
        })

    try:

        with get_db() as conn:

            warranties = conn.execute(
                """
                SELECT product_name, brand, category,
                       purchase_date, expiry_date, invoice_number
                FROM warranties
                """
            ).fetchall()

            maintenance = conn.execute(
                """
                SELECT product_name, service_type,
                       service_date, next_service_date, notes
                FROM maintenance
                """
            ).fetchall()

            vehicles = conn.execute(
                """
                SELECT vehicle_name, insurance_expiry,
                       puc_expiry, notes
                FROM vehicle_documents
                """
            ).fetchall()


        warranty_data = [dict(row) for row in warranties]
        maintenance_data = [dict(row) for row in maintenance]
        vehicle_data = [dict(row) for row in vehicles]


        instructions = f"""
You are a helpful AI assistant for a Digital Warranty Locker.

Today's date is {datetime.today().strftime("%Y-%m-%d")}.

Use the following data to answer the user's questions.

WARRANTIES:
{warranty_data}

MAINTENANCE:
{maintenance_data}

VEHICLE DOCUMENTS:
{vehicle_data}

Rules:
- Answer naturally and clearly.
- Use the actual data above when relevant.
- Do not invent products or dates.
- Keep the answer concise and useful.
"""


        response = client.responses.create(
            model="gpt-5-mini",
            instructions=instructions,
            input=message
        )


        return jsonify({
            "reply": response.output_text
        })


    except Exception as error:

        print("\n========== OPENAI ERROR ==========")
        print(str(error))
        print("==================================\n")

        return jsonify({
            "reply": "❌ AI Error: " + str(error)
        }) 

    except Exception as error:

        print("\n========== OPENAI ERROR ==========")
        print(repr(error))
        print("==================================\n")

        return jsonify({
            "reply": "❌ AI Error: " + str(error)
        })
@app.route("/ask-ai", methods=["POST"])
def ask_ai():

    data = request.get_json()
    message = data.get("message", "").lower().strip()

    today = datetime.today().date()

    # ================= HELLO / GREETING =================

    if message in ["hello", "hi", "hey"]:

        reply = (
            "👋 Hello! I am your Smart Warranty Assistant.\n\n"
            "I can help you check:\n"
            "• Expired warranties\n"
            "• Warranties expiring soon\n"
            "• Products that need attention\n"
            "• Maintenance due dates\n"
            "• Vehicle document alerts"
        )

    # ================= PRODUCTS NEEDING ATTENTION =================

    elif "attention" in message or "need my attention" in message:

        alerts = []

        with get_db() as conn:

            warranties = conn.execute(
                "SELECT * FROM warranties"
            ).fetchall()

            maintenance_records = conn.execute(
                "SELECT * FROM maintenance"
            ).fetchall()

            vehicle_documents = conn.execute(
                "SELECT * FROM vehicle_documents"
            ).fetchall()


        # Check warranties

        for warranty in warranties:

            expiry_date = datetime.strptime(
                warranty["expiry_date"],
                "%Y-%m-%d"
            ).date()

            days_left = (expiry_date - today).days


            if days_left < 0:

                alerts.append(
                    f"🔴 {warranty['product_name']} warranty expired"
                )

            elif days_left <= 30:

                alerts.append(
                    f"⚠️ {warranty['product_name']} warranty expires in "
                    f"{days_left} days"
                )


        # Check maintenance

        for record in maintenance_records:

            if record["next_service_date"]:

                next_date = datetime.strptime(
                    record["next_service_date"],
                    "%Y-%m-%d"
                ).date()

                days_left = (next_date - today).days


                if days_left < 0:

                    alerts.append(
                        f"🔴 {record['product_name']} maintenance is overdue"
                    )

                elif days_left <= 30:

                    alerts.append(
                        f"🔧 {record['product_name']} maintenance due in "
                        f"{days_left} days"
                    )


        # Check vehicle documents

        for document in vehicle_documents:

            if document["insurance_expiry"]:

                insurance_date = datetime.strptime(
                    document["insurance_expiry"],
                    "%Y-%m-%d"
                ).date()

                days_left = (insurance_date - today).days


                if days_left < 0:

                    alerts.append(
                        f"🔴 {document['vehicle_name']} insurance expired"
                    )

                elif days_left <= 30:

                    alerts.append(
                        f"⚠️ {document['vehicle_name']} insurance expires in "
                        f"{days_left} days"
                    )


        if alerts:

            reply = (
                "🚨 Here are the things that need your attention:\n\n"
                + "\n".join(
                    f"• {alert}" for alert in alerts
                )
            )

        else:

            reply = (
                "✅ Great! Nothing currently needs your attention."
            )


    # ================= EXPIRED WARRANTIES =================

    elif "expired warranty" in message or "warranties are expired" in message:

        with get_db() as conn:

            warranties = conn.execute(
                "SELECT * FROM warranties"
            ).fetchall()


        expired = []


        for warranty in warranties:

            expiry_date = datetime.strptime(
                warranty["expiry_date"],
                "%Y-%m-%d"
            ).date()


            if expiry_date < today:

                expired.append(
                    f"{warranty['product_name']} ({warranty['brand']})"
                )


        if expired:

            reply = "🔴 Expired warranties:\n\n"

            reply += "\n".join(
                f"• {item}" for item in expired
            )

        else:

            reply = "✅ You currently have no expired warranties."


    # ================= EXPIRING WARRANTIES =================

    elif "expiring" in message or "expire soon" in message:

        with get_db() as conn:

            warranties = conn.execute(
                "SELECT * FROM warranties"
            ).fetchall()


        expiring = []


        for warranty in warranties:

            expiry_date = datetime.strptime(
                warranty["expiry_date"],
                "%Y-%m-%d"
            ).date()

            days_left = (expiry_date - today).days


            if 0 <= days_left <= 30:

                expiring.append(
                    f"{warranty['product_name']} — "
                    f"{days_left} days remaining"
                )


        if expiring:

            reply = "⚠️ Warranties expiring soon:\n\n"

            reply += "\n".join(
                f"• {item}" for item in expiring
            )

        else:

            reply = (
                "✅ No warranties are expiring within 30 days."
            )


    # ================= ACTIVE WARRANTIES =================

    elif "active" in message or "show my warranties" in message:

        with get_db() as conn:

            warranties = conn.execute(
                "SELECT * FROM warranties"
            ).fetchall()


        active = []


        for warranty in warranties:

            expiry_date = datetime.strptime(
                warranty["expiry_date"],
                "%Y-%m-%d"
            ).date()


            if expiry_date >= today:

                active.append(
                    f"{warranty['product_name']} — "
                    f"expires on {warranty['expiry_date']}"
                )


        if active:

            reply = "🟢 Active warranties:\n\n"

            reply += "\n".join(
                f"• {item}" for item in active
            )

        else:

            reply = "No active warranties found."


    # ================= MAINTENANCE =================

    elif "maintenance" in message or "service" in message:

        with get_db() as conn:

            records = conn.execute(
                "SELECT * FROM maintenance"
            ).fetchall()


        due_soon = []


        for record in records:

            if record["next_service_date"]:

                next_date = datetime.strptime(
                    record["next_service_date"],
                    "%Y-%m-%d"
                ).date()

                days_left = (next_date - today).days


                if days_left < 0:

                    due_soon.append(
                        f"{record['product_name']} — "
                        f"OVERDUE by {abs(days_left)} days"
                    )

                elif days_left <= 30:

                    due_soon.append(
                        f"{record['product_name']} — "
                        f"due in {days_left} days"
                    )


        if due_soon:

            reply = "🔧 Maintenance information:\n\n"

            reply += "\n".join(
                f"• {item}" for item in due_soon
            )

        else:

            reply = (
                "✅ No maintenance is due within 30 days."
            )


    # ================= VEHICLE DOCUMENTS =================

    elif (
        "vehicle" in message
        or "insurance" in message
        or "puc" in message
    ):

        with get_db() as conn:

            documents = conn.execute(
                "SELECT * FROM vehicle_documents"
            ).fetchall()


        alerts = []


        for document in documents:


            if document["insurance_expiry"]:

                insurance_date = datetime.strptime(
                    document["insurance_expiry"],
                    "%Y-%m-%d"
                ).date()

                days_left = (
                    insurance_date - today
                ).days


                if days_left < 0:

                    alerts.append(
                        f"{document['vehicle_name']} — "
                        f"Insurance expired "
                        f"{abs(days_left)} days ago"
                    )

                elif days_left <= 30:

                    alerts.append(
                        f"{document['vehicle_name']} — "
                        f"Insurance expires in "
                        f"{days_left} days"
                    )


            if document["puc_expiry"]:

                puc_date = datetime.strptime(
                    document["puc_expiry"],
                    "%Y-%m-%d"
                ).date()

                days_left = (
                    puc_date - today
                ).days


                if days_left < 0:

                    alerts.append(
                        f"{document['vehicle_name']} — "
                        f"PUC expired "
                        f"{abs(days_left)} days ago"
                    )

                elif days_left <= 30:

                    alerts.append(
                        f"{document['vehicle_name']} — "
                        f"PUC expires in "
                        f"{days_left} days"
                    )


        if alerts:

            reply = "🚗 Vehicle document alerts:\n\n"

            reply += "\n".join(
                f"• {item}" for item in alerts
            )

        else:

            reply = (
                "✅ No vehicle documents are expired "
                "or expiring within 30 days."
            )


    # ================= DEFAULT HELP =================

    else:

        reply = (
            "🤖 I am your Smart Warranty Assistant.\n\n"
            "Try asking:\n"
            "• Hello\n"
            "• What products need my attention?\n"
            "• Which warranties are expired?\n"
            "• Which warranties are expiring soon?\n"
            "• Show my active warranties\n"
            "• What maintenance is due soon?\n"
            "• Which vehicle documents are expired?"
        )


    return jsonify({
        "reply": reply
    })
@app.route("/product/<product_id>")
def product_details(product_id):
    maintenance_records = []

    # GET PRODUCT
    with get_db() as conn:
        product = conn.execute(
            """
            SELECT *
            FROM warranties
            WHERE product_id = ?
            """,
            (product_id,)
        ).fetchone()

    if not product:
        return "Product not found!"

    # GET MAINTENANCE RECORDS
    with get_db() as conn:
        maintenance_records = conn.execute(
            """
            SELECT *
            FROM maintenance
            WHERE product_name = ?
            ORDER BY service_date DESC
            """,
            (product["product_name"],)
        ).fetchall()

    # MAINTENANCE STATUS
    maintenance_status = "🟢 No maintenance required yet"
    next_service_date = None

    if maintenance_records:
        latest_service = maintenance_records[0]
        next_service_date = latest_service["next_service_date"]

        next_service = datetime.strptime(
            next_service_date,
            "%Y-%m-%d"
        ).date()

        maintenance_days_left = (
            next_service - datetime.today().date()
        ).days

        if maintenance_days_left < 0:
            maintenance_status = (
                f"🔴 Maintenance overdue by {abs(maintenance_days_left)} days"
            )
        elif maintenance_days_left <= 30:
            maintenance_status = (
                f"🟠 Maintenance due in {maintenance_days_left} days"
            )
        else:
            maintenance_status = (
                f"🟢 Maintenance not required yet "
                f"({maintenance_days_left} days remaining)"
            )

    # WARRANTY STATUS
    today = datetime.today().date()

    expiry_date = datetime.strptime(
        product["expiry_date"],
        "%Y-%m-%d"
    ).date()

    days_left = (expiry_date - today).days

    if days_left < 0:
        warranty_status = (
            f"🔴 Warranty expired {abs(days_left)} days ago"
        )
    elif days_left <= 30:
        warranty_status = (
            f"⚠️ Warranty expires in {days_left} days"
        )
    else:
        warranty_status = (
            f"🟢 Warranty active ({days_left} days remaining)"
        )
        
       # QR CODE
    product_url = "http://10.10.146.223:5000/product/" + product_id

    qr = qrcode.make(product_url)

    buffer = io.BytesIO()

    qr.save(
        buffer,
        format="PNG"
    )

    qr_image = base64.b64encode(
        buffer.getvalue()
    ).decode("utf-8")

    # SHOW PRODUCT PAGE
    return render_template(
        "product_details.html",
        product=product,
        warranty_status=warranty_status,
        qr_image=qr_image,
        maintenance_records=maintenance_records,
        maintenance_status=maintenance_status,
        next_service_date=next_service_date
    )
@app.route("/generate-product-ids")
def generate_product_ids():


    with get_db() as conn:

        products = conn.execute(
            """
            SELECT id
            FROM warranties
            WHERE product_id IS NULL
               OR product_id = ''
            """
        ).fetchall()

        updated_count = 0

        for product in products:

            new_product_id = f"DWL-{product['id']:04d}"

            conn.execute(
                """
                UPDATE warranties
                SET product_id = ?
                WHERE id = ?
                """,
                (
                    new_product_id,
                    product["id"]
                )
            )

            updated_count += 1

        conn.commit()

    return f"{updated_count} Product IDs generated successfully!"
@app.route("/check-product-ids")
def check_product_ids():

    with get_db() as conn:

        products = conn.execute(
            """
            SELECT id, product_name, product_id
            FROM warranties
            """
        ).fetchall()

    result = ""

    for product in products:

        result += (
            f"ID: {product['id']} | "
            f"Product: {product['product_name']} | "
            f"Product ID: {product['product_id']}<br>"
        )

    return result
# ---------------- RUN APP ----------------
if __name__ == "__main__":
 app.run(host="0.0.0.0", port=5000, debug=True)
