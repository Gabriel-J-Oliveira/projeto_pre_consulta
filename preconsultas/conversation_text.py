"""Pure text normalization shared by the interview domain and offline benchmarks."""
import unicodedata


def command(value: str) -> str:
    """Normalize a control phrase without importing Django or changing its meaning."""
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split()).rstrip(".!?")
