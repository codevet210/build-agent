#!/usr/bin/env python3
"""Thin entry point kept so the documented command still works.

The implementation lives in the `agent` package; `python -m agent` and the
`boilerplate-builder` console script are equivalent.

Example:
    python boilerplate_builder.py \
      --spec app-spec.txt \
      --template templates/car-inventory-boilerplate \
      --output generated/my-app
"""

from __future__ import annotations

from agent.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
