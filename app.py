import math
import os
import secrets
from datetime import datetime
from zoneinfo import ZoneInfo

from flask import (
    Flask, render_template, redirect, url_for, request,
    flash, jsonify, send_from_directory
)
from flask_cors import CORS
from flask_login import (
    LoginManager, UserMixin, login_user, login_required,
    logout_user, current_user
)
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import inspect, text
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

TEHRAN = ZoneInfo("Asia/Tehran")
API_BASE_URL = "http://127.0.0.1:5001"

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "development-only-change-me")
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///zeytoon.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["UPLOAD_FOLDER"] = os.path.join(app.root_path, "static", "uploads")
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024

os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

CORS(app, resources={r"/*": {"origins": "*"}})

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "لطفاً ابتدا وارد حساب کاربری خود شوید."
login_manager.login_message_category = "warning"


def tehran_now():
    return datetime.now(TEHRAN)


def database_time_to_tehran(value):
    if value.tzinfo is None:
        return value.replace(tzinfo=TEHRAN)
    return value.astimezone(TEHRAN)


def calculate_membership_tier(points: int) -> str:
    """محاسبه خودکار سطح وفاداری بر اساس امتیاز کاربر"""
    points = points or 0
    if points >= 1000:
        return "طلایی"
    elif points >= 500:
        return "نقره‌ای"
    return "برنزی"


# ==================== Models ====================

class User(UserMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=True)  # برای ادمین
    password_hash = db.Column(db.String(200), nullable=True)
    role = db.Column(db.String(50), default="Admin")

    phone = db.Column(db.String(15), unique=True, nullable=True)
    name = db.Column(db.String(100), default="مشتری زیتون")
    birth_date = db.Column(db.String(50), nullable=True)
    points = db.Column(db.Integer, default=0)
    wallet = db.Column(db.Float, default=0.0)
    level = db.Column(db.String(20), default="برنزی")
    created_at = db.Column(db.DateTime, default=tehran_now)

    orders = db.relationship('Order', backref='customer_user', lazy=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        if not self.password_hash:
            return False
        return check_password_hash(self.password_hash, password)

    def to_dict(self):
        return {
            "id": self.id,
            "phone": self.phone,
            "name": self.name,
            "birth_date": self.birth_date,
            "points": self.points,
            "wallet": self.wallet,
            "level": self.level
        }


class Setting(db.Model):
    __tablename__ = 'settings'
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(50), unique=True, nullable=False)
    value = db.Column(db.String(255), nullable=True)


def get_setting(key, default='1'):
    setting = Setting.query.filter_by(key=key).first()
    return setting.value if setting else default


def set_setting(key, value):
    setting = Setting.query.filter_by(key=key).first()
    if setting:
        setting.value = str(value)
    else:
        setting = Setting(key=key, value=str(value))
        db.session.add(setting)
    db.session.commit()


class ActivityLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    action = db.Column(db.String(255), nullable=False)
    timestamp = db.Column(db.DateTime, default=tehran_now, nullable=False)


class Product(db.Model):
    __tablename__ = "product"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    price = db.Column(db.Float, nullable=False)
    image = db.Column(db.String(200), nullable=True)
    description = db.Column(db.Text, nullable=True)
    is_available = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=tehran_now)


class GalleryImage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    filename = db.Column(db.String(200), nullable=False)
    uploaded_at = db.Column(db.DateTime, default=tehran_now)


class Order(db.Model):
    __tablename__ = "orders"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    customer_name = db.Column(db.String(100), nullable=False)
    customer_phone = db.Column(db.String(20), nullable=False)
    address = db.Column(db.Text, nullable=True)
    order_type = db.Column(db.String(50), default="delivery")
    status = db.Column(db.String(30), default="pending")
    total_price = db.Column(db.Float, default=0.0)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=tehran_now)

    prep_minutes = db.Column(db.Integer, nullable=True)
    delivery_minutes = db.Column(db.Integer, nullable=True)
    prep_started_at = db.Column(db.DateTime, nullable=True)

    items = db.relationship(
        "OrderItem",
        backref="order",
        cascade="all, delete-orphan",
        lazy=True,
    )


class OrderItem(db.Model):
    __tablename__ = "order_items"

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id"), nullable=False)
    product_id = db.Column(db.Integer, nullable=True)
    product_name = db.Column(db.String(100), nullable=False)
    qty = db.Column(db.Integer, default=1)
    unit_price = db.Column(db.Float, default=0.0)
    line_total = db.Column(db.Float, default=0.0)
    modifiers = db.Column(db.JSON, nullable=True)


