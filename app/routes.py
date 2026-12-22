import re
from flask import( Blueprint, render_template, current_app, abort, request, redirect, url_for, flash, session)
from .extensions import db
from .models import Product, Variant, Order, OrderItem
from .wilayas import WILAYAS
from .telegram import notify_new_order


main = Blueprint('main', __name__)

PHONE_REGEX = r'^0[567]\d{8}$'

def clean_phone_number(phone):
    digits = re.sub(r"[^\d+]", "", phone or "")
    if digits.startswith("+213"):
        digits = "0" + digits[4:]
    elif digits.startswith("00213"):
        digits = "0" + digits[5:]
    return digits

@main.route('/')
def index():
    featured = (Product.query.filter_by(is_active=True).order_by(Product.id.desc()).limit(4).all())
    return render_template('index.html', featured=featured)

@main.route('/shop')
def shop():
    products = (Product.query.filter_by(is_active=True).all())
    return render_template('shop.html', products=products)

@main.route('/product/<int:product_id>')
def product(product_id):
    item = db.get_or_404(Product, product_id)
    if not item.is_active:
        abort(404)
    in_stock = [v for v in item.variants if v.stock > 0]
    colors = sorted({v.color for v in in_stock})
    sizes = sorted({v.size for v in in_stock})
    images = [{"url": i.url, "color": (i.color or "").strip().lower()} for i in item.images]
    available = {}
    for v in item.variants:
        if v.stock > 0:
            available.setdefault(v.color, []).append(v.size)
    for sizes_list in available.values():
        sizes_list.sort()
    if not images:
        images = [{"url": item.image, "color": ""}]
    return render_template('product.html', product=item, colors=colors, sizes=sizes, wilayas=WILAYAS, images=images, available=available)

@main.route('/order', methods=['POST'])
def create_order():
    if request.form.get("website"):
        return redirect(url_for('main.index'))
    
    product_id = request.form.get('product_id', type=int)
    color = request.form.get('color')
    size = request.form.get('size', type=int)
    quantity = request.form.get('quantity', type=int)

    name = request.form.get('name')
    phone = clean_phone_number(request.form.get('phone'))
    wilaya = request.form.get('wilaya')
    commune = request.form.get('commune')
    address = request.form.get('address')

    back = redirect(url_for('main.product', product_id=product_id))

    item = db.session.get(Product, product_id) if product_id else None
    if item is None or not item.is_active:
        flash("This product is not available.")
        return redirect(url_for('main.shop'))
    
    if not name or len(name) < 2:
        flash("Please enter a valid name.")
        return back
    if not re.match(PHONE_REGEX, phone):
        flash("Please enter a valid phone number.")
        return back
    if wilaya not in WILAYAS:
        flash("Please select a valid wilaya.")
        return back
    if not address:
        flash("Please enter a valid address.")
        return back

    variant = Variant.query.filter_by(product_id=product_id, color=color, size=size).first()
    if variant is None or variant.stock < quantity:
        flash("This color/size is not available")
        return back
    
    unit_price = item.price
    fee = current_app.config["DELIVERY_FEE"]

    order = Order(name=name, phone=phone, wilaya=wilaya, commune=commune, address=address, delivery_fee=fee, total_price=unit_price * quantity + fee)
    order.items.append(OrderItem(product_id=item.id, name=item.name, color=color, size=size, quantity=quantity, unit_price=unit_price))
    variant.stock -= quantity

    db.session.add(order)
    db.session.commit()

    notify_new_order(order)
    
    session["last_order"] = order.id
    return redirect(url_for("main.thanks", order_id=order.id))

@main.route('/thanks/<int:order_id>')
def thanks(order_id):
    if session.get('last_order') != order_id:
        abort(404)
    order = db.get_or_404(Order, order_id)
    return render_template('thanks.html', order=order)
    

