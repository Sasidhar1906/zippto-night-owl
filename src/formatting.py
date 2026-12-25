"""Indian number formatting: 12,34,567 instead of 1,234,567, plus lakh and crore."""


def indian_number(value, decimals=0):
    """1234567.8 -> '12,34,568'. The last three digits form one group, then groups of two."""
    text = f"{abs(value):.{decimals}f}"
    whole, _, fraction = text.partition(".")
    head, tail = whole[:-3], whole[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    result = ",".join(groups + [tail]) + (f".{fraction}" if fraction else "")
    is_zero = float(text) == 0
    return ("-" if value < 0 and not is_zero else "") + result


def rupees(value, decimals=2):
    text = indian_number(value, decimals)
    return f"-₹{text[1:]}" if text.startswith("-") else f"₹{text}"


def rupees_short(value):
    """Large amounts in lakh (1,00,000) or crore (1,00,00,000)."""
    sign, size = ("-" if value < 0 else ""), abs(value)
    if size >= 1e7:
        return f"{sign}₹{size / 1e7:.2f} crore"
    if size >= 1e4:
        return f"{sign}₹{size / 1e5:.2f} lakh"
    return rupees(value, 0)


def percent(value, decimals=2):
    return f"{value:.{decimals}f}%"


def name_list(names):
    """["A", "B", "C"] -> "A, B and C"."""
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


def p_text(p):
    return "p < 0.001" if p < 0.001 else f"p = {p:.3f}"