class ContactMessage(db.Model):
    __tablename__ = "contact_messages"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    message = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=tehran_now)
    is_read = db.Column(db.Boolean, default=False, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "phone": self.phone,
            "message": self.message,
            "created_at": self.created_at.strftime('%Y/%m/%d %H:%M') if self.created_at else "",
            "is_read": self.is_read
        }


def log_activity(action_text):
    if current_user.is_authenticated:
        db.session.add(ActivityLog(user_id=current_user.id, action=action_text))
        db.session.commit()


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


# ==================== Order Timing ====================

ADMIN_ORDER_STATUSES = [
    "pending", "confirmed", "preparing",
    "sent", "delivered", "canceled",
]


def elapsed_order_minutes(order, now=None):
    if order.prep_started_at is None:
        return None

    start = database_time_to_tehran(order.prep_started_at)
    current = now or tehran_now()
    return max(0.0, (current - start).total_seconds() / 60)


def advance_order_status(order, now=None):
    if order.status not in ("preparing", "sent"):
        return False

    if order.prep_started_at is None or order.prep_minutes is None:
        return False

    prep_minutes = order.prep_minutes
    delivery_minutes = order.delivery_minutes or 0

    if prep_minutes < 1 or delivery_minutes < 0:
        return False

    elapsed = elapsed_order_minutes(order, now)
    previous_status = order.status

    if elapsed >= prep_minutes + delivery_minutes:
        order.status = "delivered"
    elif elapsed >= prep_minutes and order.status == "preparing":
        order.status = "sent"

    return order.status != previous_status


def refresh_active_orders():
    now = tehran_now()
    active_orders = Order.query.filter(
        Order.status.in_(("preparing", "sent"))
    ).all()

    if any_changed(active_orders, now):
        db.session.commit()


def any_changed(orders, now):
    changed = False
    for order in orders:
        if advance_order_status(order, now):
            changed = True
    return changed


# ==================== Static / Uploads ====================

@app.route("/uploads/<path:filename>")
def serve_uploads(filename):
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)


# ==================== Auth Routes ====================

