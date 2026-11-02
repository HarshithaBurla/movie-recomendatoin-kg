
import json
from pathlib import Path

from src.graph.neo4j_connection import (
    get_driver,
    NEO4J_DATABASE,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_FILE = PROJECT_ROOT / "data" / "raw" / "sample_movies.json"


def create_constraints(session):
    session.run("""
        CREATE CONSTRAINT movie_id_unique IF NOT EXISTS
        FOR (m:Movie) REQUIRE m.id IS UNIQUE
    """).consume()

    session.run("""
        CREATE CONSTRAINT genre_name_unique IF NOT EXISTS
        FOR (g:Genre) REQUIRE g.name IS UNIQUE
    """).consume()


def load_movies(session, movies):
    for movie in movies:
        session.run("""
            MERGE (m:Movie {id: $id})
            SET m.title = $title,
                m.year = $year,
                m.overview = $overview,
                m.source = 'sample'

            WITH m
            UNWIND $genres AS genre_name
            MERGE (g:Genre {name: genre_name})
            MERGE (m)-[:IN_GENRE]->(g)
        """, **movie).consume()


def create_recommendations(session):
    session.run("""
        MATCH (a:Movie)-[:IN_GENRE]->(g:Genre)<-[:IN_GENRE]-(b:Movie)
        WHERE a.id <> b.id
        WITH a, b, count(DISTINCT g) AS shared_genres
        WHERE shared_genres >= 2
        MERGE (a)-[r:RECOMMENDED]->(b)
        SET r.score = shared_genres
    """).consume()


def main():
    if not DATA_FILE.exists():
        raise FileNotFoundError(f"Dataset not found: {DATA_FILE}")

    movies = json.loads(DATA_FILE.read_text(encoding="utf-8"))

    driver = get_driver()
    try:
        driver.verify_connectivity()

        with driver.session(database=NEO4J_DATABASE) as session:
            create_constraints(session)
            load_movies(session, movies)
            create_recommendations(session)

            counts = session.run("""
                MATCH (m:Movie)
                WITH count(m) AS movies
                MATCH (g:Genre)
                WITH movies, count(g) AS genres
                MATCH ()-[r:IN_GENRE]->()
                WITH movies, genres, count(r) AS genre_links
                OPTIONAL MATCH (:Movie)-[rec:RECOMMENDED]->(:Movie)
                RETURN movies, genres, genre_links,
                       count(rec) AS recommendations
            """).single()

            print("Movie graph loaded successfully!")
            print(f"Movies: {counts['movies']}")
            print(f"Genres: {counts['genres']}")
            print(f"Genre relationships: {counts['genre_links']}")
            print(f"Recommendation relationships: {counts['recommendations']}")
    finally:
        driver.close()


if __name__ == "__main__":
    main()
