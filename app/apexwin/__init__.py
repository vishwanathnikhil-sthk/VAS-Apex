"""Apex as a program on Windows: its own window, the main PC that keeps the records, and the link from the other PCs."""
from apex import TEST

PORTS = {"pages": 8360, "link": 8361, "find": 8362, "practice": 8460} if TEST else {"pages": 8060, "link": 8061, "find": 8062, "practice": 8160}
NAME = "Apex TEST" if TEST else "Apex"