@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        user = User.query.filter_by(username=username).first()

        if user and user.check_password(password):
            login_user(user)
            log_activity("ورود به سیستم")
            flash("خوش آمدید!", "success")
            return redirect(url_for("dashboard"))

        flash("نام کاربری یا رمز عبور اشتباه است.", "danger")

    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():
    log_activity("خروج از سیستم")
    logout_user()
    flash("با موفقیت خارج شدید.", "info")
    return redirect(url_for("login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        confirm_password = request.form.get("confirm_password", "").strip()

        if not username or not password:
            flash("لطفاً همه فیلدها را پر کنید.", "danger")
            return redirect(url_for("register"))

        if User.query.filter_by(username=username).first():
            flash("این نام کاربری قبلاً انتخاب شده است.", "danger")
            return redirect(url_for("register"))

        if password != confirm_password:
            flash("رمز عبور و تکرار آن یکسان نیستند.", "warning")
            return redirect(url_for("register"))

        new_user = User(username=username, role="Admin")
        new_user.set_password(password)
        db.session.add(new_user)
        db.session.commit()

        flash("حساب کاربری ساخته شد. اکنون وارد شوید.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    if request.method == "POST":
        old_password = request.form.get("old_password", "").strip()
        new_password = request.form.get("new_password", "").strip()
        confirm_password = request.form.get("confirm_password", "").strip()

        if not current_user.check_password(old_password):
            flash("رمز عبور فعلی نادرست است.", "danger")
        elif new_password != confirm_password:
            flash("رمز جدید با تکرار آن یکسان نیست.", "warning")
        elif len(new_password) < 6:
            flash("رمز عبور باید حداقل ۶ کاراکتر باشد.", "warning")
        else:
            current_user.set_password(new_password)
            db.session.commit()
            log_activity("تغییر رمز عبور کاربر")
            flash("رمز عبور با موفقیت به‌روزرسانی شد.", "success")
            return redirect(url_for("dashboard"))

    return render_template("change_password.html")


# ==================== Customer Auth & Club APIs ====================

@app.route("/api/auth/direct-login", methods=["POST"])
def api_direct_login():
    data = request.get_json(silent=True) or {}
    phone = str(data.get("phone") or "").strip()
    name = str(data.get("name") or "").strip()
    birth_date = str(data.get("birth_date") or "").strip()

    if not phone or len(phone) < 10:
        return jsonify({"ok": False, "error": "شماره موبایل نامعتبر است"}), 400

    user = User.query.filter_by(phone=phone).first()
    if not user:
        user = User(
            phone=phone,
            name=name if name else "مشتری زیتون",
            birth_date=birth_date if birth_date else None,
            points=0,
            wallet=0.0,
            level="برنزی",
            role="Customer"
        )
        db.session.add(user)
    else:
        if name:
            user.name = name
        if birth_date:
            user.birth_date = birth_date
        user.level = calculate_membership_tier(user.points)

    db.session.commit()

    user_orders = [{
        "id": ord.id,
        "date": ord.created_at.strftime('%Y/%m/%d %H:%M') if ord.created_at else "",
        "status": ord.status,
        "total_price": ord.total_price
    } for ord in user.orders]

    return jsonify({
        "ok": True,
        "message": "ورود موفق",
        "user": {
            **user.to_dict(),
            "orders": user_orders
        }
    })


@app.route("/api/auth/send-otp", methods=["POST"])
def api_send_otp():
    data = request.get_json(silent=True) or {}
    phone = str(data.get("phone") or "").strip()
    if not phone or len(phone) < 10:
        return jsonify({"ok": False, "error": "شماره موبایل نامعتبر است"}), 400

    return jsonify({
        "ok": True,
        "message": "کد تایید ارسال شد",
        "demo_code": "1234"
    })


@app.route("/api/auth/verify-otp", methods=["POST"])
def api_verify_otp():
    data = request.get_json(silent=True) or {}
    phone = str(data.get("phone") or "").strip()
    code = str(data.get("code") or "").strip()
    name = str(data.get("name") or "").strip()
    birth_date = str(data.get("birth_date") or "").strip()

    if code != "1234":
        return jsonify({"ok": False, "error": "کد تایید نادرست است"}), 400

    user = User.query.filter_by(phone=phone).first()
    if not user:
        user = User(
            phone=phone,
            name=name if name else "مشتری زیتون",
            birth_date=birth_date if birth_date else None,
            points=50,
            wallet=0.0,
            level="برنزی",
            role="Customer"
        )
        db.session.add(user)
    else:
        if name:
            user.name = name
        if birth_date:
            user.birth_date = birth_date
        user.level = calculate_membership_tier(user.points)

    db.session.commit()

    return jsonify({
        "ok": True,
        "message": "ورود با موفقیت انجام شد",
        "user": user.to_dict()
    })


@app.route("/api/club/profile/<string:phone>", methods=["GET"])
def api_club_profile(phone):
    user = User.query.filter_by(phone=phone).first()
    if not user:
        return jsonify({"ok": False, "error": "کاربر یافت نشد"}), 404

    current_tier = calculate_membership_tier(user.points)
    if user.level != current_tier:
        user.level = current_tier
        db.session.commit()

    return jsonify({
        "ok": True,
        "profile": user.to_dict()
    })


@app.route("/api/club/redeem", methods=["POST"])
def api_club_redeem():
    data = request.get_json(silent=True) or {}
    phone = str(data.get("phone") or "").strip()
    try:
        points_to_use = int(data.get("points") or 0)
    except (TypeError, ValueError):
        points_to_use = 0

    user = User.query.filter_by(phone=phone).first()
    if not user or user.points < points_to_use:
        return jsonify({"ok": False, "error": "امتیاز کافی نیست"}), 400

    user.points -= points_to_use
    user.level = calculate_membership_tier(user.points)
    reward_amount = (points_to_use / 10) * 1000
    user.wallet += reward_amount
    db.session.commit()

    return jsonify({
        "ok": True,
        "message": f"{reward_amount:,.0f} تومان به کیف پول اضافه شد",
        "user": user.to_dict()
    })


# ==================== Dashboard & Products ====================

@app.route("/")
@login_required
def dashboard():
    refresh_active_orders()

    total_products = Product.query.count()
    total_admins = User.query.filter(User.role == "Admin").count()
    total_images = GalleryImage.query.count()
    total_orders = Order.query.count()
    pending_orders = Order.query.filter_by(status="pending").count()

    logs = ActivityLog.query.order_by(
        ActivityLog.timestamp.desc()
    ).limit(10).all()
    recent_products = Product.query.order_by(
        Product.created_at.desc()
    ).limit(5).all()
    recent_orders = Order.query.order_by(
        Order.created_at.desc()
    ).limit(5).all()

    return render_template(
        "dashboard.html",
        total_admins=total_admins,
        total_products=total_products,
        total_images=total_images,
        total_orders=total_orders,
        pending_orders=pending_orders,
        logs=logs,
        recent_products=recent_products,
        recent_orders=recent_orders,
    )


@app.route("/add-product", methods=["GET", "POST"])
@login_required
def add_product():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        price = float(request.form.get("price", 0))
        category = request.form.get("category", "").strip()
        description = request.form.get("description", "").strip()

        file = request.files.get("image")
        filename = None
        if file and file.filename:
            filename = secure_filename(file.filename)
            file.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))

        new_product = Product(
            name=name,
            price=price,
            category=category,
            description=description,
            image=filename,
            is_available=True,
        )
        db.session.add(new_product)
        db.session.commit()

        log_activity(f"محصول جدید اضافه شد: {name}")
        flash("محصول با موفقیت اضافه شد.", "success")
        return redirect(url_for("add_product"))

    all_products = Product.query.all()
    return render_template("add_product.html", products=all_products)


@app.route("/toggle-availability/<int:product_id>", methods=["POST"])
@login_required
def toggle_product_availability(product_id):
    product = db.get_or_404(Product, product_id)
    product.is_available = not bool(product.is_available)
    db.session.commit()

    state_text = "موجود" if product.is_available else "ناموجود"
    log_activity(f"وضعیت موجودی محصول «{product.name}» به {state_text} تغییر کرد")
    flash(f"وضعیت محصول «{product.name}» به {state_text} تغییر کرد.", "success")
    return redirect(request.referrer or url_for("add_product"))


@app.route("/edit-product/<int:id>", methods=["GET", "POST"])
@login_required
def edit_product(id):
    product = db.get_or_404(Product, id)

    if request.method == "POST":
        product.name = request.form.get("name", "").strip()
        product.category = request.form.get("category", "").strip()
        product.price = float(request.form.get("price", 0))
        product.description = request.form.get("description", "").strip()

        file = request.files.get("image")
        if file and file.filename:
            filename = secure_filename(file.filename)
            file.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))
            product.image = filename

        db.session.commit()
        log_activity(f"محصول ویرایش شد: {product.name}")
        flash("محصول با موفقیت ویرایش شد.", "success")
        return redirect(url_for("add_product"))

    return render_template("edit_product.html", product=product)


