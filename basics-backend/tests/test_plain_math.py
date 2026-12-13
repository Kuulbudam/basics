from app.services.plain_math import to_plain


def test_latex_from_the_vision_model_becomes_plain_editable_text():
    assert to_plain(r"$a = \frac{v-u}{t}$") == "a = (v-u)/t"
    assert to_plain(r"$a = \frac{30 m/s - 0 m/s}{6s}$") == "a = (30 m/s - 0 m/s)/6s"
    assert to_plain(r"$a = 5 m/s^2$") == "a = 5 m/s²"
    assert to_plain(r"$x^{2} + \sqrt{16} \times 3$") == "x² + √16 × 3"
    assert to_plain("**Acceleration formula**") == "Acceleration formula"
    assert to_plain("Time (t) = 6s") == "Time (t) = 6s"          # plain text is left alone
