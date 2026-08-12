#!/usr/bin/env python3
"""Thin entry point kept so the documented command still works.

The implementation lives in the `app_builder_agent` package;
`python -m app_builder_agent` and the `boilerplate-builder` console script are
equivalent.

Example:
    python run.py \
      --spec app-spec.txt \
      --template templates/car-inventory-boilerplate \
      --output generated/my-app
"""

from __future__ import annotations

from app_builder_agent.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