@app.route("/delete-product/<int:product_id>", methods=["POST"])
@login_required
def delete_product(product_id):
    product = db.get_or_404(Product, product_id)
    product_name = product.name

    db.session.delete(product)
    db.session.commit()
    log_activity(f"محصول حذف شد: {product_name}")

    flash("محصول با موفقیت حذف شد.", "success")
    return redirect(url_for("add_product"))


# ==================== Gallery ====================

@app.route("/image/upload", methods=["GET", "POST"])
@login_required
def upload_image():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        file = request.files.get("image")

        if file and file.filename:
            filename = secure_filename(file.filename)
            unique_filename = (
                f"gallery_{datetime.now().strftime('%Y%m%d%H%M%S')}_{filename}"
            )
            file.save(os.path.join(app.config["UPLOAD_FOLDER"], unique_filename))

            db.session.add(
                GalleryImage(title=title, filename=unique_filename)
            )
            db.session.commit()
            log_activity(f"آپلود عکس جدید در گالری: {title}")

            flash("تصویر با موفقیت در گالری بارگذاری شد.", "success")
            return redirect(url_for("upload_image"))

        flash("لطفاً یک تصویر انتخاب کنید.", "warning")

    images = GalleryImage.query.order_by(
        GalleryImage.uploaded_at.desc()
    ).all()
    return render_template("upload_image.html", images=images)


@app.route("/delete-image/<int:id>", methods=["POST"])
@login_required
def delete_image(id):
    img = db.get_or_404(GalleryImage, id)
    file_path = os.path.join(app.config["UPLOAD_FOLDER"], img.filename)

    if os.path.exists(file_path):
        os.remove(file_path)

    title = img.title
    db.session.delete(img)
    db.session.commit()
    log_activity(f"حذف تصویر از گالری: {title}")

    flash("تصویر با موفقیت حذف شد.", "success")
    return redirect(url_for("upload_image"))


# ==================== Users & Club: Admin ====================

@app.route("/admin/users")
@login_required
def admin_users():
    users = User.query.order_by(User.id.desc()).all()
    return render_template("admin_users.html", users=users)


