"""Notification worker entry point.

The durable jobs table and Telegram dispatcher are added in the next implementation pass.
This process is intentionally separate from the interactive bot process.
"""
import asyncio
import logging


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    logging.info("Catch The Sun notification worker started; waiting for durable job dispatcher.")
    while True:
        await asyncio.sleep(10)


if __name__ == "__main__":
    asyncio.run(main())
