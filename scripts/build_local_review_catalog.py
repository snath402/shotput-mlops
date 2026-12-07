"""Build a curated, local-only catalog of athlete review reports."""

from __future__ import annotations

import argparse
import html
from html.parser import HTMLParser
from pathlib import Path
from shutil import copy2
from urllib.parse import quote, unquote, urlsplit


class LocalAssetParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.references: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        for key in ("src", "href"):
            value = attributes.get(key)
            if value:
                self.references.add(value)


def report_assets(report: Path) -> list[Path]:
    parser = LocalAssetParser()
    parser.feed(report.read_text(encoding="utf-8"))
    assets: set[Path] = set()
    for reference in parser.references:
        parsed = urlsplit(reference)
        if parsed.scheme or parsed.netloc or not parsed.path:
            continue
        relative = Path(unquote(parsed.path))
        if relative.suffix.lower() not in {".png", ".csv"}:
            continue
        asset = (report.parent / relative).resolve()
        try:
            asset.relative_to(report.parent.resolve())
        except ValueError as exc:
            raise ValueError(f"Report asset escapes its processed folder: {reference}") from exc
        if not asset.is_file():
            raise FileNotFoundError(f"Report asset not found: {asset}")
        assets.add(asset)
    return sorted(assets)


def build_catalog(data_root: Path, output_root: Path) -> int:
    data_root = data_root.resolve()
    output_root = output_root.resolve()
    cards: list[str] = []
    review_count = 0

    for athlete_dir in sorted(data_root.glob("athlete_*")):
        if not athlete_dir.is_dir():
            continue
        for report in sorted(athlete_dir.glob("*/*/processed/*_athlete_review.html")):
            relative_report = report.relative_to(data_root)
            if len(relative_report.parts) != 5:
                continue
            athlete_id, session_id, technique, _, filename = relative_report.parts
            attempt_id = filename.removesuffix("_athlete_review.html")
            destination = output_root / athlete_id / session_id / technique / attempt_id
            destination.mkdir(parents=True, exist_ok=True)
            copy2(report, destination / filename)
            for asset in report_assets(report):
                copy2(asset, destination / asset.relative_to(report.parent))

            relative_link = Path(athlete_id) / session_id / technique / attempt_id / filename
            link = quote(relative_link.as_posix(), safe="/")
            cards.append(
                "<li><strong>{athlete}</strong> · {session} · {technique} · {attempt} "
                '<a href="{link}">Open review</a></li>'.format(
                    athlete=html.escape(athlete_id),
                    session=html.escape(session_id),
                    technique=html.escape(technique),
                    attempt=html.escape(attempt_id),
                    link=link,
                )
            )
            review_count += 1

    output_root.mkdir(parents=True, exist_ok=True)
    list_content = "\n".join(cards) if cards else "<li>No athlete review reports found.</li>"
    catalog = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>Private athlete reviews</title>
<style>
body {{ max-width: 900px; margin: 36px auto; padding: 0 20px; background: #0b1220; color: #edf3fb; font: 16px/1.6 "Segoe UI", Arial, sans-serif; }}
a {{ color: #73e0bc; }} li {{ margin: 16px 0; padding: 16px; background: #121d2f; border-radius: 10px; }}
p {{ color: #a5b4c8; }}
</style>
</head>
<body>
<a href="/">Project overview</a>
<h1>Private athlete review catalog</h1>
<p>Local-only reports, grouped by athlete, session, technique, and attempt. Do not share or publish this catalog.</p>
<ul>{reviews}</ul>
</body>
</html>
""".format(reviews=list_content)
    (output_root / "index.html").write_text(catalog, encoding="utf-8")
    return review_count


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=root / "data" / "athletes")
    parser.add_argument(
        "--output-dir", type=Path, default=root / "data" / "local_review_catalog"
    )
    args = parser.parse_args()
    count = build_catalog(args.data_root, args.output_dir)
    print(f"Built local catalog for {count} review(s): {args.output_dir.resolve()}")


if __name__ == "__main__":
    main()