@app.route("/admin/users/<int:user_id>/update-wallet", methods=["POST"])
@login_required
def admin_update_user_wallet(user_id):
    user = db.get_or_404(User, user_id)
    try:
        points = int(request.form.get("points", 0))
        wallet = float(request.form.get("wallet", 0.0))
    except (ValueError, TypeError):
        flash("مقادیر وارد شده نامعتبر هستند.", "danger")
        return redirect(url_for("admin_users"))

    user.points = points
    user.wallet = wallet
    user.level = calculate_membership_tier(points)
    db.session.commit()

    log_activity(f"به‌روزرسانی کیف پول و امتیاز کاربر #{user.id} ({user.name})")
    flash(f"اطلاعات کاربر {user.name} با موفقیت به‌روزرسانی شد.", "success")
    return redirect(url_for("admin_users"))


# ==================== Orders: Admin ====================

@app.route('/api/admin/orders/latest-id')
def get_latest_order_id():
    latest_order = Order.query.order_by(Order.id.desc()).first()
    return jsonify({
        'latest_id': latest_order.id if latest_order else 0
    })


@app.route('/admin/clear-all-orders', methods=['POST'])
@login_required
def admin_clear_all_orders():
    try:
        if 'OrderItem' in globals():
            OrderItem.query.delete()
        Order.query.delete()
        db.session.commit()
        flash('تمامی سوابق سفارشات با موفقیت حذف شدند.', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'خطا در حذف سوابق: {str(e)}', 'danger')
    return redirect(url_for('admin_orders'))


@app.route("/orders")
@login_required
def admin_orders():
    refresh_active_orders()

    status = request.args.get("status", "").strip()
    query = Order.query

    if status in ADMIN_ORDER_STATUSES:
        query = query.filter_by(status=status)

    orders = query.order_by(Order.created_at.desc()).all()
    return render_template(
        "admin_orders.html",
        orders=orders,
        status=status,
        statuses=ADMIN_ORDER_STATUSES,
    )


@app.route("/orders/<int:order_id>/status", methods=["POST"])
@login_required
def admin_order_set_status(order_id):
    order = db.get_or_404(Order, order_id)
    new_status = request.form.get("status", "").strip()

    if new_status not in ADMIN_ORDER_STATUSES:
        flash("وضعیت نامعتبر است.", "danger")
        return redirect(request.referrer or url_for("admin_orders"))

    previous_status = order.status
    order.status = new_status

    if new_status in ("pending", "confirmed"):
        order.prep_started_at = None
    elif new_status == "preparing" and previous_status != "preparing":
        order.prep_started_at = tehran_now()

    db.session.commit()
    log_activity(f"تغییر وضعیت سفارش #{order.id} به {new_status}")
    flash("وضعیت سفارش تغییر کرد.", "success")
    return redirect(request.referrer or url_for("admin_orders"))


@app.route("/orders/<int:order_id>/set-times", methods=["POST"])
@login_required
def admin_order_set_times(order_id):
    order = db.get_or_404(Order, order_id)

    if order.status in ("canceled", "delivered"):
        flash("برای سفارش لغوشده یا تحویل‌شده نمی‌توان تایمر آغاز کرد.", "danger")
        return redirect(request.referrer or url_for("admin_orders"))

    try:
        prep_minutes = int(request.form.get("prep_minutes", ""))
        delivery_minutes = int(request.form.get("delivery_minutes", ""))
    except (TypeError, ValueError):
        flash("زمان‌ها باید عدد صحیح باشند.", "danger")
        return redirect(request.referrer or url_for("admin_orders"))

    if prep_minutes < 1 or delivery_minutes < 0:
        flash("آماده‌سازی باید حداقل ۱ دقیقه و ارسال حداقل ۰ دقیقه باشد.", "danger")
        return redirect(request.referrer or url_for("admin_orders"))

    order.prep_minutes = prep_minutes
    order.delivery_minutes = delivery_minutes
    order.status = "preparing"
    order.prep_started_at = tehran_now()

    db.session.commit()
    log_activity(
        f"تنظیم زمان آماده‌سازی ({prep_minutes} دقیقه) و ارسال "
        f"({delivery_minutes} دقیقه) برای سفارش #{order.id}"
    )
    flash("زمان‌های سفارش ثبت شد و آماده‌سازی آغاز گردید.", "success")
    return redirect(request.referrer or url_for("admin_orders"))


@app.route("/orders/<int:order_id>/confirm", methods=["POST"])
@login_required
def admin_order_confirm(order_id):
    order = db.get_or_404(Order, order_id)
    order.status = "confirmed"
    order.prep_started_at = None
    db.session.commit()

    log_activity(f"تایید سفارش #{order.id}")
    flash("سفارش تایید شد.", "success")
    return redirect(request.referrer or url_for("admin_orders"))


