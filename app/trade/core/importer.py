"""The one copy of these rules is apex/rules/importer.py. The modules from Compass know it as core.importer, so a correction can never be made in one half of Apex only."""
import sys

from apex.rules import importer

sys.modules[__name__] = importer
