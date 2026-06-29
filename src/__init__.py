"""CarbonEdge backend namespace (API + engine bridge + Sybilion client).

Marks ``src`` as a real package so ``from src.api...`` / ``from src.engine...``
resolve after ``pip install -e .`` regardless of the process working directory.
"""
