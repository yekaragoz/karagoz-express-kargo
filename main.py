#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
main.py - Karagöz Express Lojistik & Kargo Takip Masaüstü Uygulaması Başlatıcı
"""

from ui import CargoApp


def main() -> None:
    app = CargoApp()
    app.mainloop()


if __name__ == "__main__":
    main()
