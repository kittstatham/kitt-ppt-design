#!/usr/bin/env python3
"""Backward-compatible wrapper delegating to build_ppt.py."""

import sys
from build_ppt import main

if __name__ == "__main__":
    sys.exit(main())
