"""Compatibility import for standalone DT Studio clients."""
import sys
import dt_bank as impl
sys.modules[__name__] = impl