@app.route("/orders/<int:order_id>/cancel", methods=["POST"])
@login_required
def admin_order_cancel(order_id):
    order = db.get_or_404(Order, order_id)
    order.status = "canceled"
    db.session.commit()

    log_activity(f"لغو سفارش #{order.id}")
    flash("سفارش لغو شد.", "warning")
    return redirect(request.referrer or url_for("admin_orders"))


# ==================== Customer Order Tracking ====================

@app.route("/order-tracking/<int:order_id>")
def order_tracking(order_id):
    order = db.get_or_404(Order, order_id)

    if advance_order_status(order):
        db.session.commit()

    return render_template("order_tracking.html", order=order)


@app.route("/api/order-status/<int:order_id>")
def api_order_status(order_id):
    order = db.get_or_404(Order, order_id)
    now = tehran_now()

    if advance_order_status(order, now):
        db.session.commit()

    prep_minutes = order.prep_minutes or 0
    delivery_minutes = order.delivery_minutes or 0
    total_minutes = prep_minutes + delivery_minutes

    remaining_minutes = None
    if order.status in ("preparing", "sent") and order.prep_started_at:
        elapsed = elapsed_order_minutes(order, now)
        remaining_minutes = max(0, math.ceil(total_minutes - elapsed))

    normalized_status = {
        "confirmed": "pending",
        "sent": "delivering",
        "delivered": "completed",
    }.get(order.status, order.status)

    response = jsonify({
        "ok": True,
        "id": order.id,
        "status": order.status,
        "normalized_status": normalized_status,
        "remaining_minutes": remaining_minutes,
        "prep_minutes": prep_minutes,
        "delivery_minutes": delivery_minutes,
        "total_minutes": total_minutes,
        "canceled_reason": order.notes if order.status == "canceled" else None,
    })
    response.headers["Cache-Control"] = "no-store"
    return response


# ==================== Contact Messages: Admin ====================

@app.route("/admin/messages")
@login_required
def admin_messages():
    messages = ContactMessage.query.order_by(ContactMessage.created_at.desc()).all()
    return render_template("admin_messages.html", messages=messages)


@app.route("/admin/messages/<int:msg_id>/read", methods=["POST"])
@login_required
def admin_mark_message_read(msg_id):
    msg = db.get_or_404(ContactMessage, msg_id)
    msg.is_read = True
    db.session.commit()
    flash("پیام به عنوان خوانده‌شده علامت‌گذاری شد.", "success")
    return redirect(url_for("admin_messages"))


@app.route("/admin/messages/<int:msg_id>/delete", methods=["POST"])
@login_required
def admin_delete_message(msg_id):
    msg = db.get_or_404(ContactMessage, msg_id)
    db.session.delete(msg)
    db.session.commit()
    flash("پیام با موفقیت حذف شد.", "success")
    return redirect(url_for("admin_messages"))


# ==================== Public APIs & Branch Status ====================

@app.route("/api/branch/status", methods=["GET"])
def api_branch_status():
    is_open = get_setting('branch_open', '1') == '1'
    return jsonify({
        "success": True,
        "branch_open": is_open
    })


@app.route("/admin/branch/toggle", methods=["POST"])
@login_required
def admin_toggle_branch():
    current_status = get_setting('branch_open', '1')
    new_status = '0' if current_status == '1' else '1'
    set_setting('branch_open', new_status)

    log_activity(f"تغییر وضعیت شعبه به حالت: {'باز' if new_status == '1' else 'بسته'}")

    if request.is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return jsonify({
            "success": True,
            "branch_open": new_status == '1',
            "message": "وضعیت شعبه با موفقیت تغییر کرد."
        })
    return redirect(url_for("dashboard"))


@app.route("/api/contact", methods=["POST"])
def api_submit_contact():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name") or "").strip()
    phone = str(data.get("phone") or "").strip()
    message = str(data.get("message") or "").strip()

    if not name or not phone or not message:
        return jsonify({"ok": False, "error": "لطفاً تمام فیلدها را پر کنید"}), 400

    new_msg = ContactMessage(name=name, phone=phone, message=message)
    db.session.add(new_msg)
    db.session.commit()

    log_activity(f"ثبت پیام تماس جدید از طرف {name} ({phone})")

    return jsonify({
        "ok": True,
        "message": "پیام شما با موفقیت ثبت شد و در اسرع وقت بررسی خواهد شد."
    }), 201


