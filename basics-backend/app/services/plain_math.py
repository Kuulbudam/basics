"""Turn LaTeX-style maths from a vision model into plain text a student can edit.

  $a = \\frac{v-u}{t}$   ->  a = (v-u)/t
  $a = 5 m/s^2$          ->  a = 5 m/s²
"""

import re

_SUP = str.maketrans("0123456789+-n", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ⁿ")
_SYMBOLS = {
    "times": "×", "div": "÷", "cdot": "·", "pm": "±", "approx": "≈", "neq": "≠", "ne": "≠",
    "leq": "≤", "le": "≤", "geq": "≥", "ge": "≥", "infty": "∞", "degree": "°", "circ": "°",
    "Delta": "Δ", "delta": "δ", "pi": "π", "theta": "θ", "alpha": "α", "beta": "β", "gamma": "γ",
    "lambda": "λ", "mu": "μ", "sigma": "σ", "Sigma": "Σ", "omega": "ω", "Omega": "Ω", "rho": "ρ",
    "therefore": "∴", "rightarrow": "→", "to": "→", "Rightarrow": "⇒", "percent": "%",
}


def _group(text: str, start: int) -> tuple[str, int]:
    """The {...} group that starts at `start` (balanced braces), and the index after it."""
    if start >= len(text) or text[start] != "{":
        return "", start
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1:i], i + 1
    return text[start + 1:], len(text)


def _wrap(part: str) -> str:
    part = part.strip()
    return part if re.fullmatch(r"[\w.²³]+", part) else f"({part})"


def _fracs(text: str) -> str:
    while True:
        i = text.find("\\frac")
        if i < 0:
            i = text.find("\\dfrac")
            skip = 6
        else:
            skip = 5
        if i < 0:
            return text
        top, j = _group(text, i + skip)
        bottom, k = _group(text, j)
        text = text[:i] + f"{_wrap(_fracs(top))}/{_wrap(_fracs(bottom))}" + text[k:]


def _powers(text: str) -> str:
    def sup(raw: str) -> str:
        return raw.translate(_SUP) if all(ch in "0123456789+-n" for ch in raw) else "^(" + raw + ")"

    text = re.sub(r"\^\{([^{}]*)\}", lambda m: sup(m.group(1)), text)
    return re.sub(r"\^([0-9n])", lambda m: sup(m.group(1)), text)


def to_plain(line: str) -> str:
    text = line
    text = re.sub(r"\$+|\\\(|\\\)|\\\[|\\\]", "", text)                 # maths delimiters
    text = re.sub(r"\\(?:text|mathrm|mathbf|textbf|operatorname)\{([^{}]*)\}", r"\1", text)
    text = _fracs(text)
    text = re.sub(r"\\sqrt\{([^{}]*)\}", lambda m: "√" + _wrap(m.group(1)), text)
    text = re.sub(r"\\(left|right)\s*", "", text)
    text = re.sub(r"\\[,;:! ]", " ", text)
    text = re.sub(r"\\([A-Za-z]+)", lambda m: _SYMBOLS.get(m.group(1), m.group(1)), text)
    text = _powers(text)
    text = re.sub(r"(?<!\w)_\{([^{}]*)\}", r"\1", text)
    text = text.replace("**", "").replace("__", "")
    text = re.sub(r"^\s*(?:[-*•]\s+|#+\s*)", "", text)                  # markdown bullets / headings
    return re.sub(r"[ \t]{2,}", " ", text).strip()
