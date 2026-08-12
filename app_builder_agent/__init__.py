"""An agentic workflow that generates an application into an existing boilerplate.

The pipeline is: copy the boilerplate, install its dependencies, plan the spec
into dependency-ordered tasks, generate each task's files, typecheck after every
task, then run the boilerplate's own validation gates and repair what fails.
"""

from __future__ import annotations

from .metadata import TemplateMeta
from .models import Plan, Task
from .workflow import BuildSettings, build_project

__version__ = "0.2.0"

__all__ = [
    "BuildSettings",
    "Plan",
    "Task",
    "TemplateMeta",
    "build_project",
    "__version__",
]
