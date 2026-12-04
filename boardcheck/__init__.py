"""BoardCheck：嘉立创EDA / EasyEDA 专业版 .eprj3 工程审查工具。"""

from .eprj3 import Project, load_project

__version__ = "0.1.0"
__all__ = ["Project", "load_project", "__version__"]