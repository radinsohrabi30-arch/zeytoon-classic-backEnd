import os
from datetime import datetime
from zoneinfo import ZoneInfo
from flask import Flask, render_template, redirect, url_for, request, flash, jsonify, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from flask_cors import CORS

app = Flask(__name__)
app.config['SECRET_KEY'] = 'zeytoon-super-secret-key-12345'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///zeytoon.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = os.path.join('static', 'uploads')
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# فعال‌سازی کامل CORS برای ارتباط با فرانت‌اند (Next.js)
CORS(app, resources={r"/*": {"origins": "*"}})

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message = 'لطفاً ابتدا وارد حساب کاربری خود شوید.'
login_manager.login_message_category = 'warning'


def tehran_now():
    return datetime.now(ZoneInfo("Asia/Tehran"))


# ==================== Models ====================

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(50), default='Admin')

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class ActivityLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    action = db.Column(db.String(255), nullable=False)
    timestamp = db.Column(db.DateTime, default=tehran_now, nullable=False)


class Product(db.Model):
    __tablename__ = 'product'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    price = db.Column(db.Float, nullable=False)
    image = db.Column(db.String(200), nullable=True)
    description = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=tehran_now)


class GalleryImage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    filename = db.Column(db.String(200), nullable=False)
    uploaded_at = db.Column(db.DateTime, default=tehran_now)


class Order(db.Model):
    __tablename__ = 'orders'
    id = db.Column(db.Integer, primary_key=True)
    customer_name = db.Column(db.String(100), nullable=False)
    customer_phone = db.Column(db.String(20), nullable=False)
    address = db.Column(db.Text, nullable=True)
    order_type = db.Column(db.String(50), default='delivery')  # delivery / dine-in / take-away
    status = db.Column(db.String(30), default='pending')  # pending, confirmed, preparing, sent, delivered, canceled
    total_price = db.Column(db.Float, default=0.0)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=tehran_now)

    # زمان‌های آماده‌سازی و ارسال
    prep_minutes = db.Column(db.Integer, nullable=True)
    delivery_minutes = db.Column(db.Integer, nullable=True)

    items = db.relationship('OrderItem', backref='order', cascade='all, delete-orphan', lazy=True)


class OrderItem(db.Model):
    __tablename__ = 'order_items'
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=False)
    product_id = db.Column(db.Integer, nullable=True)
    product_name = db.Column(db.String(100), nullable=False)
    qty = db.Column(db.Integer, default=1)
    unit_price = db.Column(db.Float, default=0.0)
    line_total = db.Column(db.Float, default=0.0)


def log_activity(action_text):
    if current_user.is_authenticated:
        log = ActivityLog(user_id=current_user.id, action=action_text)
        db.session.add(log)
        db.session.commit()


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# ==================== Static / Uploads ====================

@app.route('/uploads/<path:filename>')
def serve_uploads(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)


# ==================== Auth Routes ====================

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            login_user(user)
            log_activity("ورود به سیستم")
            flash('خوش آمدید!', 'success')
            return redirect(url_for('dashboard'))
        flash('نام کاربری یا رمز عبور اشتباه است.', 'danger')
    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    log_activity("خروج از سیستم")
    logout_user()
    flash('با موفقیت خارج شدید.', 'info')
    return redirect(url_for('login'))


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        confirm_password = request.form.get('confirm_password', '').strip()

        if not username or not password:
            flash('لطفاً همه فیلدها را پر کنید.', 'danger')
            return redirect(url_for('register'))

        if User.query.filter_by(username=username).first():
            flash('این نام کاربری قبلاً انتخاب شده است.', 'danger')
            return redirect(url_for('register'))

        if password != confirm_password:
            flash('رمز عبور و تکرار آن یکسان نیستند.', 'danger')
            return redirect(url_for('register'))

        new_user = User(username=username)
        new_user.set_password(password)
        db.session.add(new_user)
        db.session.commit()

        flash('حساب کاربری ساخته شد. اکنون وارد شوید.', 'success')
        return redirect(url_for('login'))

    return render_template('register.html')


