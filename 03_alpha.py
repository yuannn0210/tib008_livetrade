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
    log_file = '03_alpha.log'
    quantity =  0.001
    
    # Set Parameter
    window_length = 550
    threshold = 1.7
    
    prev_pos = 0
    
    def __init__(self):
        handler = colorlog.StreamHandler()
        handler.setFormatter(colorlog.ColoredFormatter(f"%(log_color)s{Strategy.LOG_FORMAT}"))
        file_handler = TimedRotatingFileHandler(filename=self.log_file, when="h")
        file_handler.setLevel(logging.INFO)
        file_handler.setFormatter(logging.Formatter(Strategy.LOG_FORMAT))
        super().__init__(log_level=logging.INFO, handlers=[handler, file_handler])
    
    async def on_datasource_interval(self, strategy, topic, data_list):
        datasource_data = self.data_map[topic]
        coinbase_pi_arr = np.array([float(d['premium_rate']) for d in datasource_data])
        start_time = datasource_data[-1]['start_time']
        
        coinbase_pi_series = pd.Series(coinbase_pi_arr)
        
        # Calculate zscore
        ma = coinbase_pi_series.rolling(window=self.window_length).mean().to_numpy()
        std = np.std(coinbase_pi_arr[-self.window_length:], ddof=1)
        
        # The latest zscore
        if std == 0:
            z_score = 0
        else:
            z_score = (coinbase_pi_arr[-1] - ma[-1]) / std
        
        # Get the current position
        current_position = await strategy.position(exchange=self.exchange, symbol=self.symbol)
        
        # Entry exit logic: Mean Reversion Reverse
        if z_score > self.threshold and current_position.long.quantity == 0: # open long
            await self.try_open_long(strategy, start_time, TG_BOT_CHAT_ID, TG_BOT_TOKEN)
            self.prev_pos = 1
        elif z_score < -self.threshold and current_position.short.quantity == 0: # open short
            await self.try_open_short(strategy, current_position, TG_BOT_CHAT_ID, TG_BOT_TOKEN)
            self.prev_pos = -1
        elif z_score <= 0 and self.prev_pos == 1:
            await self.try_close_long_position(strategy, current_position, TG_BOT_CHAT_ID,  TG_BOT_TOKEN)
        elif z_score >=0 and self.prev_pos ==-1:
            await self.try_close_short_position(strategy, current_position, TG_BOT_CHAT_ID, TG_BOT_TOKEN)
        else:
            pass
        
        print(f'Current Long Position Quantity: {current_position.long.quantity}\n'
              f'Current Short Position Quantity: {current_position.short.quantity}\n'
              f'Z-score: {z_score}'
              )
                            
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

    # Self defined functions to open short position
    async def try_open_short(self, strategy, start_time, TG_BOT_CHAT_ID, TG_BOT_TOKEN):
        try:
            order = await strategy.open(
                exchange = self.exchange,
                side = OrderSide.Sell,
                quantity = self.quantity,
                symbol = self.symbol,
                is_hedge_mode = False,
                is_post_only = False,
                limit = None,
                time_in_force = None,
                take_profit = None,
                stop_loss = None
            )
            
            logging.info(f"\n\nShort order placed: {order}\n\n")
            
            if order:
                message = (f'Exchange: {self.exchange}\n'
                f'Symbol: {self.symbol.base}/{self.symbol.quote}\n'
                f'Action: Open Short\n'
                f'Quantity: {self.quantity}\n'
                f'Time: {datetime.fromtimestamp(start_time / 1000.0)}\n'
                )
                logging.info(message)
                send_telegram_message(message, TG_BOT_CHAT_ID, TG_BOT_TOKEN)
        except Exception as e:
            logging.error(f"\n\nError opening short position: {e}\n\n")
     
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
            
    # Self defined functions to close short position
    async def try_close_short_position(self, strategy, current_position, TG_BOT_CHAT_ID, TG_BOT_TOKEN):
        try:
            order = await strategy.close(
                exchange = self.exchange,
                side = OrderSide.Buy,
                quantity = current_position.short.quantity,
                symbol = self.symbol,
                is_hedge_mode = False,
                time_in_force = None,
            )   
            
            logging.info(f"\n\nShort order closed\n\n")
            
            if order:
                message = (f'Exchange: {self.exchange}\n'
                f'Symbol: {self.symbol.base}/{self.symbol.quote}\n'
                f'Action: Close Short\n'
                f'Quantity: {current_position.short.quantity}\n')
                logging.info(message)
                send_telegram_message(message, TG_BOT_CHAT_ID, TG_BOT_TOKEN)
        
        except Exception as e:
            logging.error(f"\n\nError closing short position: {e}\n\n")

config = RuntimeConfig(
    mode=RuntimeMode.LiveTestnet,
    candle_topics=[], 
    datasource_topics=["coinglass|coinbase-premium-index?interval=1m"],
    active_order_interval=5,
    initial_capital=10000.0,
    exchange_keys="credentials.json",
    data_count=550,
    api_key=CYBOTRADE_API_KEY,
    api_secret=CYBOTRADE_API_SECRET,
)

permutation = Permutation(config)
hyper_parameters = {}

async def start():
    await permutation.run(hyper_parameters, Strategy)

asyncio.run(start())
