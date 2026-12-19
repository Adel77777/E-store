from functools import wraps
from flask import Blueprint, request, url_for, redirect, flash, session, render_template, current_app
from werkzeug.security import check_password_hash
from ..extensions import db
from sqlalchemy import func
from ..models import Admin, Order, Product, Variant, OrderItem
import re
from ..image import save_product_image, delete_product_image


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

STATUSES = ['new', 'shipped', 'delivered', 'cancelled']

def stock_adjust(order, direction):
    lines = []
    for item in order.items:
        variant = None
        if item.product_id:
            variant = (Variant.query.filter(Variant.product_id == item.product_id, func.lower(Variant.color) == (item.color or "").lower(), Variant.size == item.size).first())
        lines.append((variant, item))

    if direction < 0 and any(v is None or v.stock < i.quantity for v, i in lines):
        return False
    for variant, item in lines:
        if variant is not None:
            variant.stock += direction * item.quantity
        elif direction > 0 and item.product_id and db.session.get(Product, item.product_id):
            db.session.add(Variant(product_id=item.product_id, color=item.color, size=item.size, stock=item.quantity))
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

def validate_blocks(blocks):
    if not blocks:
        return "Ajouter au moin une couleur avec quantité"
    seen = set()
    for b in blocks:
        if not b['name'] :
            return "Ajouter le nom de couleur"
        if b['name'].lower() in seen:
            return f'{b['name']} apparait deux fois'
        seen.add(b['name'].lower())
        if not b['quantity'].isdigit() or int(b['quantity']) <= 0:
            return f"Entrer le nombre total pour cette {b['name']}."
        if any (n < 0 for n in b['sizes'].values()):
            return f"{b['name']} les tailles ne devrait pas etre négative"
        distributed = sum(b['sizes'].values())
        if distributed != int(b['quantity']):
            return (f'{b['name']}: le total est {b['quantity']} pairs mais vous avez distribuer' 
                                f'{distributed}  à travèrs les tailles')
    return None

def blocks_from_products(product):
    by_color = {}
    for v in product.variants:
        if v.stock > 0:
            by_color.setdefault(v.color, {})[v.size] = v.stock
    return [{'name': color, 'quantity': str(sum(per_size.values())), 'sizes':per_size}
            for color, per_size in sorted(by_color.items())]

def apply_block(product, blocks):
    wanted = {}
    for b in blocks:
        for size, n in b['sizes'].items():
            wanted[(b["name"].lower(), size)] = (b["name"], n)
    keep_colors = {b["name"].lower() for b in blocks}

    for v in list(product.variants):
        key = (v.color.lower(), v.size)
        if v.color.lower() not in keep_colors:
            product.variants.remove(v)
        elif key in wanted:
            v.color, v.stock = wanted.pop(key)
        else:
            v.stock = 0
    for (_, size), (name, n) in wanted.items():
        product.variants.append(Variant(color=name, size=size, stock=n))



@admin.route('/products/new', methods=['GET', 'POST'])
@admin.route('/products/<int:product_id>/edit', methods=['GET', 'POST'])
@login_required
def product_form(product_id=None):
    product = db.get_or_404(Product, product_id) if product_id else None
    is_new = product is None

    sizes = set(current_app.config['SIZES'])
    if product:
        sizes != {v.size for v in product.variants}
    sizes = sorted(sizes)

    if product:
        values = {
            "name":product.name, "price": int(product.price),
            "description": product.description, "image": product.image,
            "is_active": product.is_active
        }
        blocks = blocks_from_products(product)
    else:
        values = {"name": "", "price": "", "description": "", "image": "", "is_active": True}
        blocks = []
    
    if request.method == 'POST':
        values = {
            "name": request.form.get("name", "").strip(),
            "price": request.form.get("price", "").strip(),
            "description": request.form.get("description", "").strip(),
            "image": request.form.get("image", "").strip(),
            "is_active": "is_active" in request.form
        }
        price = request.form.get('price', type=float)
        blocks = read_color_blocks(request.form, sizes)
        
        error = None
        if not values['name']:
            error = "Entrer un nom de couleur"
        elif price is None or price <= 0:
            error = "Entrer le prix du produit"
        else:
            error = validate_blocks(blocks)


        if error:
            flash(error)
            return render_template('admin/product_form.html', product=product, values=values, sizes=sizes, blocks=blocks)
        new_image = None
        upload = request.files.get('photo')
        if upload and upload.filename:
            try:
                new_image = save_product_image(upload)
            except ValueError as e:
                flash(str(e))
                return render_template('admin/product_form.html', product=product, values=values, sizes=sizes, blocks=blocks)
            

        if is_new:
            product = Product()
            db.session.add(product)
        old_image = product.image

        product.name = values['name']
        product.price = values['price']
        product.description = values['description']
        product.image = (new_image or values['image'] or "https://placehold.co/600x600/png?text=No+photo")
        product.is_active = values['is_active']
        apply_block(product, blocks)
        db.session.commit()
        if old_image and old_image != product.image:
            delete_product_image(old_image)

        flash('Produit créer.' if is_new else 'Produit sauvgardé')

        return redirect(url_for('admin.products'))

    return render_template('admin/product_form.html', product=product, values=values, sizes=sizes, blocks=blocks)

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
    image = product.image
    db.session.delete(product)
    db.session.commit()
    delete_product_image(image)
    flash(f'{name} deleted.')
    return redirect(url_for('admin.products'))




    
    









