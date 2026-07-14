import asyncio
import logging
import ccxt
import pandas as pd
import pandas_ta as ta
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

TELEGRAM_TOKEN = "6205923120:AAFBylT-ottQcNF0GQb8BrqM4WQLCAvIA7w"

# ================== CẤU HÌNH ==================
EMA_LENGTH = 200
ATR_LENGTH = 14
ATR_MULTIPLIER_SL = 2.0
RR_RATIO = 5.0
TIMEFRAME = "3m"          # Bạn có thể đổi

watching_symbols = []     # Danh sách coin đang theo dõi
monitoring_task = None

exchange = ccxt.binance({'enableRateLimit': True})
logging.basicConfig(level=logging.INFO)

def get_ict_signal(symbol):
    try:
        ohlcv = exchange.fetch_ohlcv(symbol, TIMEFRAME, limit=300)
        df = pd.DataFrame(ohlcv, columns=['ts', 'open', 'high', 'low', 'close', 'volume'])
        df['ts'] = pd.to_datetime(df['ts'], unit='ms')
       
        df['ema200'] = ta.ema(df['close'], length=EMA_LENGTH)
        df['atr'] = ta.atr(df['high'], df['low'], df['close'], length=ATR_LENGTH)
       
        last = df.iloc[-1]
        prev = df.iloc[-2]
       
        bull_trend = last['close'] > last['ema200']
        bear_trend = last['close'] < last['ema200']
       
        long_condition = bull_trend and (prev['close'] <= prev['ema200']) and (last['close'] > last['ema200'])
        short_condition = bear_trend and (prev['close'] >= prev['ema200']) and (last['close'] < last['ema200'])
       
        if long_condition:
            sl = last['close'] - last['atr'] * ATR_MULTIPLIER_SL
            tp = last['close'] + (last['close'] - sl) * RR_RATIO
            return {
                "type": "LONG",
                "symbol": symbol,
                "entry": last['close'],
                "sl": sl,
                "tp": tp,
                "rr": RR_RATIO,
                "time": last['ts']
            }
       
        elif short_condition:
            sl = last['close'] + last['atr'] * ATR_MULTIPLIER_SL
            tp = last['close'] - (sl - last['close']) * RR_RATIO
            return {
                "type": "SHORT",
                "symbol": symbol,
                "entry": last['close'],
                "sl": sl,
                "tp": tp,
                "rr": RR_RATIO,
                "time": last['ts']
            }
       
        return None
       
    except Exception as e:
        print(f"Lỗi {symbol}: {e}")
        return None


async def monitor(context: ContextTypes.DEFAULT_TYPE):
    global watching_symbols
    chat_id = context.job.data['chat_id']
   
    while True:
        if watching_symbols:
            for symbol in watching_symbols[:]:
                signal = get_ict_signal(symbol)
                if signal:
                    emoji = "🟢" if signal["type"] == "LONG" else "🔴"
                    text = f"""
{emoji} **{signal["type"]} SIGNAL - ICT EMA200**

**{signal["symbol"]}**
Entry : **{signal['entry']:.4f}**
SL    : **{signal['sl']:.4f}**
TP    : **{signal['tp']:.4f}**
R:R   : **1:{signal['rr']}**

Thời gian: {signal['time'].strftime('%d/%m %H:%M:%S')}
                    """
                    await context.bot.send_message(chat_id=chat_id, text=text, parse_mode='Markdown')
        
        await asyncio.sleep(45)  # Quét mỗi 45 giây (có thể chỉnh)


# ====================== COMMANDS ======================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🚀 **ICT Multi-Coin Bot** đã sẵn sàng!\n\n"
        "Lệnh:\n"
        "`/set BTC/USDT ETH/USDT SOL/USDT` → Theo dõi nhiều coin\n"
        "`/stop` → Dừng tất cả\n"
        "`/status` → Xem danh sách coin đang theo dõi"
    )

async def set_pairs(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global watching_symbols, monitoring_task
    if not context.args:
        await update.message.reply_text("Cách dùng: /set BTC/USDT ETH/USDT")
        return
    
    added = []
    for arg in context.args:
        symbol = arg.upper().strip()
        if '/' not in symbol:
            symbol += "/USDT"
        if symbol not in watching_symbols:
            watching_symbols.append(symbol)
            added.append(symbol)
    
    chat_id = update.effective_chat.id
    
    if monitoring_task is None:
        monitoring_task = context.job_queue.run_repeating(
            monitor, interval=45, first=5, data={'chat_id': chat_id}
        )
    
    await update.message.reply_text(f"✅ Đã thêm: {', '.join(added)}\nTổng: {len(watching_symbols)} coin")

async def stop_monitor(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global watching_symbols, monitoring_task
    watching_symbols.clear()
    if monitoring_task:
        monitoring_task.schedule_removal()
        monitoring_task = None
    await update.message.reply_text("⛔ Đã dừng theo dõi tất cả coin.")

async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if watching_symbols:
        await update.message.reply_text("📊 Đang theo dõi:\n" + "\n".join(watching_symbols))
    else:
        await update.message.reply_text("Chưa theo dõi coin nào.")

# ====================== RUN ======================
def main():
    app = Application.builder().token(TELEGRAM_TOKEN).build()
   
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("set", set_pairs))
    app.add_handler(CommandHandler("stop", stop_monitor))
    app.add_handler(CommandHandler("status", status))
   
    print("🚀 ICT Multi-Coin Bot đang chạy...")
    app.run_polling()

if __name__ == '__main__':
    main()
