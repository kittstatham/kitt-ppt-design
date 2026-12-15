#!/usr/bin/env python3
"""Backward-compatible v2.0 entry point delegating to build_ppt.py with default_slide_type='closing-quote'."""

import sys
from build_ppt import main

if __name__ == "__main__":
    sys.exit(main(default_slide_type="closing-quote"))
