from datetime import datetime, timezone
from logging.handlers import TimedRotatingFileHandler
from cybotrade.strategy import Strategy as BaseStrategy
from cybotrade.runtime import Runtime
from cybotrade.models import (
    Exchange,
    OrderSide,
    RuntimeConfig,
    RuntimeMode,
    Symbol,
)
from cybotrade.permutation import Permutation
# import talib
import numpy as np
import asyncio
import logging
import colorlog
import pandas as pd
import os

RUNTIME_MODE = RuntimeMode.LiveTestnet #Change according the mode LiveTestnet, Live (Real account)

class Strategy(BaseStrategy):
    symbol = [Symbol(base="BTC", quote="USDT")] # Change the symbol to your trading pairs
    sma_length = 42   #Backtest Length 
    quantity = 0.1  #Amount after leverage, Quantity in coin margined 
    buy_type = "trend_long"  # You can change this to test different strategies
    exchanges = Exchange.BinanceLinear #BybitLinear

    def __init__(self):
        handler = colorlog.StreamHandler()
        handler.setFormatter(colorlog.ColoredFormatter(f"%(log_color)s{Strategy.LOG_FORMAT}"))
        file_handler = TimedRotatingFileHandler(filename="ma_only_sma.log", when="h")
        file_handler.setLevel(logging.INFO)
        file_handler.setFormatter(logging.Formatter(Strategy.LOG_FORMAT))
        super().__init__(log_level=logging.INFO, handlers=[handler, file_handler])

    async def set_param(self, identifier, value):
        logging.info(f"Setting {identifier} to {value}")
        if identifier == "sma":
            self.sma_length = int(value)  # Ensure it's an integer
        elif identifier == "buy_type":
            self.buy_type = value  # Update buy_type dynamically
        else:
            logging.error(f"Could not set {identifier}, not found")

    async def on_candle_closed(self, strategy, topic, symbol):
        candles = self.data_map[topic]
        close_prices = np.array([float(c["close"]) for c in candles])
        start_time = float(candles[-1]["start_time"])

        close_series = pd.Series(close_prices)
        sma = close_series.rolling(window=self.sma_length).mean().to_numpy()

        # sma = talib.SMA(close_prices, self.sma_length)

        current_pos = await strategy.position(exchange=self.exchanges, symbol=symbol)
        logging.info(f"close: {close_prices[-1]}, sma: {sma[-1]}, "
                     f"current_pos: {current_pos} at {datetime.fromtimestamp(start_time / 1000.0)}")

        # New trading logic based on different buy_types
        if self.buy_type == "trend_long":
            if close_prices[-1] >= sma[-1] and current_pos.long.quantity == 0.0:
                await self.try_open_long(strategy, symbol, current_pos)
            elif current_pos.long.quantity != 0.0 and close_prices[-1] < sma[-1]:
                await self.try_close_long_position(strategy, symbol, current_pos)

        elif self.buy_type == "trend_reverse_short":
            if close_prices[-1] > sma[-1] and current_pos.short.quantity == 0.0:
                await self.try_open_short(strategy, symbol, current_pos)
            elif current_pos.short.quantity != 0.0 and close_prices[-1] < sma[-1]:
                await self.try_close_short_position(strategy, symbol, current_pos)

        elif self.buy_type == "trend_reverse_long":
            if close_prices[-1] < sma[-1] and current_pos.long.quantity == 0.0:
                await self.try_open_long(strategy, symbol, current_pos)
            elif current_pos.long.quantity != 0.0 and close_prices[-1] > sma[-1]:
                await self.try_close_long_position(strategy, symbol, current_pos)

        elif self.buy_type == "trend_short":
            if close_prices[-1] < sma[-1] and current_pos.short.quantity == 0.0:
                await self.try_open_short(strategy, symbol, current_pos)
            elif current_pos.short.quantity != 0.0 and close_prices[-1] > sma[-1]:
                await self.try_close_short_position(strategy, symbol, current_pos)

        new_pos = await strategy.position(exchange=self.exchanges, symbol=symbol)
        logging.info(f"new_pos: {new_pos}")

 
    async def try_open_long(self, strategy, symbol, current_pos):
        if current_pos.long.quantity == 0.0:
            try:
                await strategy.open(
                    exchange=self.exchanges,
                    side=OrderSide.Buy,
                    quantity=self.quantity,
                    symbol=symbol,
                    limit=None,
                    take_profit=None,
                    stop_loss=None,
                    is_hedge_mode=False,
                    is_post_only=False
                )
            except Exception as e:
                logging.error(f"Failed to open long: {e}")

    async def try_open_short(self, strategy, symbol, current_pos):
        if current_pos.short.quantity == 0.0:
            try:
                await strategy.open(
                    exchange=self.exchanges,
                    side=OrderSide.Sell,
                    quantity=self.quantity,
                    symbol=symbol,
                    limit=None,
                    take_profit=None,
                    stop_loss=None,
                    is_hedge_mode=False,
                    is_post_only=False
                )
            except Exception as e:
                logging.error(f"Failed to open short: {e}")
                

    async def try_close_long_position(self, strategy, symbol, current_pos):
        if current_pos.long.quantity != 0.0:
            try:
                await strategy.close(
                    exchange=self.exchanges,
                    side=OrderSide.Buy,
                    quantity=current_pos.long.quantity,
                    symbol=symbol,
                    is_hedge_mode=False
                )
            except Exception as e:
                logging.error(f"Failed to close long position: {e}")

    async def try_close_short_position(self, strategy, symbol, current_pos):
        if current_pos.short.quantity != 0.0:
            try:
                await strategy.close(
                    exchange=self.exchanges,
                    side=OrderSide.Sell,
                    quantity=current_pos.short.quantity,
                    symbol=symbol,
                    is_hedge_mode=False
                )
            except Exception as e:
                logging.error(f"Failed to close short position: {e}")


config = RuntimeConfig(
    mode=RUNTIME_MODE,
    datasource_topics=[],
    candle_topics=["candles-1d-BTC/USDT-binance"], ##Change the candle topics here. 
    active_order_interval=100,
    initial_capital=10000.0,
    exchange_keys="./credentials.json",
    start_time=datetime(2020, 5, 11, 0, 0, 0, tzinfo=timezone.utc),
    end_time=datetime(2024, 5, 11, 0, 0, 0, tzinfo=timezone.utc),
    data_count=450,
    api_key="your_api_key",
    api_secret="your_api_secret",
)

permutation = Permutation(config)
hyper_parameters = {}
hyper_parameters["sma"] = [42]  # or range if you want to test multiple values
hyper_parameters["buy_type"] = ["trend_long"]

async def start():
    await permutation.run(hyper_parameters, Strategy)

asyncio.run(start())
