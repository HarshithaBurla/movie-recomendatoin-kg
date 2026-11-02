
import os
from pathlib import Path
from dotenv import load_dotenv
from neo4j import GraphDatabase

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7688")
NEO4J_USERNAME = os.getenv("NEO4J_USERNAME", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "")
NEO4J_DATABASE = os.getenv("NEO4J_DATABASE", "neo4j")


def get_driver():
    if not NEO4J_PASSWORD:
        raise ValueError(
            "NEO4J_PASSWORD is missing. Check the project's .env file."
        )

    return GraphDatabase.driver(
        NEO4J_URI,
        auth=(NEO4J_USERNAME, NEO4J_PASSWORD),
    )


def test_connection():
    driver = get_driver()
    try:
        driver.verify_connectivity()
        with driver.session(database=NEO4J_DATABASE) as session:
            record = session.run(
                "RETURN 'Movie Neo4j connected successfully!' AS message"
            ).single()
            return record["message"]
    finally:
        driver.close()
