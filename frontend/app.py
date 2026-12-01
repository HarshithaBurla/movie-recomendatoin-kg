
import os
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from dotenv import load_dotenv
from neo4j import GraphDatabase
from pyvis.network import Network

from frontend.auth_ui import render_auth_page


# ==========================================
# PROJECT CONFIGURATION
# ==========================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

URI = os.getenv("NEO4J_URI", "bolt://localhost:7688")
USERNAME = os.getenv("NEO4J_USERNAME", "neo4j")
PASSWORD = os.getenv("NEO4J_PASSWORD")
DATABASE = os.getenv("NEO4J_DATABASE", "neo4j")


# ==========================================
# STREAMLIT PAGE CONFIGURATION
# ==========================================

st.set_page_config(
    page_title="CineGraph | Movie Discovery",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ==========================================
# AUTHENTICATION AND SESSION MANAGEMENT
# ==========================================

if "authenticated" not in st.session_state:
    st.session_state["authenticated"] = False

if "user" not in st.session_state:
    st.session_state["user"] = None


# Display login/signup page when not authenticated.
if not st.session_state["authenticated"]:
    render_auth_page()
    st.stop()


# Get current logged-in user.
current_user = st.session_state["user"]


# ==========================================
# CUSTOM CSS
# ==========================================

st.markdown("""
<style>
.block-container {
    padding-top: 1.7rem;
    padding-bottom: 2rem;
}

.hero {
    padding: 25px;
    border-radius: 18px;
    background: linear-gradient(
        120deg,
        #172554,
        #312e81,
        #581c87
    );
    color: white;
    margin-bottom: 22px;
}

.hero h1 {
    color: white;
    margin-bottom: 8px;
}

.hero p {
    color: #e0e7ff;
    margin-bottom: 0;
}

.movie-card {
    border: 1px solid rgba(128,128,128,.3);
    border-radius: 14px;
    padding: 16px;
    margin-bottom: 12px;
}

.small-muted {
    opacity: .75;
    font-size: .9rem;
}
</style>
""", unsafe_allow_html=True)


# ==========================================
# NEO4J DATABASE CONNECTION
# ==========================================

@st.cache_resource
def get_driver():
    if not PASSWORD:
        raise ValueError("NEO4J_PASSWORD is missing from .env")

    driver = GraphDatabase.driver(
        URI,
        auth=(USERNAME, PASSWORD)
    )

    driver.verify_connectivity()

    return driver


def query(cypher, params=None):
    with get_driver().session(database=DATABASE) as session:
        return [
            record.data()
            for record in session.run(cypher, params or {})
        ]


# ==========================================
# MOVIE STATISTICS
# ==========================================

def get_stats():
    result = query("""
        MATCH (m:Movie)
        WITH count(m) AS movies

        MATCH (g:Genre)
        WITH movies, count(g) AS genres

        MATCH (:Movie)-[r:HAS_GENRE]->(:Genre)

        RETURN movies,
               genres,
               count(r) AS links
    """)

    return result[0]


# ==========================================
# MOVIE SEARCH
# ==========================================

def search_movies(text, genre, min_rating):
    return query("""
        MATCH (m:Movie)

        WHERE toLower(m.title) CONTAINS toLower($text)
          AND m.avgRating >= $min_rating

        OPTIONAL MATCH (m)-[:HAS_GENRE]->(g:Genre)

        WITH m, collect(g.name) AS genres

        WHERE $genre = 'All genres'
           OR $genre IN genres

        RETURN m.movieId AS id,
               m.title AS title,
               m.avgRating AS rating,
               m.ratingCount AS votes,
               genres

        ORDER BY m.ratingCount DESC,
                 m.avgRating DESC

        LIMIT 100
    """, {
        "text": text,
        "genre": genre,
        "min_rating": min_rating
    })


# ==========================================
# GENRE RETRIEVAL
# ==========================================

def get_genres():
    return query("""
        MATCH (g:Genre)

        RETURN g.name AS name

        ORDER BY name
    """)


# ==========================================
# MOVIE RECOMMENDATION ENGINE
# ==========================================

def get_recommendations(movie_id, limit, genre_filter):
    return query("""
        MATCH (selected:Movie {movieId: $movie_id})

        MATCH (selected)-[:HAS_GENRE]->(g:Genre)

        MATCH (candidate:Movie)-[:HAS_GENRE]->(g)

        WHERE candidate.movieId <> selected.movieId

        WITH selected,
             candidate,
             collect(DISTINCT g.name) AS shared

        MATCH (candidate)-[:HAS_GENRE]->(cg:Genre)

        WITH selected,
             candidate,
             shared,
             collect(DISTINCT cg.name) AS candidateGenres

        WITH selected,
             candidate,
             shared,
             candidateGenres,
             size(shared) AS overlap,

             CASE
                WHEN size(candidateGenres) = 0 THEN 0.0
                ELSE
                    toFloat(size(shared)) /
                    (
                        size([
                            (selected)-[:HAS_GENRE]->(sg:Genre)
                            | sg
                        ])
                        + size(candidateGenres)
                        - size(shared)
                    )
             END AS similarity

        WHERE $genre = 'All genres'
           OR $genre IN candidateGenres

        RETURN candidate.movieId AS id,
               candidate.title AS title,
               candidate.avgRating AS rating,
               candidate.ratingCount AS votes,
               candidateGenres AS genres,
               shared,
               round(similarity * 100) AS match

        ORDER BY match DESC,
                 rating DESC,
                 votes DESC

        LIMIT $limit

    """, {
        "movie_id": movie_id,
        "limit": limit,
        "genre": genre_filter
    })


# ==========================================
# KNOWLEDGE GRAPH DATA
# ==========================================

def get_graph_data(limit, selected_id=None):

    if selected_id is None:
        return query("""
            MATCH (m:Movie)-[:HAS_GENRE]->(g:Genre)

            WITH g, collect(m)[0..5] AS movies

            UNWIND movies AS m

            RETURN m.movieId AS id,
                   m.title AS title,
                   m.avgRating AS rating,
                   g.name AS genre

            LIMIT $limit
        """, {
            "limit": limit
        })

    return query("""
        MATCH (selected:Movie {movieId: $movie_id})

        OPTIONAL MATCH (selected)-[:HAS_GENRE]->(g:Genre)

        WITH selected, collect(g) AS genres

        UNWIND genres AS genre

        MATCH (m:Movie)-[:HAS_GENRE]->(genre)

        RETURN DISTINCT m.movieId AS id,
                        m.title AS title,
                        m.avgRating AS rating,
                        genre.name AS genre

        LIMIT $limit

    """, {
        "movie_id": selected_id,
        "limit": limit
    })


# ==========================================
# KNOWLEDGE GRAPH VISUALIZATION
# ==========================================

def render_graph(rows):

    if not rows:
        st.info("No graph data available for this selection.")
        return

    net = Network(
        height="570px",
        width="100%",
        bgcolor="#101827",
        font_color="white",
        directed=False,
        notebook=False,
    )

    net.barnes_hut(
        gravity=-2200,
        central_gravity=0.25,
        spring_length=115,
        spring_strength=0.035,
        damping=0.09,
    )

    added_movies = set()
    added_genres = set()

    for row in rows:

        movie_id = row["id"]
        genre = row["genre"]

        movie_node = f"movie_{movie_id}"
        genre_node = f"genre_{genre}"

        if movie_node not in added_movies:

            rating = row.get("rating") or 0

            net.add_node(
                movie_node,
                label=row["title"][:32],
                title=f"{row['title']} | Rating: {rating}/5",
                color="#60a5fa",
                shape="dot",
                size=18,
            )

            added_movies.add(movie_node)

        if genre_node not in added_genres:

            net.add_node(
                genre_node,
                label=genre,
                title=f"Genre: {genre}",
                color="#fbbf24",
                shape="diamond",
                size=24,
            )

            added_genres.add(genre_node)

        net.add_edge(
            movie_node,
            genre_node,
            color="#64748b"
        )

    html = net.generate_html()

    components.html(
        html,
        height=590,
        scrolling=False
    )

    st.caption(
        f"Displaying {len(added_movies)} movie nodes and "
        f"{len(added_genres)} genre nodes. "
        "Blue = Movie, yellow = Genre. Drag nodes to explore."
    )


# ==========================================
# SIDEBAR NAVIGATION
# ==========================================

st.sidebar.title("🎬 CineGraph")

st.sidebar.markdown("---")

st.sidebar.subheader("👤 User Profile")

st.sidebar.write(
    f"Welcome, **{current_user['name']}**"
)

st.sidebar.caption(current_user["email"])

if st.sidebar.button(
    "🚪 Logout",
    use_container_width=True
):

    st.session_state["authenticated"] = False
    st.session_state["user"] = None

    # Clear user-specific interface state.
    for key in [
        "recommendation_genre",
        "graph_movie_search",
    ]:
        if key in st.session_state:
            del st.session_state[key]

    st.rerun()


st.sidebar.markdown("---")

page = st.sidebar.radio(
    "Navigate",
    [
        "Discover Movies",
        "Knowledge Graph",
        "About Project"
    ],
)

st.sidebar.markdown("---")

st.sidebar.caption(
    "MovieLens dataset • Neo4j • Streamlit"
)


# ==========================================
# APPLICATION HEADER
# ==========================================

st.markdown("""
<div class="hero">
    <h1>🎬 CineGraph</h1>
    <p>
        Explore movies, discover shared genres,
        and find your next favourite.
    </p>
</div>
""", unsafe_allow_html=True)


# ==========================================
# DATABASE STATISTICS
# ==========================================

try:

    stats = get_stats()

except Exception as exc:

    st.error(
        "Cannot connect to Movie Neo4j. "
        "Check Docker and your .env settings."
    )

    st.code(str(exc))

    st.stop()


a, b, c = st.columns(3)

a.metric("🎞️ Movies", f"{stats['movies']:,}")

b.metric("🏷️ Genres", f"{stats['genres']:,}")

c.metric("🔗 Genre links", f"{stats['links']:,}")


# ==========================================
# DISCOVER MOVIES PAGE
# ==========================================

if page == "Discover Movies":

    st.subheader("Find your next movie")

    genre_names = [
        "All genres"
    ] + [
        item["name"]
        for item in get_genres()
    ]

    col1, col2, col3 = st.columns([2, 1, 1])

    with col1:

        search_text = st.text_input(
            "Movie title",
            placeholder="Search Toy Story, Jumanji, etc.",
        )

    with col2:

        genre = st.selectbox(
            "Genre filter",
            genre_names
        )

    with col3:

        min_rating = st.slider(
            "Minimum rating",
            0.0,
            5.0,
            0.0,
            0.5
        )

    if search_text.strip():

        try:

            matches = search_movies(
                search_text.strip(),
                genre,
                min_rating
            )

        except Exception as exc:

            st.error("Search failed.")

            st.code(str(exc))

            st.stop()

        if not matches:

            st.warning(
                "No movies matched those filters."
            )

        else:

            labels = {
                f"{movie['title']} | ⭐ "
                f"{movie['rating']}/5 | "
                f"{movie['votes']} ratings": movie

                for movie in matches
            }

            choice = st.selectbox(
                "Select a movie",
                list(labels.keys())
            )

            selected = labels[choice]

            genres = (
                ", ".join(selected["genres"])
                or "Not listed"
            )

            left, right = st.columns([2, 1])

            with left:

                st.markdown(
                    "### 🎥 " + selected["title"]
                )

                st.write(
                    "**Genres:**",
                    genres
                )

                st.write(
                    "**Movie ID:**",
                    selected["id"]
                )

            with right:

                st.metric(
                    "Average rating",
                    f"{selected['rating']}/5"
                )

                st.metric(
                    "Rating count",
                    f"{selected['votes']:,}"
                )

            rec_col1, rec_col2 = st.columns(2)

            with rec_col1:

                rec_limit = st.select_slider(
                    "How many recommendations?",
                    options=[5, 10, 15, 20],
                    value=10,
                )

            with rec_col2:

                rec_genre = st.selectbox(
                    "Recommendation genre",
                    genre_names,
                    key="recommendation_genre",
                )

            if st.button(
                "✨ Find similar movies",
                type="primary"
            ):

                try:

                    recs = get_recommendations(
                        selected["id"],
                        rec_limit,
                        rec_genre
                    )

                except Exception as exc:

                    st.error(
                        "Recommendation query failed."
                    )

                    st.code(str(exc))

                    st.stop()

                if not recs:

                    st.info(
                        "No similar movies found for this selection."
                    )

                else:

                    st.subheader(
                        "Recommended for you"
                    )

                    st.caption(
                        "Ranked by genre overlap, with rating "
                        "and rating count used as tie-breakers. "
                        "Match percentage is genre similarity."
                    )

                    for index, movie in enumerate(
                        recs,
                        start=1
                    ):

                        with st.container(border=True):

                            x, y = st.columns([4, 1])

                            with x:

                                st.markdown(
                                    f"### {index}. {movie['title']}"
                                )

                                st.write(
                                    "**Genres:** "
                                    + ", ".join(movie["genres"])
                                )

                                st.write(
                                    "**Genres in common:** "
                                    + ", ".join(movie["shared"])
                                )

                            with y:

                                st.metric(
                                    "Genre match",
                                    f"{movie['match']}%"
                                )

                                st.metric(
                                    "Rating",
                                    f"{movie['rating']}/5"
                                )

                                st.caption(
                                    f"{movie['votes']:,} ratings"
                                )

    else:

        st.info(
            "Enter a movie title above to begin "
            "discovering recommendations."
        )


# ==========================================
# KNOWLEDGE GRAPH PAGE
# ==========================================

elif page == "Knowledge Graph":

    st.subheader(
        "🕸️ Interactive Movie Knowledge Graph"
    )

    st.write(
        "Movie nodes connect to Genre nodes through "
        "HAS_GENRE relationships. This view shows "
        "a manageable sample so it remains responsive."
    )

    graph_mode = st.radio(
        "Graph view",
        [
            "Explore popular genres",
            "Explore around a movie"
        ],
        horizontal=True,
    )

    if graph_mode == "Explore around a movie":

        title_query = st.text_input(
            "Movie to explore",
            placeholder="Enter part of a movie title",
            key="graph_movie_search",
        )

        if title_query.strip():

            found = query("""
                MATCH (m:Movie)

                WHERE toLower(m.title)
                      CONTAINS toLower($text)

                RETURN m.movieId AS id,
                       m.title AS title

                ORDER BY m.ratingCount DESC

                LIMIT 25
            """, {
                "text": title_query.strip()
            })

            if found:

                chosen = st.selectbox(
                    "Choose the central movie",
                    found,
                    format_func=lambda movie: movie["title"],
                )

                graph_limit = st.slider(
                    "Maximum graph records",
                    20,
                    200,
                    80,
                    20
                )

                render_graph(
                    get_graph_data(
                        graph_limit,
                        chosen["id"]
                    )
                )

            else:

                st.warning(
                    "No matching movie found."
                )

        else:

            st.info(
                "Enter a movie title to explore "
                "its genre connections."
            )

    else:

        graph_limit = st.slider(
            "Maximum graph records",
            20,
            200,
            80,
            20
        )

        render_graph(
            get_graph_data(graph_limit)
        )


# ==========================================
# ABOUT PROJECT PAGE
# ==========================================

elif page == "About Project":

    st.subheader("About CineGraph")

    st.markdown("""
    **Objective:** Recommend movies by representing
    movies and genres as a knowledge graph and ranking
    candidates by genre similarity.

    **Technology stack**

    - Python for data processing and recommendation logic
    - MovieLens Small CSV dataset, used locally without an external API
    - Neo4j graph database
    - Streamlit web interface
    - PyVis interactive graph visualization

    **Graph schema**

    - `(:Movie {movieId, title, avgRating, ratingCount})`
    - `(:Genre {name})`
    - `(:Movie)-[:HAS_GENRE]->(:Genre)`

    **Current recommendation approach:** Jaccard-style
    genre similarity, followed by average rating and
    number of ratings as tie-breakers.

    This is a genre-based baseline; it does not yet
    perform collaborative filtering.
    """)


# ==========================================
# FOOTER
# ==========================================

st.markdown("---")

st.caption(
    "CineGraph • Local MovieLens data • "
    "No TMDb API required"
)
