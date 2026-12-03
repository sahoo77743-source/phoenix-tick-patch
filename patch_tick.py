#!/usr/bin/env python3
"""Keep a profit-lock stop and its limit at least one price tick apart."""
import os
import shutil
import py_compile

TARGET = "main.py"
BACKUP = "main.py.bak_tick"
MARK = "tick gap"

OLD = """    trigger = await adjust_price(px, symbol)
    cushion = max(trigger * 0.0012, 0.0)
    limit_px = trigger - cushion if side == "BUY" else trigger + cushion
    limit_px = await adjust_price(limit_px, symbol)
    qty = await adjust_quantity(symbol, qty)
    if qty <= 0 or trigger <= 0 or limit_px <= 0:
        return None
    try:
        order = await client.futures_create_order(
            symbol=symbol,
            side="SELL" if side == "BUY" else "BUY",
            type="STOP",
            stopPrice=trigger,
            price=limit_px,
            quantity=qty,
            reduceOnly=True,
            timeInForce="GTC",
            workingType="CONTRACT_PRICE",
        )
    except Exception as e:
        logger.warning(f"⚠️ profit stop not placed {symbol} | old stop left live | {e}")
        return None
"""

NEW = """    trigger = await adjust_price(px, symbol)
    tick = 0.0
    try:
        prec = await get_symbol_precision(symbol)
        tick = float(prec.get("tick_size") or 0)
    except Exception:
        tick = 0.0
    # tick gap: the limit must stay at least one exchange step away from the trigger
    gap = max(trigger * 0.0012, tick)
    if side == "BUY":
        limit_px = await adjust_price(trigger - gap, symbol)
        if tick > 0 and limit_px >= trigger:
            limit_px = await adjust_price(trigger - tick, symbol)
    else:
        limit_px = await adjust_price(trigger + gap, symbol)
        if tick > 0 and limit_px <= trigger:
            limit_px = await adjust_price(trigger + tick, symbol)
    qty = await adjust_quantity(symbol, qty)
    if qty <= 0 or trigger <= 0 or limit_px <= 0:
        return None
    order = None
    for attempt in (1, 2):
        try:
            order = await client.futures_create_order(
                symbol=symbol,
                side="SELL" if side == "BUY" else "BUY",
                type="STOP",
                stopPrice=trigger,
                price=limit_px,
                quantity=qty,
                reduceOnly=True,
                timeInForce="GTC",
                workingType="CONTRACT_PRICE",
            )
            break
        except Exception as e:
            if attempt == 1 and tick > 0 and "-4014" in str(e):
                limit_px = await adjust_price(limit_px - tick if side == "BUY" else limit_px + tick, symbol)
                logger.info(f"📏 tick retry {symbol} | trigger={trigger:.8g} limit={limit_px:.8g}")
                continue
            logger.warning(f"⚠️ profit stop not placed {symbol} | old stop left live | {e}")
            return None
"""


def fail(msg):
    shutil.copy2(BACKUP, TARGET)
    print(msg)
    print(f"restored from {BACKUP} — bot file was not changed")


def main():
    if not os.path.exists(TARGET):
        print(f"STOPPED missing {TARGET}")
        return
    shutil.copy2(TARGET, BACKUP)
    text = open(TARGET, encoding="utf-8").read().replace("\r\n", "\n").replace("\r", "\n")
    if MARK in text:
        fail("STOPPED tick gap is already in this file")
        return
    n = text.count(OLD)
    if n != 1:
        fail(f"STOPPED block count={n}")
        return
    text = text.replace(OLD, NEW, 1)
    open(TARGET, "w", encoding="utf-8").write(text)
    try:
        py_compile.compile(TARGET, doraise=True)
    except Exception as e:
        fail(f"STOPPED compile: {e}")
        return
    print("DONE pieces=1")
    print(f"backup={BACKUP}")


if __name__ == "__main__":
    main()