@app.route('/change-password', methods=['GET', 'POST'])
@login_required
def change_password():
    if request.method == 'POST':
        old_password = request.form.get('old_password', '').strip()
        new_password = request.form.get('new_password', '').strip()
        confirm_password = request.form.get('confirm_password', '').strip()

        if not current_user.check_password(old_password):
            flash('رمز عبور فعلی نادرست است.', 'danger')
        elif new_password != confirm_password:
            flash('رمز جدید با تکرار آن یکسان نیست.', 'warning')
        elif len(new_password) < 6:
            flash('رمز عبور باید حداقل ۶ کاراکتر باشد.', 'warning')
        else:
            current_user.set_password(new_password)
            db.session.commit()
            log_activity("تغییر رمز عبور کاربر")
            flash('رمز عبور با موفقیت به‌روزرسانی شد.', 'success')
            return redirect(url_for('dashboard'))

    return render_template('change_password.html')


# ==================== Dashboard & Products ====================

@app.route('/')
@login_required
def dashboard():
    total_products = Product.query.count()
    total_admins = User.query.count()
    total_images = GalleryImage.query.count()
    total_orders = Order.query.count()
    pending_orders = Order.query.filter_by(status='pending').count()

    logs = ActivityLog.query.order_by(ActivityLog.timestamp.desc()).limit(10).all()
    recent_products = Product.query.order_by(Product.created_at.desc()).limit(5).all()
    recent_orders = Order.query.order_by(Order.created_at.desc()).limit(5).all()

    return render_template(
        'dashboard.html',
        total_admins=total_admins,
        total_products=total_products,
        total_images=total_images,
        total_orders=total_orders,
        pending_orders=pending_orders,
        logs=logs,
        recent_products=recent_products,
        recent_orders=recent_orders
    )


@app.route('/add-product', methods=['GET', 'POST'])
@login_required
def add_product():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        price = float(request.form.get('price', 0))
        category = request.form.get('category', '').strip()
        description = request.form.get('description', '').strip()

        file = request.files.get('image')
        filename = None
        if file and file.filename != '':
            filename = secure_filename(file.filename)
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))

        new_product = Product(name=name, price=price, category=category, description=description, image=filename)
        db.session.add(new_product)
        db.session.commit()

        log_activity(f"محصول جدید اضافه شد: {name}")
        flash('محصول با موفقیت اضافه شد.', 'success')
        return redirect(url_for('add_product'))

    all_products = Product.query.all()
    return render_template('add_product.html', products=all_products)


@app.route('/edit-product/<int:id>', methods=['GET', 'POST'])
@login_required
def edit_product(id):
    product = Product.query.get_or_404(id)
    if request.method == 'POST':
        product.name = request.form.get('name', '').strip()
        product.category = request.form.get('category', '').strip()
        product.price = float(request.form.get('price', 0))
        product.description = request.form.get('description', '').strip()

        file = request.files.get('image')
        if file and file.filename != '':
            filename = secure_filename(file.filename)
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
            product.image = filename

        db.session.commit()
        log_activity(f"محصول ویرایش شد: {product.name}")
        flash('محصول با موفقیت ویرایش شد.', 'success')
        return redirect(url_for('add_product'))
    return render_template('edit_product.html', product=product)


@app.route('/delete-product/<int:product_id>', methods=['POST'])
@login_required
def delete_product(product_id):
    product = Product.query.get_or_404(product_id)
    p_name = product.name
    db.session.delete(product)
    db.session.commit()
    log_activity(f"محصول حذف شد: {p_name}")
    flash('محصول با موفقیت حذف شد.', 'success')
    return redirect(url_for('add_product'))


# ==================== Gallery ====================

