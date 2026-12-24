"""Optional counters. Some MLX builds do not expose every memory probe."""
def memory(mx, name):
    try:
        value = getattr(mx, name)()
        return value if type(value) is int and value >= 0 else 0
    except Exception:
        return 0
