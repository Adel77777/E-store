from functools import wraps
from flask import Blueprint, request, url_for, redirect, flash, session, render_template
from werkzeug.security import check_password_hash
from ..extensions import db
from sqlalchemy import func
from ..models import Admin, Order, OrderItem, Product, Variant

admin = Blueprint('admin', __name__)

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get('admin_id'):
            return redirect(url_for('admin.login', next=request.url))
        return view(*args, **kwargs)
    return wrapped

def safe_redirect(target):
    if target and target.startswith('/') and not target.startswith('//'):
        return target
    return None

@admin.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = Admin.query.filter_by(username=username).first()
        if user and check_password_hash(user.password_hash, password):
            session.clear()
            session['admin_id'] = user.id
            return redirect(safe_redirect(request.args.get('next')) or url_for('admin.dashboard'))
        flash('Invalid username or password')
    return render_template('admin/login.html')
    
@admin.route('/logout', methods=['POST'])
def logout():
    session.clear()
    return redirect(url_for('admin.login'))

@admin.route('/')
@login_required
def dashboard():
    stats = {
        'total_orders': Order.query.count(),
        'total_products': Product.query.count(),
        'new_orders': Order.query.filter_by(status='new').count(),
        'in_stock': db.session.query( func.coalesce(func.sum(Variant.stock), 0)).scalar();
    }
    recent = Order.query.order_by(Order.created_at.desc()).limit(5).all()
    low_stock = (Variant.query.join(Product).filter(Product.is_active.is_(True), Variant.stock.between(1,2)).order_by(Variant.Stock, Variant.product_id).limit(10).all())
    return render_template('admin/dashboard.html', stats=stats, recent=recent, low_stock=low_stock)

STATUSES = ['new', 'processing', 'shipped', 'delivered', 'cancelled']

def stock_adjust(order, direction):
    lines = []
    for item in order.items:
        variant = Variant.query.filter_by(product_id=item.product_id, color=item.color, size=item.size).first()
        lines.append((variant, item.quantity))

    if direction < 0 and any(v is None or v.stock < quantity for v, quantity in lines):
        return False
    for variant, quantity in lines:
        if variant is not None:
            variant.stock += direction * quantity
    return True

@admin.route('/orders')
@login_required
def orders():
    status = request.args.get("status", "")
    page = request.args.get("page", 1, type=int)
    query = Order.query.order_by(Order.id.desc())

    if status in STATUSES:
        query = query.filter_by(status=status)
    else:
        status = ""
    
    pagination = query.paginate(page=page, per_page=10, error_out=False)
    counts = dict(db.session.query(Order.status, func.count(Order.id)).group_by(Order.status).all())
    return render_template('admin/orders.html', pagination=pagination, counts=counts, current_status=status, statuses=STATUSES)

@admin.route('/orders/<int:order_id>')
@login_required
def order_detail(order_id):
    order = db.get_or_404(Order, order_id)
    return render_template('admin/order_detail.html', order=order, statuses=STATUSES)

@admin.route('/orders/<int:order_id>/status', methods=['POST'])
@login_required
def update_status(order_id):
    order = db.get_or_404(Order, order_id)
    back = redirect(url_for('admin.order_detail', order_id=order_id))

    new_status = request.form.get('status', '')
    if new_status not in STATUSES:
        flash("unkown status")
        return back
    if new_status == order.status:
        return back
    if new_status == 'cancelled':
        stock_adjust(order, +1)
    elif order.status == 'cancelled':
        if not stock_adjust(order, -1):
            flash("Not enough stock to restore this order")
            return back
    
    order.status = new_status
    db.session.commit()
    flash(f"Order #{order.id} status update to {new_status}.")
    return back







