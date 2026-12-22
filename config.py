from dotenv import load_dotenv
load_dotenv()

import os

class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "default")
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL", "sqlite:///estore.db")
    MAX_CONTENT_LENGTH = 64 * 1024 * 1024

    SHOP_NAME = "My_Store"
    ACCENT_COLOR = "#FF5733"
    SHOP_DESCRIPTION = "Welcome to My_Store! We offer a wide range of products to meet your needs."
    BACKGROUND_COLOR = "#F5F5F5"
    DELIVERY_FEE = {"home": 800, "stop-desk": 500}

    TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")
    TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")

    WTF_CSRF_TIME_LIMIT = None

    SIZES = list(range(36, 45))

    
