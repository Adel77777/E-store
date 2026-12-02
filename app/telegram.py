import html
import requests
from flask import current_app

def send_telegram_message(text):
    chat_id = current_app.config.get("TELEGRAM_CHAT_ID")
    token = current_app.config.get("TELEGRAM_BOT_TOKEN")
    url = f"https://api.telegram.org/bot{token}/sendMessage"

    if not token or not chat_id:
        current_app.logger.warning("Telegram bot token or chat ID is not set.")
        return False
    
    try:
        r = requests.post(url, data={"chat_id": chat_id, "text": text}, json={"parse_mode": "HTML"}, timeout=5)
        r.raise_for_status()
        return True
    except requests.exceptions.RequestException as e:
        current_app.logger.error("Telegram failed: %s", type(err).__name__)
        return False

def notify_new_order(order):
    e = html.escape
    lines = "\n".join(
        f"• {e(i.name)} - {e(i.color)}, size {i.size} x{i.quantity}" for i in order.items
    )
    place = e(order.wilaya) + (f" - {e(order.commune)}" if order.commune else "")
    text = (
        f"<b>New order #{order.id}</b>\n"
        f"Name: {e(order.name)}\n"
        f"Phone: {e(order.phone)}\n"
        f"Location: {place}\n"
        f"Address: {e(order.address)}\n\n"
        f"{lines}\n\n"
        f"Total: {order.total_price:,} DA (delivery {order.delivery_fee:,} DA)"
    )
    return send_telegram_message(text)

    
