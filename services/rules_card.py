# -*- coding: utf-8 -*-
"""Обложка «Правила чата»: готовая картинка assets/rules.jpg."""

import io
import os


def rules_card():
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "rules.jpg")
    return io.BytesIO(open(p, "rb").read())