@app.route("/api/gallery", methods=["GET"])
def get_gallery_api():
    images = GalleryImage.query.order_by(GalleryImage.id.desc()).all()

    gallery_data = [{
        "id": img.id,
        "title": img.title,
        "imageUrl": f"{API_BASE_URL}/uploads/{img.filename}",
        "tag": "فضای رستوران",
    } for img in images]

    return jsonify({"success": True, "images": gallery_data})


@app.route("/api/menu", methods=["GET"])
def get_menu_api():
    products = Product.query.all()
    categories_set = sorted(
        {p.category for p in products if p.category}
    )

    categories = [{"id": "all", "label": "همه"}] + [
        {"id": category, "label": category}
        for category in categories_set
    ]

    items = [{
        "id": product.id,
        "title": product.name,
        "category": product.category,
        "price": int(product.price) if product.price else 0,
        "description": product.description or "",
        "image": (
            f"{API_BASE_URL}/uploads/{product.image}"
            if product.image else "🍲"
        ),
        "score": "۴.۹",
        "available": bool(product.is_available),
    } for product in products]

    branch_open = get_setting('branch_open', '1') == '1'

    return jsonify({
        "categories": categories,
        "items": items,
        "branch_open": branch_open
    })


@app.route("/api/orders", methods=["POST"])
def api_create_order():
    # بررسی باز بودن شعبه پیش از ثبت سفارش
    branch_open = get_setting('branch_open', '1') == '1'
    if not branch_open:
        return jsonify({
            "ok": False,
            "error": "در حال حاضر شعبه بسته است و امکان ثبت سفارش وجود ندارد."
        }), 403

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"ok": False, "error": "بدنه درخواست باید JSON باشد"}), 400

    customer_name = str(data.get("customer_name") or "").strip()
    customer_phone = str(data.get("customer_phone") or "").strip()
    address = str(data.get("address") or "").strip()
    order_type = str(data.get("order_type") or "delivery").strip()
    notes = str(data.get("notes") or "").strip()
    items = data.get("items")

    if not customer_name or not customer_phone:
        return jsonify({
            "ok": False,
            "error": "نام و شماره همراه الزامی است",
        }), 400

    if not isinstance(items, list) or not items:
        return jsonify({
            "ok": False,
            "error": "سبد خرید نمی‌تواند خالی باشد",
        }), 400

    user = User.query.filter_by(phone=customer_phone).first()
    user_id = user.id if user else None

    total_price = 0.0
    order_items_objs = []

    for item in items:
        if not isinstance(item, dict):
            return jsonify({
                "ok": False,
                "error": "اطلاعات یکی از آیتم‌ها نامعتبر است",
            }), 400

        product_name = str(item.get("product_name") or "").strip()
        product_id = item.get("product_id")
        modifiers = item.get("modifiers")

        try:
            qty = int(item.get("qty") or 0)
            unit_price = float(item.get("unit_price") or 0)
        except (TypeError, ValueError):
            return jsonify({
                "ok": False,
                "error": "تعداد یا قیمت نامعتبر است",
            }), 400

        if (
                not product_name
                or qty <= 0
                or not math.isfinite(unit_price)
                or unit_price < 0
        ):
            return jsonify({
                "ok": False,
                "error": "اطلاعات یکی از آیتم‌ها نامعتبر است",
            }), 400

        line_total = qty * unit_price
        total_price += line_total

        order_items_objs.append(OrderItem(
            product_id=product_id,
            product_name=product_name,
            qty=qty,
            unit_price=unit_price,
            line_total=line_total,
            modifiers=modifiers,
        ))

    earned_points = int(total_price / 10000)
    actual_earned_points = 0

    if user:
        user.points = (user.points or 0) + earned_points
        user.level = calculate_membership_tier(user.points)
        actual_earned_points = earned_points

    new_order = Order(
        user_id=user_id,
        customer_name=customer_name,
        customer_phone=customer_phone,
        address=address,
        order_type=order_type,
        notes=notes,
        total_price=total_price,
        status="pending",
        items=order_items_objs,
    )

    try:
        db.session.add(new_order)
        db.session.commit()
    except Exception:
        db.session.rollback()
        return jsonify({
            "ok": False,
            "error": "خطا در ثبت سفارش. لطفاً دوباره تلاش فرمایید."
        }), 500

    return jsonify({
        "ok": True,
        "order_id": new_order.id,
        "total_price": total_price,
        "status": new_order.status,
        "earned_points": actual_earned_points,
        "new_level": user.level if user else None,
        "tracking_url": (
            f"{API_BASE_URL}/order-tracking/{new_order.id}"
        ),
    }), 201


