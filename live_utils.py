from cybotrade.strategy import Strategy as BaseStrategy
from cybotrade.runtime import StrategyTrader
from cybotrade.models import RuntimeConfig, RuntimeMode, Exchange, OrderSide, OrderStatus, OrderParams, Position, PositionData, Symbol, TimeInForce
from cybotrade.permutation import Permutation
from datetime import datetime, timezone, timedelta
from logging.handlers import TimedRotatingFileHandler
import numpy as np
import pandas as pd
import logging
import colorlog
import asyncio
import requests
from dotenv import load_dotenv
import os

# Load enviroment variables
def load_env_api():
    load_dotenv()
    TG_BOT_CHAT_ID = os.getenv("CHAT_ID")
    TG_BOT_TOKEN = os.getenv("TELEGRAM_TOKEN")
    CYBOTRADE_API_KEY = os.getenv("YOUR_API_KEY")
    CYBOTRADE_API_SECRET = os.getenv("YOUR_API_SECRET") 
    return TG_BOT_CHAT_ID, TG_BOT_TOKEN, CYBOTRADE_API_KEY, CYBOTRADE_API_SECRET

# Send message to Telegram
def send_telegram_message(message, TG_BOT_CHAT_ID, TG_BOT_TOKEN):
    url = f"https://api.telegram.org/bot{TG_BOT_TOKEN}/sendMessage"
    data = {
        "chat_id": TG_BOT_CHAT_ID,
        "text": message
    }
    response = requests.post(url, data=data)
    if response.status_code != 200:
        logging.error(f"Failed to send message to Telegram: {response.text}")
