"""Decode exact-match outputs without accepting explanations as actions."""
import re


def decoded(text):
    return re.sub(r'^<think>\s*</think>\s*', '', text.strip(), count=1)
