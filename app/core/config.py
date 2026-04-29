from dotenv import load_dotenv
import os

load_dotenv()

class Settings:
    GOOGLE_API_KEY: str = os.getenv("GOOGLE_API_KEY", "")
    DB_URL: str = os.getenv("DB_URL_SSL", "")
    STOCK_API_KEY = os.getenv("STOCK_API_KEY", "")
    HUGGINGFACE_ACCESS_TOKEN = os.getenv('HUGGINGFACEHUB_ACCESS_TOKEN', "")
    GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")

settings = Settings()