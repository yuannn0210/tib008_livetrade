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
from live_utils import load_env_api, send_telegram_message

# Load enviroment variables
TG_BOT_CHAT_ID, TG_BOT_TOKEN, CYBOTRADE_API_KEY, CYBOTRADE_API_SECRET = load_env_api()

class Strategy(BaseStrategy):
    
    # Strategy Settings
    exchange = Exchange.BybitLinear
    symbol = Symbol(base="BTC", quote="USDT")
    log_file = '02_alpha.log'
    quantity =  0.001
    
    # Set Parameter
    window_length = 110
    threshold = 0.4
    
    def __init__(self):
        handler = colorlog.StreamHandler()
        handler.setFormatter(colorlog.ColoredFormatter(f"%(log_color)s{Strategy.LOG_FORMAT}"))
        file_handler = TimedRotatingFileHandler(filename=self.log_file, when="h")
        file_handler.setLevel(logging.INFO)
        file_handler.setFormatter(logging.Formatter(Strategy.LOG_FORMAT))
        super().__init__(log_level=logging.INFO, handlers=[handler, file_handler])
    
    async def on_datasource_interval(self, strategy, topic, data_list):
        liq_data = self.data_map["coinglass|futures/liquidation/history?exchange=Bybit&symbol=BTCUSDT&interval=1m"]
        oi_data = self.data_map["coinglass|futures/open-interest/history?exchange=Bybit&symbol=BTCUSDT&interval=1m"]
        start_time = liq_data[-1]['start_time']
        
        liq_data = pd.DataFrame(liq_data)
        oi_data = pd.DataFrame(oi_data)

        # Convert to numeric
        liq_data["long_liquidation_usd"] = pd.to_numeric(liq_data["long_liquidation_usd"], errors="coerce")
        oi_data["close"] = pd.to_numeric(oi_data["close"], errors="coerce")

        # Calculate differences and ratios
        oi_data["close_oi_diff"] = oi_data["close"].diff()
        oi_data["long_liq_over_oi_diff"] = liq_data["long_liquidation_usd"] / oi_data["close_oi_diff"]
        
        # Build Min Max Scaling 
        oi_data['min'] = oi_data['long_liq_over_oi_diff'].rolling(window=self.window_length).min()
        oi_data['max'] = oi_data['long_liq_over_oi_diff'].rolling(window=self.window_length).max()
        oi_data['minmax'] = (oi_data['long_liq_over_oi_diff']-oi_data['min'])/(oi_data['max']-oi_data['min'] + 1e-8)
        
        # Min max array
        minmax_arr = oi_data['minmax'].to_numpy()
        
        # Get the current opened long position
        current_position = await strategy.position(exchange=self.exchange, symbol=self.symbol)
        

        # We assume that all no postiion is opened before running the bot
        # Entry Exit Logic: Trend Long Only
        if minmax_arr[-1] >= self.threshold and current_position.long.quantity == 0.0:
            await self.try_open_long(strategy, start_time, TG_BOT_CHAT_ID, TG_BOT_TOKEN)
        elif minmax_arr[-1] < self.threshold and current_position.long.quantity != 0.0:
            await self.try_close_long_position(strategy, current_position, TG_BOT_CHAT_ID, TG_BOT_TOKEN)
        else:
            logging.info("\n\nNo action taken.\n"
                         f"Current Long Quantity: {current_position.long.quantity}\n"
                         f"Current Min Max Value: {minmax_arr[-1]}\n\n")
                
    # Self defined functions to open long position
    async def try_open_long(self, strategy, start_time, TG_BOT_CHAT_ID, TG_BOT_TOKEN):
        try:
            order = await strategy.open(
                exchange = self.exchange,
                side = OrderSide.Buy,
                quantity = self.quantity,
                symbol = self.symbol,
                is_hedge_mode = False,
                is_post_only = False,
                limit = None,
                time_in_force = None,
                take_profit = None,
                stop_loss = None
            )
            
            logging.info(f"\n\nLong order placed: {order}\n\n")
            
            if order:
                message = (f'Exchange: {self.exchange}\n'
                f'Symbol: {self.symbol.base}/{self.symbol.quote}\n'
                f'Action: Open Long\n'
                f'Quantity: {self.quantity}\n'
                f'Time: {datetime.fromtimestamp(start_time / 1000.0)}\n'
                )
                logging.info(message)
                send_telegram_message(message, TG_BOT_CHAT_ID, TG_BOT_TOKEN)
        except Exception as e:
            logging.error(f"\n\nError opening long position: {e}\n\n")
     
    # Self defined functions to close long position
    async def try_close_long_position(self, strategy, current_position, TG_BOT_CHAT_ID, TG_BOT_TOKEN):
        try:
            order = await strategy.close(
                exchange = self.exchange,
                side = OrderSide.Sell,
                quantity = current_position.long.quantity,
                symbol = self.symbol,
                is_hedge_mode = False,
                time_in_force = None,
            )   
            
            logging.info(f"\n\nLong order closed\n\n")
            
            if order:
                message = (f'Exchange: {self.exchange}\n'
                f'Symbol: {self.symbol.base}/{self.symbol.quote}\n'
                f'Action: Close Long\n'
                f'Quantity: {current_position.long.quantity}\n')
                logging.info(message)
                send_telegram_message(message, TG_BOT_CHAT_ID, TG_BOT_TOKEN)
        
        except Exception as e:
            logging.error(f"\n\nError closing long position: {e}\n\n")

config = RuntimeConfig(
    mode=RuntimeMode.LiveTestnet,
    candle_topics=[], 
    datasource_topics=["coinglass|futures/liquidation/history?exchange=Bybit&symbol=BTCUSDT&interval=1d",
                       "coinglass|futures/open-interest/history?exchange=Bybit&symbol=BTCUSDT&interval=1d"
                       ],
    active_order_interval=5,
    initial_capital=10000.0,
    exchange_keys="credentials.json",
    data_count=120,
    api_key=CYBOTRADE_API_KEY,
    api_secret=CYBOTRADE_API_SECRET,
)

permutation = Permutation(config)
hyper_parameters = {}

async def start():
    await permutation.run(hyper_parameters, Strategy)

asyncio.run(start())
