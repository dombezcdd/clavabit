# -*- coding: utf-8 -*-
"""Точка входа: python main.py"""
from config import BOT_VERSION

if __name__ == "__main__":
    print(f"Clavabit v{BOT_VERSION} · загрузка модулей", flush=True)

from app import main

if __name__ == "__main__":
    main()
