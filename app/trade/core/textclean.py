"""The one copy of these rules is apex/rules/textclean.py. The modules from Compass know it as core.textclean, so a correction can never be made in one half of Apex only."""
import sys

from apex.rules import textclean

sys.modules[__name__] = textclean
