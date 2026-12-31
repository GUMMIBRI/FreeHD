"""Compatibility import for standalone DT Studio clients."""
import sys
import dt_names as impl
sys.modules[__name__] = impl