@app.route('/image/upload', methods=['GET', 'POST'])
@login_required
def upload_image():
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        file = request.files.get('image')
        if file and file.filename != '':
            filename = secure_filename(file.filename)
            unique_filename = f"gallery_{datetime.now().strftime('%Y%m%d%H%M%S')}_{filename}"
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], unique_filename))

            img = GalleryImage(title=title, filename=unique_filename)
            db.session.add(img)
            db.session.commit()
            log_activity(f"آپلود عکس جدید در گالری: {title}")
            flash('تصویر با موفقیت در گالری بارگذاری شد.', 'success')
            return redirect(url_for('upload_image'))
        flash('لطفاً یک تصویر انتخاب کنید.', 'warning')

    images = GalleryImage.query.order_by(GalleryImage.uploaded_at.desc()).all()
    return render_template('upload_image.html', images=images)


@app.route('/delete-image/<int:id>', methods=['POST'])
@login_required
def delete_image(id):
    img = GalleryImage.query.get_or_404(id)
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], img.filename)
    if os.path.exists(file_path):
        os.remove(file_path)

    log_activity(f"حذف تصویر از گالری: {img.title}")
    db.session.delete(img)
    db.session.commit()
    flash('تصویر با موفقیت حذف شد.', 'success')
    return redirect(url_for('upload_image'))


# ==================== Orders (Admin Management) ====================

ADMIN_ORDER_STATUSES = ["pending", "confirmed", "preparing", "sent", "delivered", "canceled"]


@app.route('/orders')
@login_required
def admin_orders():
    status = request.args.get("status", "").strip()
    query = Order.query
    if status and status in ADMIN_ORDER_STATUSES:
        query = query.filter_by(status=status)
    orders = query.order_by(Order.created_at.desc()).all()

    return render_template(
        "admin_orders.html",
        orders=orders,
        status=status,
        statuses=ADMIN_ORDER_STATUSES
    )


@app.route('/orders/<int:order_id>/status', methods=['POST'])
@login_required
def admin_order_set_status(order_id):
    order = Order.query.get_or_404(order_id)
    new_status = request.form.get("status", "").strip()
    if new_status in ADMIN_ORDER_STATUSES:
        order.status = new_status
        db.session.commit()
        log_activity(f"تغییر وضعیت سفارش #{order.id} به {new_status}")
        flash('وضعیت سفارش تغییر کرد.', 'success')
    else:
        flash('وضعیت نامعتبر است.', 'danger')
    return redirect(request.referrer or url_for('admin_orders'))


@app.route('/orders/<int:order_id>/set-times', methods=['POST'])
@login_required
def admin_order_set_times(order_id):
    order = Order.query.get_or_404(order_id)
    prep = request.form.get("prep_minutes", "").strip()
    delivery = request.form.get("delivery_minutes", "").strip()

    order.prep_minutes = int(prep) if prep.isdigit() else None
    order.delivery_minutes = int(delivery) if delivery.isdigit() else None

    # هنگام ثبت زمان، سفارش به طور خودکار به "در حال آماده‌سازی" تغییر می‌کند
    if order.status == 'pending':
        order.status = 'preparing'

    db.session.commit()
    log_activity(f"تنظیم زمان آماده‌سازی ({order.prep_minutes} دقیقه) و ارسال برای سفارش #{order.id}")
    flash("زمان‌های سفارش با موفقیت ثبت شد.", "success")
    return redirect(request.referrer or url_for("admin_orders"))


@app.route('/orders/<int:order_id>/confirm', methods=['POST'])
@login_required
def admin_order_confirm(order_id):
    order = Order.query.get_or_404(order_id)
    order.status = 'confirmed'
    db.session.commit()
    log_activity(f"تایید سفارش #{order.id}")
    flash('سفارش تایید شد.', 'success')
    return redirect(request.referrer or url_for('admin_orders'))


@app.route('/orders/<int:order_id>/cancel', methods=['POST'])
@login_required
def admin_order_cancel(order_id):
    order = Order.query.get_or_404(order_id)
    order.status = 'canceled'
    db.session.commit()
    log_activity(f"لغو سفارش #{order.id}")
    flash('سفارش لغو شد.', 'warning')
    return redirect(request.referrer or url_for('admin_orders'))


# ==================== Customer Order Tracking (اسنپ‌فود استایل) ====================

