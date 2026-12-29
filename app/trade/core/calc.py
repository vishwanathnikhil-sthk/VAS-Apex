"""The one copy of these rules is apex/rules/calc.py. The modules from Compass know it as core.calc, so a correction can never be made in one half of Apex only."""
import sys

from apex.rules import calc

sys.modules[__name__] = calc
