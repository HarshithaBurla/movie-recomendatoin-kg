import os
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

URI = os.getenv("NEO4J_URI", "bolt://localhost:7688")
USERNAME = os.getenv("NEO4J_USERNAME", "neo4j")
PASSWORD = os.getenv("NEO4J_PASSWORD")
DATABASE = os.getenv("NEO4J_DATABASE", "neo4j")


def recommend_movies(movie_title, limit=10):
    if not PASSWORD:
        raise ValueError("NEO4J_PASSWORD is missing from .env")

    driver = GraphDatabase.driver(URI, auth=(USERNAME, PASSWORD))

    try:
        with driver.session(database=DATABASE) as session:
            result = session.run("""
                MATCH (selected:Movie)
                WHERE toLower(selected.title) CONTAINS toLower($title)
                WITH selected
                ORDER BY selected.ratingCount DESC, selected.avgRating DESC
                LIMIT 1

                MATCH (selected)-[:HAS_GENRE]->(genre:Genre)
                MATCH (candidate:Movie)-[:HAS_GENRE]->(genre)
                WHERE candidate.movieId <> selected.movieId

                WITH selected, candidate,
                     count(DISTINCT genre) AS sharedGenres,
                     collect(DISTINCT genre.name) AS matchedGenres

                WITH selected, candidate, sharedGenres, matchedGenres,
                     [(candidate)-[:HAS_GENRE]->(g:Genre) | g.name] AS candidateGenres

                WITH selected, candidate, sharedGenres, matchedGenres,
                     candidateGenres,
                     toFloat(sharedGenres) /
                     CASE
                         WHEN size(candidateGenres) = 0 THEN 1
                         ELSE size(candidateGenres)
                     END AS genreScore

                RETURN selected.title AS selectedMovie,
                       candidate.movieId AS movieId,
                       candidate.title AS title,
                       candidate.avgRating AS avgRating,
                       candidate.ratingCount AS ratingCount,
                       matchedGenres AS sharedGenres,
                       round(genreScore * 100) AS genreMatch
                ORDER BY genreMatch DESC,
                         candidate.avgRating DESC,
                         candidate.ratingCount DESC
                LIMIT $limit
            """, title=movie_title, limit=limit)

            recommendations = [record.data() for record in result]

            if not recommendations:
                print(
                    "No recommendations found. Check the movie title "
                    "or verify that the movie has genre relationships."
                )
                return

            print(f"\nRecommendations for: {recommendations[0]['selectedMovie']}")
            print("-" * 90)

            for index, movie in enumerate(recommendations, start=1):
                print(
                    f"{index}. {movie['title']}\n"
                    f"   Rating: {movie['avgRating']}/5 "
                    f"({movie['ratingCount']} ratings)\n"
                    f"   Shared genres: {', '.join(movie['sharedGenres'])}\n"
                    f"   Genre match: {movie['genreMatch']}%\n"
                )

    finally:
        driver.close()


if __name__ == "__main__":
    title = input("Enter a movie title (example: Toy Story): ").strip()

    if title:
        recommend_movies(title)
    else:
        print("Please enter a movie title.")
