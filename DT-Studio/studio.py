"""Compatibility import for standalone DT Studio clients."""
import sys
import dt_app as impl
sys.modules[__name__] = impl
if __name__ == "__main__": impl.run("live")
