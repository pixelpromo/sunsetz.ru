"""Import GeoNames cities5000 into PostgreSQL.

Download source: https://download.geonames.org/export/dump/cities5000.zip
Run: python -m scripts.import_cities
"""
import asyncio
import csv
import io
import urllib.request
import zipfile

from sqlalchemy.dialects.postgresql import insert

from app.database.models import Base, City
from app.database.session import SessionFactory, engine

SOURCE_URL = "https://download.geonames.org/export/dump/cities5000.zip"


async def main() -> None:
    request = urllib.request.Request(SOURCE_URL, headers={"User-Agent": "CatchTheSun/0.1"})
    with urllib.request.urlopen(request, timeout=60) as response:
        archive_bytes = response.read()

    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
        filename = next(name for name in archive.namelist() if name.endswith(".txt"))
        stream = io.TextIOWrapper(archive.open(filename), encoding="utf-8")
        rows = []
        for row in csv.reader(stream, delimiter="\t"):
            if len(row) < 18:
                continue
            rows.append({
                "geoname_id": int(row[0]),
                "name": row[1],
                "ascii_name": row[2],
                "alternate_names": row[3][:2000],
                "latitude": float(row[4]),
                "longitude": float(row[5]),
                "country_code": row[8],
                "admin1": row[10],
                "timezone": row[17],
            })

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async with SessionFactory() as session:
        for start in range(0, len(rows), 1000):
            statement = insert(City).values(rows[start:start + 1000])
            statement = statement.on_conflict_do_update(
                index_elements=[City.geoname_id],
                set_={key: getattr(statement.excluded, key) for key in (
                    "name", "ascii_name", "alternate_names", "latitude", "longitude",
                    "country_code", "admin1", "timezone",
                )},
            )
            await session.execute(statement)
        await session.commit()

    print(f"Imported {len(rows)} cities from GeoNames.")


if __name__ == "__main__":
    asyncio.run(main())
