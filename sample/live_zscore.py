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
import os
import pandas as pd


RUNTIME_MODE = RuntimeMode.Live


class Strategy(BaseStrategy):

    symbol = [Symbol(base="BTC", quote = "USDT")] 
    sma_length = 45 #
    z_score_threshold = 1.6
    quantity = 0.006
    buy_type = "trend_long"
    exchanges = Exchange.BinanceLinear

    def __init__(self):
        handler = colorlog.StreamHandler()
        handler.setFormatter(colorlog.ColoredFormatter(f"%(log_color)s{Strategy.LOG_FORMAT}"))
        file_handler = TimedRotatingFileHandler(filename="z_score_sma.log", when="h")
        file_handler.setLevel(logging.INFO)
        file_handler.setFormatter(logging.Formatter(Strategy.LOG_FORMAT))
        super().__init__(log_level=logging.INFO, handlers=[handler, file_handler])


    async def set_param(self, identifier, value):
        logging.info(f"Setting {identifier} to {value}")
        if identifier == "sma":
            self.sma_length = int(value)  # Ensure it's an integer
        elif identifier == "z_score":
            self.z_score_threshold = float(value)
        else:
            logging.error(f"Could not set {identifier}, not found")
    

    async def on_candle_closed(self, strategy, topic, symbol):
        candles = self.data_map[topic]
        close_prices = np.array([float(c["close"]) for c in candles])
        start_time = float(candles[-1]["start_time"])

        
        close_series = pd.Series(close_prices)
        sma = close_series.rolling(window=self.sma_length).mean().to_numpy()

        # sma = talib.SMA(close_prices, self.sma_length)
        std = np.std(close_prices[-self.sma_length:], ddof=1)
        
        z_score = (close_prices[-1] - sma[-1]) / std



        current_pos = await strategy.position(exchange=self.exchanges, symbol=symbol)
        logging.info(f"close: {close_prices[-1]}, sma: {sma[-1]}, std: {std}, z_score: {z_score}, "
                     f"current_pos: {current_pos} at {datetime.fromtimestamp(start_time / 1000.0)}")
        
        position = await strategy.position( symbol=symbol , exchange=self.exchanges)
        current_price = await strategy.get_current_price( symbol=symbol, exchange=self.exchanges)

        
        if self.buy_type == "trend_long":
            if z_score > self.z_score_threshold and position.long.quantity == 0.0:
                await self.try_open_long(strategy, symbol, position)
            elif position.long.quantity != 0.0 and z_score < 0:
                await self.try_close_long_position(strategy, symbol, position)

        if self.buy_type == "trend_short":
            if z_score < self.z_score_threshold and position.short.quantity == 0.0:
                await self.try_open_short(strategy, symbol, position)
            elif position.short.quantity != 0.0 and z_score > 0:
                await self.try_close_short_position(strategy, symbol, position)

        if self.buy_type == "trend_reverse_short":
            if z_score > self.z_score_threshold and position.short.quantity == 0.0:
                await self.try_open_short(strategy, symbol, position)
            elif position.short.quantity != 0.0 and z_score < 0:
                await self.try_close_short_position(strategy, symbol, position)

        if self.buy_type == "trend_reverse_long":
            if z_score < self.z_score_threshold and position.long.quantity == 0.0:
                await self.try_open_long(strategy, symbol, current_price)
            elif position.long.quantity != 0.0 and z_score > 0:
                await self.try_close_long_position(strategy, symbol, position)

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
    candle_topics=["bybit-linear|candle?symbol=BTCUSDT&interval=1d"],
    active_order_interval=100,
    initial_capital=10000.0,
    exchange_keys="./credentials.json",
    start_time=datetime(2020, 5, 11, 0, 0, 0, tzinfo=timezone.utc),
    end_time=datetime(2024, 5, 11, 0, 0, 0, tzinfo=timezone.utc),
    data_count=450,
    api_key="",
    api_secret="",
)

permutation = Permutation(config)
hyper_parameters = {}
hyper_parameters["sma"] = [45]
hyper_parameters["z_score"] = [1.6]


async def start():
  await permutation.run(hyper_parameters, Strategy)
 
asyncio.run(start())
