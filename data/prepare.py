"""Prepare read-only study inputs before starting or timing a pipeline."""

import argparse
import csv
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import urllib.request
import zipfile
from contextlib import closing
from itertools import zip_longest
from pathlib import Path


DATA = Path(__file__).resolve().parent


def digest(path):
    with path.open("rb") as stream:
        checksum = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(chunk)
    return checksum.hexdigest()


def publish_once(source, destination):
    # Both files are on the same filesystem. A concurrent preparer may finish first.
    try:
        if os.name == "nt":
            source.rename(destination)  # On Windows rename fails if the destination exists.
        else:
            os.link(source, destination)
    except FileExistsError:
        pass


def download_csv(source, destination, temporary):
    archive = temporary / "download"
    with urllib.request.urlopen(source["download_url"], timeout=90) as response:
        with archive.open("wb") as stream:
            shutil.copyfileobj(response, stream)
    candidate = archive
    if zipfile.is_zipfile(archive):
        candidate = temporary / "source.csv"
        with zipfile.ZipFile(archive) as bundle:
            matches = [m for m in bundle.namelist() if Path(m).name == destination.name]
            if len(matches) != 1:
                raise ValueError(f"Expected one {destination.name} in provider archive")
            with bundle.open(matches[0]) as src, candidate.open("wb") as out:
                shutil.copyfileobj(src, out)
    if digest(candidate) != source["sha256"]:
        raise ValueError(f"Provider download differs from the recorded {destination.name}")
    publish_once(candidate, destination)


def build_database(path, folder, csv_path):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute((folder / "schema.sql").read_text(encoding="utf-8").strip())
        table, = db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchone()
        with csv_path.open(encoding="utf-8-sig", newline="") as stream:
            records = csv.reader(stream)
            columns = next(records)
            declared = [r[1] for r in db.execute(f'PRAGMA table_info("{table}")')]
            if columns != declared:
                raise ValueError(f"CSV header differs from the schema for {table}")
            slots = ", ".join("?" for _ in columns)
            db.executemany(f'INSERT INTO "{table}" VALUES ({slots})', records)


def verify_extract(path, folder, csv_path, expected_rows):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute((folder / "extraction.sql").read_text(encoding="utf-8"))
        with csv_path.open(encoding="utf-8-sig", newline="") as stream:
            records = csv.reader(stream)
            if [col[0] for col in rows.description] != next(records):
                raise ValueError("SQL and CSV headers differ")
            count = 0
            for count, (sql_row, csv_row) in enumerate(zip_longest(rows, records), 1):
                if csv_row is None or sql_row != tuple(csv_row):
                    raise ValueError(f"SQL and CSV differ at data row {count} of {csv_path.name}")
            if count != expected_rows:
                raise ValueError(f"Expected {expected_rows} rows, found {count}")


def prepare(source, allow_download):
    csv_path = DATA / source["file"]
    folder = csv_path.parent
    database = folder / "public_source.sqlite3"
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        temp = Path(temp)
        if not csv_path.exists():
            if not allow_download:
                raise FileNotFoundError(f"Place {source['file']} under data/ or add --download")
            download_csv(source, csv_path, temp)
        if digest(csv_path) != source["sha256"]:
            raise ValueError(f"CSV fingerprint mismatch for {csv_path.name}")
        if not database.exists():
            built = temp / "snapshot.sqlite3"
            build_database(built, folder, csv_path)
            verify_extract(built, folder, csv_path, source["rows"])
            publish_once(built, database)
        verify_extract(database, folder, csv_path, source["rows"])
        if source["case"] == "heart_failure":
            descriptor = json.loads((folder / "source_descriptor.example.json").read_text())
            fingerprint = digest(database)
            if fingerprint != descriptor["datamart"]["database_sha256"]:
                descriptor["datamart"].update(database_sha256=fingerprint, version=f"sha256:{fingerprint}")
            generated = temp / "descriptor.json"
            generated.write_text(json.dumps(descriptor, indent=2) + "\n", encoding="utf-8")
            target = folder / "source_descriptor.json"
            publish_once(generated, target)
            if json.loads(target.read_text()) != descriptor:
                raise ValueError("Existing Heart Failure descriptor differs from the verified snapshot")
    print(f"{source['case']}: verified CSV SHA-256 and {source['rows']:,} SQL rows")


if __name__ == "__main__":
    sources = json.loads((DATA / "sources.json").read_text())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=[s["case"] for s in sources])
    parser.add_argument("--download", action="store_true", help="Download missing CSVs from the recorded provider URLs")
    args = parser.parse_args()
    for source in sources:
        if args.case is None or source["case"] == args.case:
            prepare(source, args.download)
