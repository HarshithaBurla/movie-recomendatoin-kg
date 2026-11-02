import csv
import os
from collections import defaultdict
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data" / "raw" / "ml-latest-small"

load_dotenv(PROJECT_ROOT / ".env")

URI = os.getenv("NEO4J_URI", "bolt://localhost:7688")
USERNAME = os.getenv("NEO4J_USERNAME", "neo4j")
PASSWORD = os.getenv("NEO4J_PASSWORD")
DATABASE = os.getenv("NEO4J_DATABASE", "neo4j")

MOVIES_FILE = DATA_DIR / "movies.csv"
RATINGS_FILE = DATA_DIR / "ratings.csv"

def read_ratings():
    totals = defaultdict(float)
    counts = defaultdict(int)

    with RATINGS_FILE.open("r", encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            movie_id = int(row["movieId"])
            totals[movie_id] += float(row["rating"])
            counts[movie_id] += 1

    return {
        movie_id: {
            "avgRating": round(totals[movie_id] / counts[movie_id], 3),
            "ratingCount": counts[movie_id],
        }
        for movie_id in counts
    }

def main():
    if not PASSWORD:
        raise ValueError(
            "NEO4J_PASSWORD is missing. Check the .env file in the project root."
        )

    if not MOVIES_FILE.exists() or not RATINGS_FILE.exists():
        raise FileNotFoundError(
            f"Dataset files not found in: {DATA_DIR}"
        )

    ratings = read_ratings()
    movies = []

    with MOVIES_FILE.open("r", encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            movie_id = int(row["movieId"])
            genres = [
                genre.strip()
                for genre in row["genres"].split("|")
                if genre.strip() and genre.strip() != "(no genres listed)"
            ]

            movie_rating = ratings.get(
                movie_id, {"avgRating": 0.0, "ratingCount": 0}
            )

            movies.append({
                "movieId": movie_id,
                "title": row["title"],
                "genres": genres,
                "avgRating": movie_rating["avgRating"],
                "ratingCount": movie_rating["ratingCount"],
            })

    driver = GraphDatabase.driver(
        URI,
        auth=(USERNAME, PASSWORD),
    )

    try:
        driver.verify_connectivity()
        print("Connected to Movie Neo4j successfully.")

        with driver.session(database=DATABASE) as session:
            session.run("""
                CREATE CONSTRAINT movie_id_unique IF NOT EXISTS
                FOR (m:Movie) REQUIRE m.movieId IS UNIQUE
            """).consume()

            session.run("""
                CREATE CONSTRAINT genre_name_unique IF NOT EXISTS
                FOR (g:Genre) REQUIRE g.name IS UNIQUE
            """).consume()

            batch_size = 500

            for start in range(0, len(movies), batch_size):
                batch = movies[start:start + batch_size]

                session.run("""
                    UNWIND $movies AS item
                    MERGE (m:Movie {movieId: item.movieId})
                    SET m.title = item.title,
                        m.avgRating = item.avgRating,
                        m.ratingCount = item.ratingCount
                """, movies=batch).consume()

                session.run("""
                    UNWIND $movies AS item
                    MATCH (m:Movie {movieId: item.movieId})
                    UNWIND item.genres AS genreName
                    MERGE (g:Genre {name: genreName})
                    MERGE (m)-[:HAS_GENRE]->(g)
                """, movies=batch).consume()

                print(
                    f"Imported {min(start + batch_size, len(movies))}"
                    f" / {len(movies)} movies"
                )

            result = session.run("""
                MATCH (m:Movie)
                RETURN count(m) AS movies
            """).single()
            movie_count = result["movies"]

            result = session.run("""
                MATCH (g:Genre)
                RETURN count(g) AS genres
            """).single()
            genre_count = result["genres"]

            result = session.run("""
                MATCH (:Movie)-[r:HAS_GENRE]->(:Genre)
                RETURN count(r) AS relationships
            """).single()
            relationship_count = result["relationships"]

            print("\nGRAPH IMPORT COMPLETED")
            print(f"Movies: {movie_count}")
            print(f"Genres: {genre_count}")
            print(f"Movie-genre relationships: {relationship_count}")

    finally:
        driver.close()

if __name__ == "__main__":
    main()
