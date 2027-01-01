"""Keeps Python's own clean-up off the threads of the tests.

The clean-up runs on whichever thread happens to ask for memory, such as that of a test server. There it
can free a window of an earlier test, whose timers Qt cannot stop from another thread. Windows then ends
the whole run at the next tick. Discovery imports this before any test runs.
"""
import gc

gc.disable()
