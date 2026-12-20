import os
from dotenv import load_dotenv
from sqlalchemy import create_engine
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.env'))

def get_engine(pool_size=5):
    url = "mysql+pymysql://{u}:{p}@{h}:{port}/{db}?charset=utf8mb4".format(
        u=os.getenv('DB_USER', 'sbd'), p=os.getenv('DB_PASSWORD', ''), h=os.getenv('DB_HOST', '127.0.0.1'),
        port=os.getenv('DB_PORT', '3306'), db=os.getenv('DB_NAME', 'sbd_lab2'))
    return create_engine(url, pool_size=pool_size, max_overflow=5, pool_pre_ping=True, pool_recycle=1800)
