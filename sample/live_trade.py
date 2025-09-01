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

load_dotenv()
TG_BOT_CHAT_ID = os.getenv("CHAT_ID")
TG_BOT_TOKEN = os.getenv("TELEGRAM_TOKEN")
CYBOTRADE_API_KEY = os.getenv("YOUR_API_KEY")
CYBOTRADE_API_SECRET = os.getenv("YOUR_API_SECRET")

def send_telegram_message(message):
    url = f"https://api.telegram.org/bot{TG_BOT_TOKEN}/sendMessage"
    data = {
        "chat_id": TG_BOT_CHAT_ID,
        "text": message
    }
    response = requests.post(url, data=data)
    if response.status_code != 200:
        logging.error(f"Failed to send message to Telegram: {response.text}")

class Strategy(BaseStrategy):
    exchange = Exchange.BybitLinear
    bot_name = "longShortRatio_1m_minMaxScaling_meanReversion"
    symbol = Symbol(base="BTC", quote="USDT")
    qty = 0.01
    rolling_window = 5
    upper_threshold = 0.5  # Open long position when scaled value > 0.5
    lower_threshold = -0.5  # Open short position when scaled value < -0.5

    def __init__(self):
        handler = colorlog.StreamHandler()
        handler.setFormatter(
            colorlog.ColoredFormatter(f"%(log_color)s{Strategy.LOG_FORMAT}")
        )
        file_handler = TimedRotatingFileHandler(
            f'{self.bot_name}.log', when='h', backupCount=30
        )
        file_handler.setLevel(logging.INFO)
        file_handler.setFormatter(logging.Formatter(Strategy.LOG_FORMAT))
        super().__init__(log_level=logging.INFO, handlers=[handler, file_handler])


    async def on_datasource_interval(self, strategy, topic, data_list):
        lsr = self.data_map[topic][-1]['global_account_long_short_ratio']
        lsr = float(lsr)
        
        print(lsr)

        if lsr < self.lower_threshold:  
            order = await strategy.open(
                side=OrderSide.Buy,
                exchange=self.exchange,
                symbol=self.symbol,
                quantity=self.qty,
            )
            logging.info("Opened new long position.")

        elif lsr > self.upper_threshold:  
            order = await strategy.open(
                side=OrderSide.Sell,
                exchange=self.exchange,
                symbol=self.symbol,
                quantity=self.qty,
            )
            logging.info("Opened new short position.")
                
        if order:
            message = (f"Trade Alert:\n\n"
                    f"Symbol: {self.symbol.base}/{self.symbol.quote}\n"
                    f"Action: {'Long' if lsr > self.upper_threshold else 'Short'}\n"
                    f"Quantity: {self.qty}\n"
                    f"Scaled Value: {lsr:.2f}\n"
                    f"Timestamp: {datetime.now( timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M:%S MYT')}\n"
            )
    
            logging.info(message)
            send_telegram_message(message)

    def on_shutdown(self):
        logging.info("Strategy is shutting down...")

config = RuntimeConfig(
    mode=RuntimeMode.LiveTestnet,
    candle_topics=[],
    datasource_topics=["coinglass|futures/global-long-short-account-ratio/history?exchange=Bybit&symbol=BTCUSDT&interval=1m"],
    active_order_interval=5,
    initial_capital=10000.0,
    exchange_keys="credentials.json",
    data_count=100,
    api_key=CYBOTRADE_API_KEY,
    api_secret=CYBOTRADE_API_SECRET,
)

permutation = Permutation(config)
hyper_parameters = {}

async def start():
    await permutation.run(hyper_parameters, Strategy)

asyncio.run(start())