@app.route('/order-tracking/<int:order_id>')
def order_tracking(order_id):
    order = Order.query.get_or_404(order_id)
    return render_template('order_tracking.html', order=order)


@app.route('/api/order-status/<int:order_id>')
def api_order_status(order_id):
    order = Order.query.get_or_404(order_id)
    return {
        "status": order.status,
        "prep_minutes": order.prep_minutes or 0,
        "delivery_minutes": order.delivery_minutes or 0,
        "total_minutes": (order.prep_minutes or 0) + (order.delivery_minutes or 0)
    }


# ==================== Public APIs (For Next.js Frontend) ====================

@app.route('/api/gallery', methods=['GET'])
def get_gallery_api():
    try:
        images = GalleryImage.query.order_by(GalleryImage.id.desc()).all()
        gallery_data = [{
            "id": img.id,
            "title": img.title,
            "imageUrl": f"/uploads/{img.filename}",
            "tag": getattr(img, 'tag', 'فضای رستوران')
        } for img in images]
        return jsonify({"success": True, "images": gallery_data}), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e), "images": []}), 500


@app.route('/api/menu', methods=['GET'])
def get_menu_api():
    products = Product.query.all()
    categories_set = set(p.category for p in products if p.category)
    categories = [{"id": "all", "label": "همه"}] + [
        {"id": cat, "label": cat} for cat in categories_set
    ]

    items = [{
        "id": p.id,
        "title": p.name,
        "category": p.category,
        "price": int(p.price) if p.price else 0,
        "description": p.description or "",
        "image": f"http://127.0.0.1:5000/uploads/{p.image}" if p.image else "🍲",
        "score": "۴.۹",
        "prepTime": "۲۰-۳۰ دقیقه"
    } for p in products]

    return jsonify({
        "categories": categories,
        "items": items
    })


@app.route('/api/orders', methods=['POST'])
def api_create_order():
    data = request.get_json(force=True, silent=True) or {}

    customer_name = (data.get("customer_name") or "").strip()
    customer_phone = (data.get("customer_phone") or "").strip()
    address = (data.get("address") or "").strip()
    order_type = (data.get("order_type") or "delivery").strip()
    notes = (data.get("notes") or "").strip()
    items = data.get("items") or []

    if not customer_name or not customer_phone:
        return jsonify({"ok": False, "error": "نام و شماره همراه الزامی است"}), 400
    if not isinstance(items, list) or len(items) == 0:
        return jsonify({"ok": False, "error": "سبد خرید نمی‌تواند خالی باشد"}), 400

    total_price = 0
    order_items_objs = []
    for it in items:
        p_name = (it.get("product_name") or "").strip()
        p_id = it.get("product_id")
        qty = int(it.get("qty") or 0)
        unit_price = float(it.get("unit_price") or 0)

        if not p_name or qty <= 0:
            return jsonify({"ok": False, "error": "اطلاعات یکی از آیتم‌ها نامعتبر است"}), 400

        line_total = qty * unit_price
        total_price += line_total

        order_items_objs.append(
            OrderItem(
                product_id=p_id,
                product_name=p_name,
                qty=qty,
                unit_price=unit_price,
                line_total=line_total
            )
        )

    new_order = Order(
        customer_name=customer_name,
        customer_phone=customer_phone,
        address=address,
        order_type=order_type,
        notes=notes,
        total_price=total_price,
        status='pending',
        items=order_items_objs
    )

    db.session.add(new_order)
    db.session.commit()

    return jsonify({
        "ok": True,
        "order_id": new_order.id,
        "total_price": total_price,
        "status": new_order.status
    }), 201


# ==================== Init & Run ====================

with app.app_context():
    db.create_all()
    if not User.query.filter_by(username='admin').first():
        default_admin = User(username='admin')
        default_admin.set_password('admin123')
        db.session.add(default_admin)
        db.session.commit()
        print("Default admin created: admin / admin123")

if __name__ == '__main__':
    app.run(debug=True, host='127.0.0.1', port=5000)
