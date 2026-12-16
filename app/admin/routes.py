from functools import wraps
from flask import Blueprint, request, url_for, redirect, flash, session, render_template, current_app
from werkzeug.security import check_password_hash
from ..extensions import db
from sqlalchemy import func
from ..models import Admin, Order, Product, Variant, OrderItem
import re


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
    }
    recent = Order.query.order_by(Order.created_at.desc()).limit(5).all()
    return render_template('admin/dashboard.html', stats=stats, recent=recent)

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

@admin.route('/products')
@login_required
def products():
    items = Product.query.order_by(Product.id.desc()).all()
    return render_template('admin/products.html', products=items)

COLOR_KEY = re.compile(r"^color-(\d+)-name$")

def read_color_blocks(form,sizes):
    indexes = []
    for key in form:
        match = COLOR_KEY.match(key)
        if match:
            indexes.append(int(match.group(1)))
    indexes.sort()

    blocks = []
    for i in indexes:
        name = form.get(f'color-{i}-name', '').strip()
        quantity = form.get(f'color-{i}-quantity', '').strip()
        per_size = {}
        for s in sizes:
            n = form.get(f'color-{i}-size-{s}', type=int)
            if n:
                per_size[s] = n
        if name or quantity or per_size:
            blocks.append({'name':name, 'quantity':quantity, 'sizes':per_size})
    return blocks


@admin.route('/products/new', methods=['GET', 'POST'])
@admin.route('/products/<int:product_id>/edit', methods=['GET', 'POST'])
@login_required
def product_form(product_id=None):
    product = db.get_or_404(Product, product_id) if product_id else None
    is_new = product is None

    if request.method == 'POST':
        values = {f: request.form.get(f,"").strip() for f in FORM_FIELDS}
        values['is_active'] = 'is_active' in request.form
        price = request.form.get('price', type=int)
        colors = parse_colors(values['colors'])
        sizes = parse_sizes(values['sizes'])

        error = None
        if not values['name'] or len(values['name']) > 120:
            error = 'enter a name.'
        elif price is None or price <= 0:
            error = 'enter a valid price.'
        elif not colors or any(len(c) > 30 for c in colors):
            error = 'choose at least one color.'
        elif not sizes:
            error = 'choose a size.'
        elif len(colors) * len(sizes) > 200:
            error = "Too many color and size combinations."
        elif len(values["image"]) > 300:
            error = "The image link is too long."

        if error:
            flash(error)
            return render_template('admin/product_form.html', product=product, values=values, **stock_context(product))
        if is_new:
            product = Product()
            db.session.add(product)

        product.name = values['name']
        product.price = price
        product.description = values['description']
        product.image = values['image'] or None
        product.is_active = values['is_active']

    # stock numbers
        for v in product.variants:
            quantity = request.form.get(f'stock_{v.id}', type = int)
            if quantity is not None:
                v.stock = max(quantity, 0)

        keep_colors = {c.lower() for c in colors}
        for v in list(product.variants):
            if v.color not in keep_colors or v.sizes not in sizes:
                product.variants.remove(v)

    # adding new colors/sizes combination when stock is 0

        existing = {(v.color.lower(), v.size) for v in product.variants}
        for color in colors:
            for size in sizes:
                if (color.lower(), size) not in existing:
                    product.variants.append(Variant(color=color, size=size, stock=0))

        db.session.commit()

        if is_new:
            flash('Produit created, add colors & sizes for each stock')
            return redirect(url_for('admin.product_form', product_id=product_id))
        flash('Product successfuly saved.')
        return redirect(url_for('admin.products'))

    return render_template('admin/product_form.html', product=product, values=form_values(product), **stock_context(product))

@admin.route('/product/<int:product_id>/toggle', methods=['POST'])
@login_required
def product_toggle(product_id):
    product = db.get_or_404(Product, product_id)
    product.is_active = not product.is_active
    db.session.commit()
    flash(f'{product.name} is now {'visible' if product.is_active else 'hidden'}')
    return redirect(url_for('admin.products'))

#Deleting a product

@admin.route('/products/<int:product_id>/delete', methods=['POST'])
@login_required
def product_delete(product_id):
    product=db.get_or_404(Product, product_id)
    name = product.name
    if OrderItem.query.filter_by(product_id=product_id).first():
        flash('this product has orders, hide it instead')
        return redirect(url_for('admin.products'))
    db.session.delete(product)
    db.session.commit()
    flash(f'{name} deleted.')
    return redirect(url_for('admin.products'))




    
    