# ==================== Init & Run ====================

with app.app_context():
    db.create_all()

    # ایجاد جدول settings اگر وجود نداشته باشد و مقداردهی اولیه
    existing_tables = inspect(db.engine).get_table_names()
    if "settings" not in existing_tables:
        with db.engine.begin() as connection:
            connection.execute(text("""
                                    CREATE TABLE settings
                                    (
                                        id    INTEGER PRIMARY KEY AUTOINCREMENT,
                                        key   VARCHAR(50) UNIQUE NOT NULL,
                                        value VARCHAR(255)
                                    )
                                    """))

    if not Setting.query.filter_by(key='branch_open').first():
        set_setting('branch_open', '1')

    if db.engine.dialect.name == "sqlite":
        existing_columns = {
            column["name"]
            for column in inspect(db.engine).get_columns("orders")
        }
        missing_columns = {
            "prep_minutes": "INTEGER",
            "delivery_minutes": "INTEGER",
            "prep_started_at": "DATETIME",
            "user_id": "INTEGER",
        }

        with db.engine.begin() as connection:
            for column_name, column_type in missing_columns.items():
                if column_name not in existing_columns:
                    connection.execute(text(
                        f"ALTER TABLE orders ADD COLUMN "
                        f"{column_name} {column_type}"
                    ))

        existing_item_cols = {
            column["name"]
            for column in inspect(db.engine).get_columns("order_items")
        }
        if "modifiers" not in existing_item_cols:
            with db.engine.begin() as connection:
                connection.execute(text("ALTER TABLE order_items ADD COLUMN modifiers JSON"))

        existing_user_cols = {
            column["name"]
            for column in inspect(db.engine).get_columns("users")
        }
        with db.engine.begin() as connection:
            if "phone" not in existing_user_cols:
                connection.execute(text("ALTER TABLE users ADD COLUMN phone VARCHAR(15)"))
            if "name" not in existing_user_cols:
                connection.execute(text("ALTER TABLE users ADD COLUMN name VARCHAR(100) DEFAULT 'مشتری زیتون'"))
            if "birth_date" not in existing_user_cols:
                connection.execute(text("ALTER TABLE users ADD COLUMN birth_date VARCHAR(50)"))
            if "points" not in existing_user_cols:
                connection.execute(text("ALTER TABLE users ADD COLUMN points INTEGER DEFAULT 0"))
            if "wallet" not in existing_user_cols:
                connection.execute(text("ALTER TABLE users ADD COLUMN wallet FLOAT DEFAULT 0.0"))
            if "level" not in existing_user_cols:
                connection.execute(text("ALTER TABLE users ADD COLUMN level VARCHAR(20) DEFAULT 'برنزی'"))

        existing_product_cols = {
            column["name"]
            for column in inspect(db.engine).get_columns("product")
        }
        with db.engine.begin() as connection:
            if "is_available" not in existing_product_cols:
                connection.execute(text(
                    "ALTER TABLE product ADD COLUMN is_available BOOLEAN DEFAULT 1 NOT NULL"
                ))
                connection.execute(text(
                    "UPDATE product SET is_available = 1 WHERE is_available IS NULL"
                ))

        if "contact_messages" not in existing_tables:
            with db.engine.begin() as connection:
                connection.execute(text("""
                                        CREATE TABLE contact_messages
                                        (
                                            id         INTEGER PRIMARY KEY AUTOINCREMENT,
                                            name       VARCHAR(100)      NOT NULL,
                                            phone      VARCHAR(20)       NOT NULL,
                                            message    TEXT              NOT NULL,
                                            created_at DATETIME,
                                            is_read    BOOLEAN DEFAULT 0 NOT NULL
                                        )
                                        """))

    all_users = User.query.all()
    for u in all_users:
        correct_tier = calculate_membership_tier(u.points or 0)
        if u.level != correct_tier:
            u.level = correct_tier
    db.session.commit()

    if not User.query.filter_by(username="admin").first():
        initial_password = (
                os.environ.get("INITIAL_ADMIN_PASSWORD")
                or secrets.token_urlsafe(16)
        )
        default_admin = User(username="admin", role="Admin")
        default_admin.set_password(initial_password)
        db.session.add(default_admin)
        db.session.commit()
        print(f"Initial admin created: admin / {initial_password}")

if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5001)
