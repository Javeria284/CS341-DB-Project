import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "PythonApplication1"))

from app import app  # noqa: E402,F401  (Vercel serves this Flask app)
