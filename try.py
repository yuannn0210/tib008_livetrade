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
    symbol = Symbol(base="BTC", quote="USDT")
    log_file = 'try1mcandledata'
    qty = 0.01
    
    def __init__(self):
        handler = colorlog.StreamHandler()
        handler.setFormatter(
            colorlog.ColoredFormatter(f"%(log_color)s{Strategy.LOG_FORMAT}")
        )
        file_handler = TimedRotatingFileHandler(
            f'{self.log_file}.log', when='h', backupCount=30
        )
        file_handler.setLevel(logging.INFO)
        file_handler.setFormatter(logging.Formatter(Strategy.LOG_FORMAT))
        super().__init__(log_level=logging.INFO, handlers=[handler, file_handler])
    
    
    async def on_candle_closed(self, strategy, topic, symbol):
        
        candle_data = self.data_map[topic][-1]['close']
        
        print(candle_data)
        
        order = await strategy.open(
            exchange = self.exchange,
            side = OrderSide.Buy,
            quantity = 0.01,
            symbol = symbol
        )
        logging.info('placed an order')
        
        if order:
            message = (f"Exchange: {self.exchange}\n"
                       f"Symbol: {self.symbol.base}/{self.symbol.quote}\n"
                       f"Action: Buy\n"
                       f"Quantity: {self.qty}\n"
                       f"Candle Close Price: {candle_data}\n"  
                       f"Timestamp: {datetime.now( timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M:%S MYT')}\n"
            )
        
            logging.info(message)
            send_telegram_message(message)
            
        current_positions = await strategy.all_position(
            exchange = self.exchange
        )
        
        logging.info(f"Current Positions: {current_positions}")
        
        current_bal = await strategy.get_current_available_balance(
            exchange=self.exchange,
            symbol = symbol
        )
        
        logging.info(f"Current Available Balance: {current_bal}")
    

config = RuntimeConfig(
    mode=RuntimeMode.LiveTestnet,
    candle_topics=["bybit-linear|candle?symbol=BTCUSDT&interval=1m"],
    datasource_topics=[],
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
