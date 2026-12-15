#!/usr/bin/env python3
"""Backward-compatible wrapper delegating to audit_ppt.py."""

import sys
from audit_ppt import main

if __name__ == "__main__":
    sys.exit(main())
